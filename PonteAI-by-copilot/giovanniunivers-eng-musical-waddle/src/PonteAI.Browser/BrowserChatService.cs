using System.Diagnostics;
using System.Net;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;
using Microsoft.Playwright;
using PonteAI.Core.Commands;

namespace PonteAI.Browser;

public sealed class BrowserChatService : IAsyncDisposable
{
    private const int DebuggingPort = 9223;
    internal const string GeminiHome = "https://gemini.google.com/app";
    private static readonly Regex OperationToken = new(
        @"(?im)^\s*PONTEAI:\s*(DATA_ORA|CARTELLA_CORRENTE|VERSIONE_POWERSHELL)\s*$",
        RegexOptions.CultureInvariant | RegexOptions.Compiled);
    private static readonly Regex SensitiveText = new(
        @"(?i)(hf_[a-z0-9]{20,}|sk-or-v1-[a-z0-9]{20,}|gh[pousr]_[a-z0-9]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)",
        RegexOptions.CultureInvariant | RegexOptions.Compiled);

    private readonly Dictionary<string, BrowserSite> _sites;
    private readonly IBrowserChatTabProvider? _testTabProvider;
    private readonly Dictionary<Guid, PageState> _pages = [];
    private readonly Dictionary<Guid, ProposalState> _proposals = [];
    private readonly HashSet<string> _consumedMessages = new(StringComparer.Ordinal);
    private readonly Dictionary<IPage, PlaywrightBrowserTab> _playwrightTabs = new(ReferenceEqualityComparer.Instance);

    private IPlaywright? _playwright;
    private IBrowser? _browser;

    public BrowserChatService(
        string? selectorPath = null,
        IBrowserChatTabProvider? testTabProvider = null)
    {
        _testTabProvider = testTabProvider;
        var path = selectorPath ?? Path.Combine(AppContext.BaseDirectory, "browser-selectors.json");
        var sites = JsonSerializer.Deserialize<BrowserSite[]>(File.ReadAllText(path))
            ?? throw new InvalidDataException($"Configurazione selettori browser non valida: {path}");
        if (sites.Length == 0
            || sites.Any(site => !Uri.TryCreate(site.Url, UriKind.Absolute, out var uri)
                || uri.Scheme != Uri.UriSchemeHttps
                || string.IsNullOrWhiteSpace(site.Name)
                || string.IsNullOrWhiteSpace(site.InputSelector)
                || string.IsNullOrWhiteSpace(site.SendSelector)
                || string.IsNullOrWhiteSpace(site.ResponseSelector)
                || string.IsNullOrWhiteSpace(site.ConversationSelector))
            || sites.Select(site => site.Name).Distinct(StringComparer.OrdinalIgnoreCase).Count() != sites.Length)
        {
            throw new InvalidDataException($"La configurazione selettori browser contiene valori non validi: {path}");
        }

        _sites = sites.ToDictionary(site => site.Name, StringComparer.OrdinalIgnoreCase);
    }

    public IReadOnlyCollection<BrowserSite> Sites => _sites.Values;
    public bool IsConnected => _testTabProvider is not null || _browser?.IsConnected == true;

    public Process StartDedicatedChrome()
    {
        var executable = Environment.GetEnvironmentVariable("PONTEAI_CHROME")
            ?? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles),
                "Google", "Chrome", "Application", "chrome.exe");
        if (!File.Exists(executable))
        {
            throw new FileNotFoundException("Chrome non trovato. Impostare PONTEAI_CHROME o installare Chrome.", executable);
        }

        var profile = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "PonteAI",
            "ChromeProfile");
        Directory.CreateDirectory(profile);
        var startInfo = new ProcessStartInfo(executable)
        {
            UseShellExecute = false
        };
        startInfo.ArgumentList.Add($"--remote-debugging-port={DebuggingPort}");
        startInfo.ArgumentList.Add($"--user-data-dir={profile}");
        startInfo.ArgumentList.Add("--no-first-run");
        startInfo.ArgumentList.Add("about:blank");
        return Process.Start(startInfo)
            ?? throw new InvalidOperationException("Impossibile avviare il profilo Chrome di PonteAI.");
    }

    public async Task ConnectAsync(CancellationToken cancellationToken = default)
    {
        cancellationToken.ThrowIfCancellationRequested();
        if (_testTabProvider is not null)
        {
            return;
        }

        await DisconnectAsync();
        IPlaywright? playwright = await Playwright.CreateAsync();
        try
        {
            cancellationToken.ThrowIfCancellationRequested();
            var browser = await playwright.Chromium.ConnectOverCDPAsync(
                $"http://127.0.0.1:{DebuggingPort}", new() { Timeout = 8_000 });
            cancellationToken.ThrowIfCancellationRequested();
            _browser = browser;
            _playwright = playwright;
            playwright = null;
        }
        catch (Exception ex) when (ex is PlaywrightException or TimeoutException)
        {
            throw new InvalidOperationException(
                $"Chrome di PonteAI non raggiungibile sulla porta {DebuggingPort}. Avviare il profilo dedicato e attendere che sia pronto.",
                ex);
        }
        finally
        {
            playwright?.Dispose();
        }
    }

    public async Task<IReadOnlyList<BrowserPageSelection>> RefreshPagesAsync(
        CancellationToken cancellationToken = default)
    {
        var tabs = await GetTabsAsync();
        _pages.Clear();
        _proposals.Clear();
        var selections = new List<BrowserPageSelection>();
        foreach (var tab in tabs)
        {
            cancellationToken.ThrowIfCancellationRequested();
            var snapshot = await tab.CaptureAsync(waitForComplete: false, cancellationToken);
            var site = GetSite(tab.SiteName);
            ValidateExactOrigin(site, snapshot.Url);
            if (string.IsNullOrWhiteSpace(snapshot.Conversation))
            {
                continue;
            }

            var selection = new BrowserPageSelection(
                tab.Id,
                selections.Count + 1,
                site.Name,
                snapshot.Title,
                snapshot.Conversation,
                snapshot.Url);
            _pages.Add(tab.Id, new PageState(tab, selection, snapshot));
            selections.Add(selection);
        }

        return selections;
    }

    public async Task<BrowserPageSelection> SelectChatGptAsync(
        string conversationUrl, CancellationToken cancellationToken = default)
    {
        var site = GetSite("ChatGPT");
        var (tab, conversation) = await FindTextChatAsync("ChatGPT", conversationUrl);
        var snapshot = await tab.CaptureAsync(waitForComplete: false, cancellationToken);
        ValidateExactOrigin(site, snapshot.Url);
        if (!string.Equals(snapshot.Url, conversationUrl, StringComparison.Ordinal)
            || !string.Equals(snapshot.Conversation, conversation, StringComparison.Ordinal))
        {
            throw new InvalidOperationException("La conversazione è cambiata durante la selezione.");
        }

        var selection = new BrowserPageSelection(tab.Id, 1, site.Name, snapshot.Title, snapshot.Conversation, snapshot.Url);
        _pages.Clear();
        _proposals.Clear();
        _pages.Add(tab.Id, new PageState(tab, selection, snapshot));
        return selection;
    }

    public async Task<string> DiagnoseChatGptAsync(string conversationUrl, CancellationToken cancellationToken = default)
    {
        var (tab, conversation) = await FindTextChatAsync("ChatGPT", conversationUrl);
        if (tab is not PlaywrightBrowserTab playwrightTab)
        {
            throw new InvalidOperationException("Diagnostica disponibile solo in una scheda Chrome.");
        }

        return await playwrightTab.DiagnoseChatGptAsync(
            new BrowserPageSelection(tab.Id, 1, tab.SiteName, string.Empty, conversation, conversationUrl),
            cancellationToken);
    }

    public async Task<BrowserReply> ExchangeTextAsync(
        string siteName, string conversationUrl, string prompt, CancellationToken cancellationToken = default)
    {
        var (tab, _) = await FindTextChatAsync(siteName, conversationUrl);
        return await ExchangeTextAsync(tab, conversationUrl, prompt, false, cancellationToken);
    }

    public async Task<BrowserReply> ExchangeNewGeminiAsync(
        string prompt, CancellationToken cancellationToken = default)
    {
        var tabs = await GetTabsAsync();
        var homes = tabs.Select(tab => (Tab: tab, Url: tab.CurrentUrl))
            .Where(item => item.Tab.SiteName == "Gemini" && IsGeminiHome(item.Url)).ToArray();
        if (homes.Length != 1)
        {
            throw new InvalidOperationException("Aprire una sola pagina iniziale Gemini nel Chrome dedicato.");
        }

        return await ExchangeTextAsync(homes[0].Tab, homes[0].Url, prompt, true, cancellationToken);
    }

    private static bool IsGeminiHome(string url) =>
        Uri.TryCreate(url, UriKind.Absolute, out var uri)
        && uri.GetLeftPart(UriPartial.Authority) == "https://gemini.google.com"
        && uri.UserInfo.Length == 0 && uri.Fragment.Length == 0
        && uri.AbsolutePath is "/app" or "/app/";

    private static async Task<BrowserReply> ExchangeTextAsync(
        IBrowserChatTab tab, string url, string prompt, bool newGemini, CancellationToken cancellationToken)
    {
        if (string.IsNullOrWhiteSpace(prompt) || prompt.Length > 4_000)
        {
            throw new ArgumentException("L'incarico deve contenere da 1 a 4.000 caratteri.");
        }

        if (tab is not PlaywrightBrowserTab playwrightTab)
        {
            throw new InvalidOperationException("Invio disponibile solo in una scheda Chrome.");
        }

        return await playwrightTab.ExchangeTextAsync(url, prompt, newGemini, cancellationToken);
    }

    private async Task<(IBrowserChatTab Tab, string Conversation)> FindTextChatAsync(string siteName, string conversationUrl)
    {
        var origin = siteName switch
        {
            "ChatGPT" => "https://chatgpt.com",
            "Gemini" => "https://gemini.google.com",
            _ => throw new ArgumentException("Sono supportati solo Gemini e ChatGPT.")
        };
        if (!Uri.TryCreate(conversationUrl, UriKind.Absolute, out var url)
            || !string.IsNullOrEmpty(url.UserInfo)
            || !string.Equals(url.GetLeftPart(UriPartial.Authority), origin, StringComparison.Ordinal))
        {
            throw new ArgumentException($"Origine HTTPS non valida per {siteName}.");
        }

        var site = GetSite(siteName);
        ValidateExactOrigin(site, conversationUrl);
        var conversation = site.GetUrlConversation(conversationUrl)
            ?? throw new ArgumentException($"Indicare l'URL esatto di una conversazione {siteName} esistente.");
        return (await FindUniqueTabAsync(site, conversationUrl), conversation);
    }

    private async Task<IBrowserChatTab> FindUniqueTabAsync(BrowserSite site, string url)
    {
        var tabs = await GetTabsAsync();
        var matches = tabs.Where(tab => string.Equals(tab.SiteName, site.Name, StringComparison.OrdinalIgnoreCase)
            && string.Equals(tab.CurrentUrl, url, StringComparison.Ordinal)).ToArray();
        if (matches.Length != 1)
        {
            throw new InvalidOperationException("La conversazione indicata deve essere aperta in una sola scheda del Chrome dedicato.");
        }

        return matches[0];
    }

    public async Task<BrowserReply> SendAsync(
        Guid selectionId,
        string prompt,
        CancellationToken cancellationToken = default)
    {
        if (string.IsNullOrWhiteSpace(prompt) || prompt.Length > 4_000)
        {
            throw new ArgumentException("Il messaggio deve contenere da 1 a 4.000 caratteri.", nameof(prompt));
        }

        var state = await ValidateSelectionAsync(selectionId, cancellationToken);
        var beforeSend = await state.Tab.CaptureAsync(waitForComplete: false, cancellationToken);
        ValidateSameConversation(state.Selection, beforeSend);
        if (!beforeSend.IsComplete
            || !string.Equals(state.Snapshot.LatestAssistantMessage, beforeSend.LatestAssistantMessage, StringComparison.Ordinal))
        {
            throw new InvalidOperationException("La chat è cambiata o sta ancora generando; selezionarla di nuovo prima dell'invio.");
        }
        await state.Tab.SendTextAsync(
            prompt,
            state.Selection.Url,
            state.Selection.Conversation,
            cancellationToken);

        var previousFingerprint = Fingerprint(state.Snapshot.LatestAssistantMessage);
        var latestText = string.Empty;
        var stableCount = 0;
        for (var attempt = 0; attempt < 30; attempt++)
        {
            cancellationToken.ThrowIfCancellationRequested();
            var response = await state.Tab.CaptureAsync(waitForComplete: false, cancellationToken);
            ValidateSameConversation(state.Selection, response);
            var fingerprint = Fingerprint(response.LatestAssistantMessage);
            if (!string.IsNullOrWhiteSpace(response.LatestAssistantMessage)
                && !string.Equals(fingerprint, previousFingerprint, StringComparison.Ordinal))
            {
                stableCount = string.Equals(latestText, response.LatestAssistantMessage, StringComparison.Ordinal)
                    ? stableCount + 1
                    : 0;
                latestText = response.LatestAssistantMessage;
                if (response.IsComplete && stableCount >= 2)
                {
                    return new BrowserReply(response.LatestAssistantMessage);
                }
            }

            await Task.Delay(TimeSpan.FromMilliseconds(500), cancellationToken);
        }

        throw new TimeoutException("La risposta non è completa entro il tempo previsto. Il messaggio potrebbe essere già stato inviato: controllare la chat prima di riprovare.");
    }

    public async Task<BrowserProposal> ReadProposalAsync(
        Guid selectionId,
        CancellationToken cancellationToken = default)
    {
        var state = await ValidateSelectionAsync(selectionId, cancellationToken);
        var snapshot = await state.Tab.CaptureAsync(waitForComplete: true, cancellationToken);
        ValidateSameConversation(state.Selection, snapshot);
        if (!snapshot.IsComplete || string.IsNullOrWhiteSpace(snapshot.LatestAssistantMessage))
        {
            throw new InvalidOperationException("L'ultimo messaggio dell'assistente è vuoto o non è completo.");
        }

        var fingerprint = Fingerprint(snapshot.LatestAssistantMessage);
        if (string.Equals(fingerprint, Fingerprint(state.Snapshot.LatestAssistantMessage), StringComparison.Ordinal))
        {
            throw new InvalidOperationException(
                "Il messaggio non è nuovo rispetto all'ultimo aggiornamento delle schede. Aggiorna prima che arrivi una nuova risposta.");
        }

        var consumedKey = $"{selectionId:D}:{snapshot.Conversation}:{fingerprint}";
        if (!_consumedMessages.Add(consumedKey))
        {
            throw new InvalidOperationException("Questo messaggio è già stato letto; non verrà elaborato due volte.");
        }

        var matches = OperationToken.Matches(snapshot.LatestAssistantMessage);
        if (matches.Count == 0 && !string.IsNullOrWhiteSpace(snapshot.LatestAssistantHtml))
        {
            var renderedBlocks = Regex.Matches(
                snapshot.LatestAssistantHtml,
                @"<(?:pre|code)\b[^>]*>([\s\S]*?)</(?:pre|code)>",
                RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);
            var renderedText = string.Join(
                Environment.NewLine,
                renderedBlocks.Select(block => WebUtility.HtmlDecode(Regex.Replace(block.Groups[1].Value, "<[^>]+>", string.Empty))));
            matches = OperationToken.Matches(renderedText);
        }

        if (matches.Count != 1)
        {
            throw new InvalidOperationException(
                "Nessuna operazione predefinita univoca trovata. Sono ammesse solo le righe PONTEAI: DATA_ORA, CARTELLA_CORRENTE o VERSIONE_POWERSHELL.");
        }

        var operation = matches[0].Groups[1].Value switch
        {
            "DATA_ORA" => PredefinedOperation.CurrentDateTime,
            "CARTELLA_CORRENTE" => PredefinedOperation.CurrentDirectory,
            "VERSIONE_POWERSHELL" => PredefinedOperation.PowerShellVersion,
            _ => throw new InvalidOperationException("Operazione predefinita non riconosciuta.")
        };
        var context = new BrowserProposalContext(
            Guid.NewGuid(),
            selectionId,
            snapshot.Url,
            snapshot.Conversation,
            fingerprint,
            operation);
        _proposals.Add(context.Id, new ProposalState(state.Tab, state.Selection, context));
        return new BrowserProposal(
            context,
            snapshot.LatestAssistantMessage,
            PredefinedOperationScripts.GetScript(operation));
    }

    public async Task ValidateProposalAsync(
        BrowserProposalContext context,
        CancellationToken cancellationToken = default)
    {
        var proposal = GetProposal(context);
        try
        {
            var snapshot = await proposal.Tab.CaptureAsync(waitForComplete: true, cancellationToken);
            ValidateSameConversation(proposal.Selection, snapshot);
            if (!snapshot.IsComplete
                || !string.Equals(context.Url, snapshot.Url, StringComparison.Ordinal)
                || !string.Equals(context.Conversation, snapshot.Conversation, StringComparison.Ordinal)
                || !string.Equals(context.MessageFingerprint, Fingerprint(snapshot.LatestAssistantMessage), StringComparison.Ordinal))
            {
                throw new InvalidOperationException("La chat è cambiata dopo la lettura; la proposta non può essere approvata.");
            }
        }
        catch (InvalidOperationException)
        {
            _proposals.Remove(context.Id);
            throw;
        }
    }

    public void BeginDecision(BrowserProposalContext context)
    {
        var state = GetProposal(context);
        if (state.Decision.HasValue || state.DecisionInProgress)
        {
            throw new InvalidOperationException("La proposta ha già una decisione in corso o completata.");
        }

        _proposals[context.Id] = state with { DecisionInProgress = true };
    }

    public void CompleteDecision(BrowserProposalContext context, bool approved)
    {
        var state = GetProposal(context);
        if (!state.DecisionInProgress || state.Decision.HasValue)
        {
            throw new InvalidOperationException("La proposta non ha una decisione attiva da completare.");
        }

        _proposals[context.Id] = state with { Decision = approved, DecisionInProgress = false };
    }

    public void CancelDecision(BrowserProposalContext context)
    {
        if (_proposals.TryGetValue(context.Id, out var state)
            && state.Context == context
            && state.DecisionInProgress)
        {
            _proposals[context.Id] = state with { DecisionInProgress = false };
        }
    }

    public async Task SendConfirmedReplyAsync(
        BrowserProposalContext context,
        string reply,
        CancellationToken cancellationToken = default)
    {
        var state = GetProposal(context);
        if (!state.Decision.HasValue)
        {
            throw new InvalidOperationException("Prima di rispondere è necessaria una decisione locale.");
        }

        if (state.ReplySent)
        {
            throw new InvalidOperationException("Una risposta è già stata inviata per questa proposta.");
        }

        if (state.ReplyInProgress)
        {
            throw new InvalidOperationException("L'invio della risposta è già in corso.");
        }

        ValidateReplyText(reply);
        _proposals[context.Id] = state with { ReplyInProgress = true };
        try
        {
            var snapshot = await state.Tab.CaptureAsync(waitForComplete: true, cancellationToken);
            ValidateSameConversation(state.Selection, snapshot);
            if (!snapshot.IsComplete
                || !string.Equals(context.Url, snapshot.Url, StringComparison.Ordinal)
                || !string.Equals(context.Conversation, snapshot.Conversation, StringComparison.Ordinal)
                || !string.Equals(context.MessageFingerprint, Fingerprint(snapshot.LatestAssistantMessage), StringComparison.Ordinal))
            {
                throw new InvalidOperationException("La conversazione è cambiata; la risposta non verrà inviata.");
            }

            ValidateExactOrigin(GetSite(state.Selection.SiteName), snapshot.Url);
            await state.Tab.SendTextAsync(
                reply,
                context.Url,
                context.Conversation,
                cancellationToken);
            _proposals[context.Id] = state with { ReplySent = true, ReplyInProgress = false };
        }
        catch
        {
            _proposals.Remove(context.Id);
            throw;
        }
    }

    public static void ValidateReplyText(string reply) => ValidateReply(reply);

    public Task<string> DiagnoseChatGptAsync(Guid selectionId, CancellationToken cancellationToken = default)
    {
        if (!_pages.TryGetValue(selectionId, out var state)
            || state.Tab is not PlaywrightBrowserTab tab
            || !string.Equals(state.Selection.SiteName, "ChatGPT", StringComparison.Ordinal))
        {
            throw new InvalidOperationException("Selezionare una conversazione ChatGPT aperta nel browser collegato.");
        }

        return tab.DiagnoseChatGptAsync(state.Selection, cancellationToken);
    }

    public Task DisconnectAsync()
    {
        _pages.Clear();
        _proposals.Clear();
        _playwrightTabs.Clear();
        _browser = null;
        _playwright?.Dispose();
        _playwright = null;
        return Task.CompletedTask;
    }

    public ValueTask DisposeAsync() => new(DisconnectAsync());

    private async Task<PageState> ValidateSelectionAsync(Guid selectionId, CancellationToken cancellationToken)
    {
        if (!_pages.TryGetValue(selectionId, out var state))
        {
            throw new InvalidOperationException("Aggiornare le schede e selezionare una conversazione esplicita.");
        }

        var snapshot = await state.Tab.CaptureAsync(waitForComplete: false, cancellationToken);
        ValidateSameConversation(state.Selection, snapshot);
        return state;
    }

    private ProposalState GetProposal(BrowserProposalContext context)
    {
        if (!_proposals.TryGetValue(context.Id, out var proposal) || proposal.Context != context)
        {
            throw new InvalidOperationException("La proposta non è più attiva. Rileggere la chat selezionata.");
        }

        return proposal;
    }

    private async Task<IReadOnlyList<IBrowserChatTab>> GetTabsAsync()
    {
        if (_testTabProvider is not null)
        {
            return await _testTabProvider.GetTabsAsync();
        }

        if (_browser is not { IsConnected: true } browser)
        {
            throw new InvalidOperationException("Collegare prima il profilo Chrome di PonteAI.");
        }

        var pages = browser.Contexts.SelectMany(context => context.Pages).ToArray();
        var activePages = new HashSet<IPage>(pages, ReferenceEqualityComparer.Instance);
        foreach (var stale in _playwrightTabs.Keys.Where(page => !activePages.Contains(page)).ToArray())
        {
            _playwrightTabs.Remove(stale);
        }

        var tabs = new List<IBrowserChatTab>();
        foreach (var page in pages)
        {
            var site = _sites.Values.FirstOrDefault(candidate => HasExactOrigin(candidate, page.Url));
            if (site is null)
            {
                continue;
            }

            if (!_playwrightTabs.TryGetValue(page, out var tab)
                || !string.Equals(tab.SiteName, site.Name, StringComparison.OrdinalIgnoreCase))
            {
                tab = new PlaywrightBrowserTab(Guid.NewGuid(), site, page);
                _playwrightTabs[page] = tab;
            }

            tabs.Add(tab);
        }

        return tabs;
    }

    private BrowserSite GetSite(string name) =>
        _sites.TryGetValue(name, out var site)
            ? site
            : throw new InvalidOperationException("Il sito della scheda non è configurato.");

    private static void ValidateSameConversation(BrowserPageSelection selection, BrowserChatSnapshot snapshot)
    {
        ValidateExactOriginFromSelection(selection, snapshot.Url);
        if (!string.Equals(selection.Url, snapshot.Url, StringComparison.Ordinal)
            || !string.Equals(selection.Conversation, snapshot.Conversation, StringComparison.Ordinal))
        {
            throw new InvalidOperationException("La scheda o la conversazione è cambiata; aggiornare e selezionare di nuovo.");
        }
    }

    private static void ValidateExactOriginFromSelection(BrowserPageSelection selection, string currentUrl)
    {
        if (!Uri.TryCreate(selection.Url, UriKind.Absolute, out var selected)
            || !Uri.TryCreate(currentUrl, UriKind.Absolute, out var current)
            || selected.Scheme != Uri.UriSchemeHttps
            || current.Scheme != Uri.UriSchemeHttps
            || !string.Equals(selected.GetLeftPart(UriPartial.Authority), current.GetLeftPart(UriPartial.Authority), StringComparison.OrdinalIgnoreCase))
        {
            throw new InvalidOperationException("Origine HTTPS diversa da quella selezionata; nessuna azione eseguita.");
        }
    }

    private static void ValidateExactOrigin(BrowserSite site, string currentUrl)
    {
        if (!HasExactOrigin(site, currentUrl))
        {
            throw new InvalidOperationException($"La scheda non appartiene all'origine HTTPS esatta di {site.Name}.");
        }
    }

    private static bool HasExactOrigin(BrowserSite site, string currentUrl)
    {
        if (!Uri.TryCreate(site.Url, UriKind.Absolute, out var expected)
            || !Uri.TryCreate(currentUrl, UriKind.Absolute, out var current))
        {
            return false;
        }

        return current.Scheme == Uri.UriSchemeHttps
            && expected.Scheme == Uri.UriSchemeHttps
            && string.Equals(expected.GetLeftPart(UriPartial.Authority), current.GetLeftPart(UriPartial.Authority), StringComparison.OrdinalIgnoreCase);
    }

    private static string Fingerprint(string text) =>
        Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(text)));

    private static void ValidateReply(string reply)
    {
        if (string.IsNullOrWhiteSpace(reply)
            || reply.Length > 280
            || reply.Contains('\r')
            || reply.Contains('\n'))
        {
            throw new ArgumentException("La risposta deve essere una sola riga, da 1 a 280 caratteri.", nameof(reply));
        }

        if (SensitiveText.IsMatch(reply))
        {
            throw new ArgumentException("La risposta sembra contenere una credenziale; rimuoverla prima dell'invio.", nameof(reply));
        }
    }

    private sealed record PageState(
        IBrowserChatTab Tab,
        BrowserPageSelection Selection,
        BrowserChatSnapshot Snapshot);

    private sealed record ProposalState(
        IBrowserChatTab Tab,
        BrowserPageSelection Selection,
        BrowserProposalContext Context,
        bool? Decision = null,
        bool DecisionInProgress = false,
        bool ReplySent = false,
        bool ReplyInProgress = false);

    internal sealed class PlaywrightBrowserTab(Guid id, BrowserSite site, IPage page) : IBrowserChatTab
    {
        public Guid Id { get; } = id;
        public string SiteName => site.Name;
        public string CurrentUrl => page.Url;

        public Task<BrowserReply> ExchangeTextAsync(string url, string prompt, bool newGemini, CancellationToken cancellationToken) =>
            BrowserTextExchange.RunAsync(page, url, prompt, SiteName == "Gemini", newGemini, cancellationToken);

        public Task<string> DiagnoseChatGptAsync(
            BrowserPageSelection selection, CancellationToken cancellationToken) =>
            ChatGptSelectorDiagnostics.CaptureAsync(page, selection.Url, selection.Conversation, cancellationToken);

        public async Task<BrowserChatSnapshot> CaptureAsync(
            bool waitForComplete,
            CancellationToken cancellationToken = default)
        {
            ValidateExactOrigin(site, page.Url);
            var title = await page.TitleAsync();
            string conversation;
            if (!string.IsNullOrEmpty(site.ConversationUrlPattern))
            {
                conversation = site.GetUrlConversation(page.Url) ?? string.Empty;
            }
            else
            {
                var conversationLocator = page.Locator(site.ConversationSelector);
                if (await conversationLocator.CountAsync() != 1)
                {
                    return new BrowserChatSnapshot(page.Url, title, string.Empty, string.Empty, false);
                }

                conversation = (await conversationLocator.InnerTextAsync()).Trim();
            }

            if (string.IsNullOrWhiteSpace(conversation))
            {
                return new BrowserChatSnapshot(page.Url, title, string.Empty, string.Empty, false);
            }

            var modernChatGptTurns = page.Locator("[data-virtualized-turn]");
            var useModernChatGpt = string.Equals(site.Name, "ChatGPT", StringComparison.OrdinalIgnoreCase)
                && await modernChatGptTurns.CountAsync() > 0;
            var lastTurn = modernChatGptTurns.Last;
            string? turnKey = null;
            if (useModernChatGpt)
            {
                var keys = lastTurn.Locator("[data-turn-key]");
                if (await keys.CountAsync() != 1
                    || string.IsNullOrEmpty(turnKey = await keys.First.GetAttributeAsync("data-turn-key")))
                {
                    throw new InvalidOperationException("Identità dell'ultimo turno ChatGPT non disponibile.");
                }
            }

            var messages = useModernChatGpt
                ? lastTurn.Locator("[data-content-search-unit-key]:has(> [data-conversation-role='assistant']) > [data-response-body]")
                : page.Locator(site.ResponseSelector);
            var count = await messages.CountAsync();
            if (count == 0 || (useModernChatGpt && count != 1))
            {
                if (waitForComplete)
                {
                    throw new InvalidOperationException(useModernChatGpt
                        ? "L'ultimo turno ChatGPT non contiene una risposta assistente univoca."
                        : $"Nessun messaggio assistente riconosciuto su {site.Name}; il selettore va verificato.");
                }

                return new BrowserChatSnapshot(page.Url, title, conversation, string.Empty, false);
            }

            var latest = messages.Last;
            var latestText = string.Empty;
            var stableCount = 0;
            var lastBusy = false;
            for (var attempt = 0; attempt < (waitForComplete ? 30 : 1); attempt++)
            {
                cancellationToken.ThrowIfCancellationRequested();
                if (useModernChatGpt)
                {
                    await ValidateModernChatGptTurnAsync(lastTurn, messages, turnKey!);
                }

                var text = await latest.InnerTextAsync();
                var html = await latest.InnerHTMLAsync();
                var isBusy = string.Equals(
                    await latest.GetAttributeAsync("aria-busy"),
                    "true",
                    StringComparison.OrdinalIgnoreCase)
                    || await HasVisibleBusyIndicatorAsync();
                if (useModernChatGpt)
                {
                    var states = lastTurn.Locator("[data-talvt-turn-state]");
                    isBusy |= await states.CountAsync() != 1
                        || !string.Equals(
                            await states.First.GetAttributeAsync("data-talvt-turn-state"),
                            "complete",
                            StringComparison.Ordinal);
                    await ValidateModernChatGptTurnAsync(lastTurn, messages, turnKey!);
                }
                lastBusy = isBusy;
                stableCount = !isBusy && string.Equals(text, latestText, StringComparison.Ordinal)
                    ? stableCount + 1
                    : 0;
                latestText = text;
                if (!waitForComplete)
                {
                    return new BrowserChatSnapshot(
                        page.Url,
                        title,
                        conversation,
                        latestText,
                        !isBusy,
                        html);
                }

                if (stableCount >= 2)
                {
                    return new BrowserChatSnapshot(page.Url, title, conversation, latestText, true, html);
                }

                await Task.Delay(TimeSpan.FromMilliseconds(500), cancellationToken);
            }

            if (waitForComplete)
            {
                throw new InvalidOperationException(lastBusy
                    ? $"La chat {site.Name} sembra ancora generare una risposta; verificare il selettore di attività."
                    : $"Il testo dell'ultimo messaggio {site.Name} non è stabile o è vuoto.");
            }

            return new BrowserChatSnapshot(page.Url, title, conversation, latestText, false, await latest.InnerHTMLAsync());
        }

        private static async Task ValidateModernChatGptTurnAsync(
            ILocator lastTurn, ILocator messages, string expectedTurnKey)
        {
            var keys = lastTurn.Locator("[data-turn-key]");
            if (await keys.CountAsync() != 1
                || !string.Equals(await keys.First.GetAttributeAsync("data-turn-key"), expectedTurnKey, StringComparison.Ordinal)
                || await messages.CountAsync() != 1)
            {
                throw new InvalidOperationException("L'ultimo turno ChatGPT è cambiato; lettura annullata.");
            }
        }

        private async Task<bool> HasVisibleBusyIndicatorAsync()
        {
            if (string.IsNullOrWhiteSpace(site.BusySelector))
            {
                return false;
            }

            var indicators = page.Locator(site.BusySelector);
            var count = await indicators.CountAsync();
            for (var index = 0; index < count; index++)
            {
                if (await indicators.Nth(index).IsVisibleAsync())
                {
                    return true;
                }
            }

            return false;
        }

        public async Task SendTextAsync(
            string text,
            string expectedUrl,
            string expectedConversation,
            CancellationToken cancellationToken = default)
        {
            cancellationToken.ThrowIfCancellationRequested();
            await ValidateTargetAsync(expectedUrl, expectedConversation, cancellationToken);
            var input = page.Locator(site.InputSelector).Last;
            await input.FillAsync(text, new LocatorFillOptions { Timeout = 10_000 });
            await ValidateTargetAsync(expectedUrl, expectedConversation, cancellationToken);
            var sendButton = page.Locator(site.SendSelector).Last;
            if (await sendButton.CountAsync() > 0 && await sendButton.IsEnabledAsync())
            {
                await ValidateTargetAsync(expectedUrl, expectedConversation, cancellationToken);
                await sendButton.ClickAsync(new LocatorClickOptions { Timeout = 10_000 });
            }
            else
            {
                await ValidateTargetAsync(expectedUrl, expectedConversation, cancellationToken);
                await input.PressAsync("Enter", new LocatorPressOptions { Timeout = 10_000 });
            }
        }

        private async Task ValidateTargetAsync(
            string expectedUrl,
            string expectedConversation,
            CancellationToken cancellationToken)
        {
            var snapshot = await CaptureAsync(waitForComplete: false, cancellationToken);
            if (!string.Equals(expectedUrl, snapshot.Url, StringComparison.Ordinal)
                || !string.Equals(expectedConversation, snapshot.Conversation, StringComparison.Ordinal))
            {
                throw new InvalidOperationException("La scheda o la conversazione è cambiata; il testo non verrà inviato.");
            }
        }
    }
}

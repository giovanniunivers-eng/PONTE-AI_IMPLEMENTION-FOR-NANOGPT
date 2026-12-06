using PonteAI.Agents;
using PonteAI.Api;
using PonteAI.Browser;
using Microsoft.Playwright;

namespace PonteAI.Cli;

public static class ProjectCli
{
    private const string Usage =
        "Uso: POINT.cmd progetto --provider openrouter|huggingface --modello <modello> " +
        "--cartella <percorso-assoluto> --incarico <testo> [--endpoint <url>]\n" +
        "     POINT.cmd chat [--provider gemini|chatgpt] --conversazione <url-chat> (--incarico <testo> | --incarico-stdin)\n" +
        "     POINT.cmd chat --provider gemini --nuova (--incarico <testo> | --incarico-stdin)\n" +
        "     POINT.cmd chat --conversazione <url-chatgpt> --diagnostica\n" +
        "     POINT.cmd agenti";

    public static async Task<int> RunAsync(
        string[] args, ProjectTaskRunner runner, TextWriter output, TextWriter error,
        CancellationToken cancellationToken = default,
        Func<BrowserChatService>? browserFactory = null)
    {
        if (args.Length > 0 && args[0] == "chat")
        {
            return await RunBrowserChatAsync(args, output, error, cancellationToken, browserFactory);
        }
        if (args.Length == 1 && args[0] == "agenti")
        {
            foreach (var name in new[] { "copilot", "codex" })
            {
                var status = DesktopAgentAvailability.Get(name);
                await output.WriteLineAsync(
                    $"{status.Name}: {(status.FoundOnPath ? "trovato nel PATH" : "non trovato nel PATH")}. {status.Limitation}");
            }

            return 0;
        }

        if (args.Length == 0 || args[0] is "--help" or "-h" or "aiuto")
        {
            await output.WriteLineAsync(Usage);
            return args.Length == 0 ? 2 : 0;
        }

        if (args[0] != "progetto")
        {
            await error.WriteLineAsync(Usage);
            return 2;
        }

        var options = new Dictionary<string, string>(StringComparer.Ordinal);
        var allowed = new HashSet<string>(StringComparer.Ordinal)
        {
            "--provider", "--modello", "--cartella", "--incarico", "--endpoint"
        };
        for (var index = 1; index < args.Length; index += 2)
        {
            if (index + 1 >= args.Length || !allowed.Contains(args[index])
                || !options.TryAdd(args[index], args[index + 1]))
            {
                await error.WriteLineAsync($"Opzioni non valide o ripetute.{Environment.NewLine}{Usage}");
                return 2;
            }

        }

        if (!options.TryGetValue("--provider", out var provider))
        {
            await error.WriteLineAsync($"Provider obbligatorio.{Environment.NewLine}{Usage}");
            return 2;
        }

        if (provider is "copilot" or "codex")
        {
            var status = DesktopAgentAvailability.Get(provider);
            await error.WriteLineAsync(
                $"{status.Name}: {(status.FoundOnPath ? "trovato nel PATH" : "non trovato nel PATH")}. {status.Limitation}");
            return 3;
        }

        if (provider is not ("openrouter" or "huggingface")
            || !options.TryGetValue("--modello", out var model)
            || !options.TryGetValue("--cartella", out var directory)
            || !options.TryGetValue("--incarico", out var instruction)
            || (provider == "openrouter" && options.ContainsKey("--endpoint"))
            || (provider == "huggingface" && !options.ContainsKey("--endpoint")))
        {
            await error.WriteLineAsync($"Opzioni del progetto non valide.{Environment.NewLine}{Usage}");
            return 2;
        }

        try
        {
            var project = new ProjectTask(
                provider == "openrouter" ? ProjectProvider.OpenRouter : ProjectProvider.HuggingFaceEndpoint,
                model, instruction, directory,
                options.GetValueOrDefault("--endpoint"));
            var path = await runner.RunAsync(project, cancellationToken);
            await output.WriteLineAsync(path);
            return 0;
        }
        catch (Exception ex) when (ex is ArgumentException or IOException or InvalidOperationException
                                   or HttpRequestException or System.Text.Json.JsonException
                                   or UnauthorizedAccessException or OperationCanceledException)
        {
            await error.WriteLineAsync($"Incarico non completato: {ex.Message}");
            return 1;
        }
    }

    private static async Task<int> RunBrowserChatAsync(
        string[] args, TextWriter output, TextWriter error, CancellationToken cancellationToken,
        Func<BrowserChatService>? browserFactory)
    {
        var options = new Dictionary<string, string>(StringComparer.Ordinal);
        var diagnose = false;
        var readStdin = false;
        var newConversation = false;
        for (var index = 1; index < args.Length;)
        {
            if (args[index] == "--diagnostica" && !diagnose)
            {
                diagnose = true;
                index++;
                continue;
            }

            if (args[index] == "--incarico-stdin" && !readStdin)
            {
                readStdin = true;
                index++;
                continue;
            }

            if (args[index] == "--nuova" && !newConversation)
            {
                newConversation = true;
                index++;
                continue;
            }

            if (index + 1 >= args.Length
                || args[index] is not ("--conversazione" or "--incarico" or "--provider")
                || !options.TryAdd(args[index], args[index + 1]))
            {
                await error.WriteLineAsync($"Opzioni chat non valide.{Environment.NewLine}{Usage}");
                return 2;
            }

            index += 2;
        }

        options.TryGetValue("--incarico", out var prompt);
        options.TryGetValue("--conversazione", out var url);
        var provider = options.GetValueOrDefault("--provider", "chatgpt");
        if ((newConversation ? url is not null || provider != "gemini" || diagnose : string.IsNullOrWhiteSpace(url))
            || provider is not ("gemini" or "chatgpt")
            || (diagnose ? readStdin || prompt is not null || provider != "chatgpt"
                : readStdin ? prompt is not null || !Console.IsInputRedirected
                : string.IsNullOrWhiteSpace(prompt) || prompt.Length > 4_000))
        {
            await error.WriteLineAsync($"Indicare una conversazione o usare --provider gemini --nuova e scegliere un incarico o la diagnostica.{Environment.NewLine}{Usage}");
            return 2;
        }

        try
        {
            if (readStdin)
            {
                var buffer = new char[4_003];
                var length = await Console.In.ReadBlockAsync(buffer, cancellationToken);
                prompt = new string(buffer, 0, length).TrimEnd('\r', '\n');
                if (length == buffer.Length || string.IsNullOrWhiteSpace(prompt) || prompt.Length > 4_000)
                {
                    await error.WriteLineAsync("L'incarico da stdin deve contenere da 1 a 4.000 caratteri.");
                    return 2;
                }
            }

            await using var browser = browserFactory?.Invoke() ?? new BrowserChatService();
            await browser.ConnectAsync(cancellationToken);
            if (diagnose)
            {
                await output.WriteLineAsync(await browser.DiagnoseChatGptAsync(url!, cancellationToken));
                return 0;
            }

            var reply = newConversation
                ? await browser.ExchangeNewGeminiAsync(prompt!, cancellationToken)
                : await browser.ExchangeTextAsync(provider == "gemini" ? "Gemini" : "ChatGPT", url!, prompt!, cancellationToken);
            await output.WriteLineAsync(reply.Text);
            return 0;
        }
        catch (Exception ex) when (ex is ArgumentException or IOException or InvalidOperationException
                                   or PlaywrightException or TimeoutException or OperationCanceledException)
        {
            await error.WriteLineAsync($"Chat non completata: {ex.Message}");
            return 1;
        }
    }
}

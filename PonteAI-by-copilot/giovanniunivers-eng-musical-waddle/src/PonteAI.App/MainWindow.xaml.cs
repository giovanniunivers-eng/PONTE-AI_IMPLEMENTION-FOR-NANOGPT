using System.Windows;
using PonteAI.Agents;
using PonteAI.Api;
using PonteAI.Browser;
using PonteAI.Core.Commands;
using PonteAI.Mcp;

namespace PonteAI.App;

public partial class MainWindow : Window
{
    private readonly CommandCoordinator _coordinator;
    private readonly McpServerHost _mcpHost;
    private readonly BrowserChatService _browser;
    private readonly ApiChatClient _api;
    private readonly ProjectTaskRunner _projectTasks;
    private BrowserProposal? _activeBrowserProposal;
    private string? _previewedBrowserReply;

    public MainWindow(
        CommandCoordinator coordinator,
        McpServerHost mcpHost,
        BrowserChatService browser,
        ApiChatClient api,
        ProjectTaskRunner? projectTasks = null)
    {
        InitializeComponent();
        _coordinator = coordinator;
        _mcpHost = mcpHost;
        _browser = browser;
        _api = api;
        _projectTasks = projectTasks ?? new ProjectTaskRunner();
        InitializeWorkflow();
        DashboardStatus.Text =
            $"Server MCP: attivo su {_mcpHost.Endpoint}\n" +
            $"Token MCP di sessione: {_mcpHost.Token}\n" +
            $"Hugging Face: {(string.IsNullOrWhiteSpace(Environment.GetEnvironmentVariable("HF_TOKEN")) ? "chiave non configurata" : "chiave presente")}\n" +
            $"OpenRouter: {(string.IsNullOrWhiteSpace(Environment.GetEnvironmentVariable("OPENROUTER_API_KEY")) ? "chiave non configurata" : "chiave presente")}\n" +
            "Browser: usa il profilo isolato di POINT, non quello personale.";
        McpConfigBox.Text = ClientConfiguration.CreateMcpSnippet(_mcpHost.Endpoint, _mcpHost.Token, "Copilot CLI / client MCP");
        RefreshApprovals();
        RefreshAudit();
    }

    private void ChooseProjectDirectory_Click(object sender, RoutedEventArgs e)
    {
        var dialog = new Microsoft.Win32.OpenFolderDialog { Title = "Scegli la cartella del progetto" };
        if (dialog.ShowDialog(this) == true)
        {
            ProjectDirectoryBox.Text = dialog.FolderName;
        }
    }

    private async void RunProjectTask_Click(object sender, RoutedEventArgs e)
    {
        RunProjectTaskButton.IsEnabled = false;
        ProjectResultBox.Clear();
        try
        {
            var task = new ProjectTask(
                ProjectProviderBox.SelectedIndex == 1
                    ? ProjectProvider.HuggingFaceEndpoint
                    : ProjectProvider.OpenRouter,
                ProjectModelBox.Text,
                ProjectInstructionBox.Text,
                ProjectDirectoryBox.Text,
                ProjectEndpointBox.Text);
            ProjectStatus.Text = "Incarico in corso…";
            var output = await _projectTasks.RunAsync(task);
            ProjectResultBox.Text = $"Documento creato:{Environment.NewLine}{output}";
            ProjectStatus.Text = "Documento creato.";
        }
        catch (Exception ex)
        {
            ProjectStatus.Text = $"Incarico non completato: {ex.Message}";
        }
        finally
        {
            RunProjectTaskButton.IsEnabled = true;
        }
    }

    private async void SendApiPrompt_Click(object sender, RoutedEventArgs e)
    {
        SendApiPromptButton.IsEnabled = false;
        ApiOutputBox.Clear();
        try
        {
            ApiStatus.Text = "Richiesta in corso…";
            var provider = ProviderBox.SelectedIndex == 1 ? ApiProvider.OpenRouter : ApiProvider.HuggingFace;
            var response = await _api.AskAsync(provider, ModelBox.Text.Trim(), ApiPromptBox.Text);
            ApiOutputBox.Text = response.Text;
            if (response.PendingCommandIds.Count > 0)
            {
                ApiOutputBox.AppendText(
                    $"{Environment.NewLine}{Environment.NewLine}Comando in attesa di approvazione: " +
                    string.Join(", ", response.PendingCommandIds));
                RefreshApprovals();
            }

            ApiStatus.Text = "Risposta ricevuta.";
        }
        catch (Exception ex)
        {
            ApiStatus.Text = $"Errore: {ex.Message}";
        }
        finally
        {
            SendApiPromptButton.IsEnabled = true;
        }
    }

    private void RefreshApprovals_Click(object sender, RoutedEventArgs e) => RefreshApprovals();

    private void RefreshApprovals()
    {
        ApprovalList.ItemsSource = _coordinator.GetPending();
        ApprovalScriptEditor.Clear();
    }

    private void ApprovalList_SelectionChanged(object sender, System.Windows.Controls.SelectionChangedEventArgs e)
    {
        if (ApprovalList.SelectedItem is CommandSubmission item)
        {
            ApprovalScriptEditor.Text = item.Script;
        }
    }

    private async void SaveCommandEdit_Click(object sender, RoutedEventArgs e)
    {
        if (ApprovalList.SelectedItem is not CommandSubmission item)
        {
            MessageBox.Show(this, "Selezionare prima una richiesta.", "POINT", MessageBoxButton.OK, MessageBoxImage.Information);
            return;
        }

        if (item.PredefinedOperation is not null)
        {
            MessageBox.Show(
                this,
                "Le proposte browser si approvano o rifiutano solo dalla scheda Canali browser, mentre la stessa conversazione è ancora selezionata.",
                "POINT",
                MessageBoxButton.OK,
                MessageBoxImage.Information);
            return;
        }

        try
        {
            var updated = await _coordinator.EditPendingScriptAsync(item.Id, ApprovalScriptEditor.Text);
            ApprovalScriptEditor.Text = updated.Script;
            ApprovalList.ItemsSource = _coordinator.GetPending();
            ApprovalList.SelectedItem = updated;
        }
        catch (Exception ex)
        {
            MessageBox.Show(this, ex.Message, "Modifica non salvata", MessageBoxButton.OK, MessageBoxImage.Warning);
        }
    }

    private async void Approve_Click(object sender, RoutedEventArgs e)
    {
        if (ApprovalList.SelectedItem is not CommandSubmission item)
        {
            MessageBox.Show(this, "Selezionare prima una richiesta.", "POINT", MessageBoxButton.OK, MessageBoxImage.Information);
            return;
        }

        if (item.PredefinedOperation is not null)
        {
            MessageBox.Show(
                this,
                "Approva la proposta nella scheda Canali browser, con la stessa conversazione selezionata.",
                "POINT",
                MessageBoxButton.OK,
                MessageBoxImage.Information);
            return;
        }

        var answer = MessageBox.Show(
            this,
            $"Eseguire questo comando senza privilegi elevati?{Environment.NewLine}{Environment.NewLine}{item.Script}",
            "Conferma esecuzione PowerShell",
            MessageBoxButton.YesNo,
            MessageBoxImage.Warning);
        if (answer != MessageBoxResult.Yes)
        {
            return;
        }

        try
        {
            var result = await _coordinator.ApproveAsync(item.Id);
            RefreshApprovals();
            ApprovalScriptEditor.Text = $"{result.State} (exit code {result.ExitCode}){Environment.NewLine}{result.Output}{result.Error}";
            await RefreshAuditAsync();
        }
        catch (Exception ex)
        {
            RefreshApprovals();
            ApprovalScriptEditor.Text = $"Errore durante l'esecuzione: {ex.Message}";
        }
    }

    private async void Deny_Click(object sender, RoutedEventArgs e)
    {
        if (ApprovalList.SelectedItem is not CommandSubmission item)
        {
            return;
        }

        if (item.PredefinedOperation is not null)
        {
            MessageBox.Show(
                this,
                "Le proposte browser si rifiutano dalla scheda Canali browser, mentre la stessa conversazione è ancora selezionata.",
                "POINT",
                MessageBoxButton.OK,
                MessageBoxImage.Information);
            return;
        }

        try
        {
            await _coordinator.DenyAsync(item.Id);
            RefreshApprovals();
            await RefreshAuditAsync();
        }
        catch (Exception ex)
        {
            RefreshApprovals();
            ApprovalScriptEditor.Text = $"Rifiuto non registrato: {ex.Message}";
        }
    }

    private void StartChrome_Click(object sender, RoutedEventArgs e)
    {
        try
        {
            using var chrome = _browser.StartDedicatedChrome();
            BrowserStatus.Text = "Profilo Chrome POINT avviato. Apri la chat, accedi se richiesto e premi Collega CDP.";
        }
        catch (Exception ex)
        {
            BrowserStatus.Text = $"Errore: {ex.Message}";
        }

        WorkflowBrowserStatus.Text = BrowserStatus.Text;
    }

    private async void ConnectBrowser_Click(object sender, RoutedEventArgs e)
    {
        await RunBrowserActionAsync("Collegamento al profilo Chrome POINT…", "Errore collegamento", async () =>
        {
            SetBrowserPages([], updateWorkflowTargets: false);
            await _browser.ConnectAsync();
            await RefreshBrowserPagesAsync();
        }, browserSetup: true);
    }

    private async void RefreshBrowserPages_Click(object sender, RoutedEventArgs e)
    {
        await RunBrowserActionAsync(
            "Ricerca delle conversazioni…", "Errore lettura schede", RefreshBrowserPagesAsync, browserSetup: true);
    }

    private async Task RefreshBrowserPagesAsync()
    {
        var pages = await _browser.RefreshPagesAsync();
        var current = BrowserConversationBox.SelectedItem as BrowserPageSelection;
        var selection = pages.FirstOrDefault(page => current is not null && page.Id == current.Id && page.Url == current.Url)
            ?? (pages.Count == 1 ? pages[0] : null);
        SetBrowserPages(pages, selection);
        BrowserStatus.Text = pages.Count == 0
            ? "Nessuna conversazione aperta. Dalla pagina iniziale di Gemini puoi inviare il primo messaggio con Invia a nuova chat Gemini."
            : $"{pages.Count} conversazioni disponibili nel profilo Chrome POINT.";
        WorkflowBrowserStatus.Text =
            "Chrome POINT collegato. Scegli una chat Gemini oppure lascia aperta una sola pagina iniziale di Gemini.";
    }

    private void SetBrowserPages(
        IReadOnlyList<BrowserPageSelection> pages,
        BrowserPageSelection? selection = null,
        bool updateWorkflowTargets = true)
    {
        BrowserConversationBox.ItemsSource = pages;
        BrowserConversationBox.SelectedItem = selection;
        ResetBrowserProposal();
        if (updateWorkflowTargets)
        {
            SetWorkflowGeminiTargets(pages);
        }
    }

    private void BrowserConversationBox_SelectionChanged(
        object sender,
        System.Windows.Controls.SelectionChangedEventArgs e)
    {
        ResetBrowserProposal();
    }

    private void ResetBrowserProposal()
    {
        _activeBrowserProposal = null;
        _previewedBrowserReply = null;
        BrowserProposalBox.Clear();
        BrowserDecisionOutput.Text = string.Empty;
        BrowserReplyBox.Clear();
        BrowserReplyPreviewBox.Text = "Risposta vuota: prima approva o rifiuta una proposta.";
        ApproveBrowserProposalButton.IsEnabled = false;
        RejectBrowserProposalButton.IsEnabled = false;
        BrowserReplyBox.IsEnabled = false;
        PreviewBrowserReplyButton.IsEnabled = false;
        SendBrowserReplyButton.IsEnabled = false;
    }

    private async void SendBrowserPrompt_Click(object sender, RoutedEventArgs e)
    {
        if (BrowserConversationBox.SelectedItem is not BrowserPageSelection selection)
        {
            BrowserStatus.Text = "Seleziona una conversazione o usa Invia a nuova chat Gemini dalla pagina iniziale di Gemini.";
            return;
        }

        await SendBrowserPromptAsync(selection);
    }

    private async void SendNewGeminiPrompt_Click(object sender, RoutedEventArgs e) =>
        await SendBrowserPromptAsync(null);

    private async Task SendBrowserPromptAsync(BrowserPageSelection? selection)
    {
        var prompt = BrowserPromptBox.Text;
        await RunBrowserActionAsync("Invio e attesa della risposta…", "Errore di chat", async () =>
        {
            ResetBrowserProposal();
            BrowserOutputBox.Clear();
            var reply = selection switch
            {
                null => await _browser.ExchangeNewGeminiAsync(prompt),
                { SiteName: "Gemini" or "ChatGPT" } =>
                    await _browser.ExchangeTextAsync(selection.SiteName, selection.Url, prompt),
                _ => await _browser.SendAsync(selection.Id, prompt)
            };

            BrowserOutputBox.Text = reply.Text;
            try
            {
                var pages = await _browser.RefreshPagesAsync();
                var matches = pages.Where(page => selection is null
                    ? page.SiteName == "Gemini" && page.Url == reply.ConversationUrl
                    : page.Id == selection.Id && page.Url == selection.Url).Take(2).ToArray();
                SetBrowserPages(pages, matches.Length == 1 ? matches[0] : null);
                BrowserStatus.Text = matches.Length == 1
                    ? "Risposta ricevuta. Puoi continuare nella stessa conversazione."
                    : "Risposta ricevuta. Aggiorna le schede e seleziona una conversazione per continuare.";
            }
            catch (Exception ex)
            {
                SetBrowserPages([], updateWorkflowTargets: false);
                BrowserStatus.Text = $"Risposta ricevuta. Aggiornamento schede non riuscito: {ex.Message}";
            }
        });
    }

    private async Task RunBrowserActionAsync(string working, string error, Func<Task> action, bool browserSetup = false)
    {
        if (!BrowserMessageActions.IsEnabled)
        {
            return;
        }

        SetBrowserActionsEnabled(false);
        BrowserStatus.Text = working;
        if (browserSetup)
        {
            WorkflowBrowserStatus.Text = working;
        }

        try
        {
            await action();
        }
        catch (Exception ex)
        {
            BrowserStatus.Text = $"{error}: {ex.Message}";
            if (browserSetup)
            {
                WorkflowBrowserStatus.Text = BrowserStatus.Text;
            }
        }
        finally
        {
            SetBrowserActionsEnabled(true);
        }
    }

    private void SetBrowserActionsEnabled(bool enabled)
    {
        BrowserSetupActions.IsEnabled = enabled;
        BrowserConversationBox.IsEnabled = enabled;
        BrowserMessageActions.IsEnabled = enabled;
        BrowserDecisionActions.IsEnabled = enabled;
        BrowserReplyActions.IsEnabled = enabled;
        WorkflowConfiguration.IsEnabled = enabled;
        StartWorkflowButton.IsEnabled = enabled;
        UpdateWorkflowPowerShellSelection();
    }

    private async void ReadBrowserProposal_Click(object sender, RoutedEventArgs e)
    {
        await RunBrowserActionAsync("Lettura della proposta…", "Proposta non accettata", async () =>
        {
            ResetBrowserProposal();
            if (BrowserConversationBox.SelectedItem is not BrowserPageSelection selection)
            {
                throw new InvalidOperationException("Selezionare una scheda e una conversazione prima della lettura.");
            }

            var proposal = await _browser.ReadProposalAsync(selection.Id);
            _activeBrowserProposal = proposal;
            _previewedBrowserReply = null;
            BrowserProposalBox.Text =
                $"Ultimo messaggio completo della chat:{Environment.NewLine}{proposal.AssistantMessage}" +
                $"{Environment.NewLine}{Environment.NewLine}Operazione predefinita rilevata: {proposal.Context.Operation}" +
                $"{Environment.NewLine}Anteprima PowerShell fissa (non modificabile):{Environment.NewLine}{proposal.PreviewScript}";
            BrowserDecisionOutput.Text = "Nessun comando eseguito. Scegli Approva o Rifiuta.";
            ApproveBrowserProposalButton.IsEnabled = true;
            RejectBrowserProposalButton.IsEnabled = true;
            BrowserStatus.Text = "Proposta caricata localmente; nessun output verrà inviato alla chat.";
        });
    }

    private async void DiagnoseChatGpt_Click(object sender, RoutedEventArgs e)
    {
        await RunBrowserActionAsync("Diagnostica ChatGPT in corso…", "Diagnostica non eseguita", async () =>
        {
            if (BrowserConversationBox.SelectedItem is not BrowserPageSelection selection)
            {
                throw new InvalidOperationException("Selezionare prima una conversazione ChatGPT.");
            }

            var result = await _browser.DiagnoseChatGptAsync(selection.Id);
            if (BrowserConversationBox.SelectedItem is not BrowserPageSelection current || current.Id != selection.Id)
            {
                throw new InvalidOperationException("La selezione è cambiata; risultato scartato.");
            }

            var directory = System.IO.Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "PonteAI");
            System.IO.Directory.CreateDirectory(directory);
            var path = System.IO.Path.Combine(directory, "diagnostica-chatgpt.json");
            await System.IO.File.WriteAllTextAsync(path, result);
            BrowserOutputBox.Text = result;
            BrowserStatus.Text = $"Diagnostica strutturale salvata in {path}. Nessun testo della chat.";
        });
    }

    private async void ApproveBrowserProposal_Click(object sender, RoutedEventArgs e)
    {
        if (_activeBrowserProposal is not { } proposal)
        {
            return;
        }

        var answer = MessageBox.Show(
            this,
            $"Eseguire solo questa operazione predefinita?{Environment.NewLine}{Environment.NewLine}{proposal.PreviewScript}{Environment.NewLine}{Environment.NewLine}Nessun parametro o script della chat verrà eseguito.",
            "Approvazione locale",
            MessageBoxButton.YesNo,
            MessageBoxImage.Warning);
        if (answer != MessageBoxResult.Yes)
        {
            return;
        }

        await DecideBrowserProposalAsync(proposal, approved: true);
    }

    private async void RejectBrowserProposal_Click(object sender, RoutedEventArgs e)
    {
        if (_activeBrowserProposal is not { } proposal)
        {
            return;
        }

        await DecideBrowserProposalAsync(proposal, approved: false);
    }

    private async Task DecideBrowserProposalAsync(BrowserProposal proposal, bool approved)
    {
        var working = approved ? "Esecuzione PowerShell in corso…" : "Registrazione del rifiuto…";
        var error = approved ? "Operazione non approvata o non eseguita" : "Rifiuto non registrato";
        await RunBrowserActionAsync(working, error, async () =>
        {
            _browser.BeginDecision(proposal.Context);
            try
            {
                if (BrowserConversationBox.SelectedItem is not BrowserPageSelection page
                    || page.Id != proposal.Context.SelectionId)
                {
                    throw new InvalidOperationException("La selezione della chat è cambiata.");
                }

                await _browser.ValidateProposalAsync(proposal.Context);
                var pending = await _coordinator.SubmitPredefinedAsync(
                    $"Browser {page.SiteName}",
                    proposal.Context.Operation);
                if (approved)
                {
                    var result = await _coordinator.ApproveAsync(
                        pending.Id,
                        beforeExecutionValidation: cancellationToken =>
                            _browser.ValidateProposalAsync(proposal.Context, cancellationToken));
                    BrowserDecisionOutput.Text =
                        $"{result.State} (exit code {result.ExitCode}) — risultato solo locale:{Environment.NewLine}{result.Output ?? result.Error}";
                }
                else
                {
                    await _coordinator.DenyAsync(pending.Id);
                    BrowserDecisionOutput.Text = "Proposta rifiutata.";
                }

                _browser.CompleteDecision(proposal.Context, approved);
            }
            catch
            {
                _browser.CancelDecision(proposal.Context);
                throw;
            }

            FinishBrowserDecision();
            RefreshApprovals();
            await RefreshAuditAsync();
        });
        if (BrowserReplyBox.IsEnabled)
        {
            BrowserReplyBox.Focus();
        }
    }

    private void FinishBrowserDecision()
    {
        ApproveBrowserProposalButton.IsEnabled = false;
        RejectBrowserProposalButton.IsEnabled = false;
        BrowserReplyBox.IsEnabled = true;
        PreviewBrowserReplyButton.IsEnabled = true;
        BrowserStatus.Text = "Decisione registrata localmente. Per rispondere, scrivi e conferma un testo breve.";
    }

    private void BrowserReplyBox_TextChanged(object sender, System.Windows.Controls.TextChangedEventArgs e)
    {
        _previewedBrowserReply = null;
        BrowserReplyPreviewBox.Text = "Anteprima da aggiornare dopo la modifica del testo.";
        SendBrowserReplyButton.IsEnabled = false;
    }

    private void PreviewBrowserReply_Click(object sender, RoutedEventArgs e)
    {
        try
        {
            BrowserChatService.ValidateReplyText(BrowserReplyBox.Text);
            _previewedBrowserReply = BrowserReplyBox.Text;
            BrowserReplyPreviewBox.Text = $"Anteprima del testo che sarà inviato:{Environment.NewLine}{_previewedBrowserReply}";
            SendBrowserReplyButton.IsEnabled = true;
        }
        catch (Exception ex)
        {
            BrowserReplyPreviewBox.Text = $"Testo non valido: {ex.Message}";
            SendBrowserReplyButton.IsEnabled = false;
        }
    }

    private async void SendBrowserReply_Click(object sender, RoutedEventArgs e)
    {
        if (_activeBrowserProposal is not { } proposal
            || _previewedBrowserReply is not { } reply
            || !string.Equals(BrowserReplyBox.Text, reply, StringComparison.Ordinal))
        {
            SendBrowserReplyButton.IsEnabled = false;
            BrowserStatus.Text = "Aggiorna l'anteprima dopo aver modificato il testo.";
            return;
        }

        var answer = MessageBox.Show(
            this,
            $"Inviare alla stessa conversazione questo testo?{Environment.NewLine}{Environment.NewLine}{reply}{Environment.NewLine}{Environment.NewLine}Nessun risultato PowerShell verrà aggiunto.",
            "Conferma distinta di invio",
            MessageBoxButton.YesNo,
            MessageBoxImage.Question);
        if (answer != MessageBoxResult.Yes)
        {
            return;
        }

        SendBrowserReplyButton.IsEnabled = false;
        await RunBrowserActionAsync("Invio della risposta…", "Risposta non inviata", async () =>
        {
            await _browser.SendConfirmedReplyAsync(proposal.Context, reply);
            BrowserReplyBox.Clear();
            BrowserReplyPreviewBox.Text = "Risposta inviata esplicitamente alla conversazione selezionata.";
            _previewedBrowserReply = null;
            BrowserStatus.Text = "Invio completato. La risposta dell'assistente non viene letta o inoltrata automaticamente.";
        });
    }

    private void CopyMcpConfig_Click(object sender, RoutedEventArgs e)
    {
        Clipboard.SetText(McpConfigBox.Text);
    }

    private async void RefreshAudit_Click(object sender, RoutedEventArgs e) => await RefreshAuditAsync();

    private void RefreshAudit()
    {
        _ = RefreshAuditAsync();
    }

    private async Task RefreshAuditAsync()
    {
        try
        {
            AuditList.ItemsSource = await _coordinator.GetRecentAuditAsync();
        }
        catch (Exception ex)
        {
            AuditDetails.Text = $"Errore lettura registro: {ex.Message}";
        }
    }

    private void AuditList_SelectionChanged(object sender, System.Windows.Controls.SelectionChangedEventArgs e)
    {
        if (AuditList.SelectedItem is CommandAuditEntry entry)
        {
            AuditDetails.Text =
                $"{entry.UpdatedAt:G} — {entry.Decision} — {entry.Source}{Environment.NewLine}" +
                $"ID: {entry.Id}{Environment.NewLine}Exit code: {entry.ExitCode}{Environment.NewLine}{Environment.NewLine}" +
                $"{entry.Script}{Environment.NewLine}{Environment.NewLine}{entry.Output}";
        }
    }
}

using System.IO;
using System.Windows;
using Microsoft.Win32;
using PonteAI.Api;
using PonteAI.Browser;

namespace PonteAI.App;

public partial class MainWindow
{
    private static readonly WorkflowGeminiTarget NewGeminiChat = new("Nuova conversazione Gemini", null);
    private readonly AutonomousWorkflowRunner _workflowRunner = new();
    private readonly HuggingFaceWorkflowClient _workflowHuggingFace = new();
    private IReadOnlyList<WorkflowGeminiTarget> _workflowGeminiTargets = [NewGeminiChat];
    private string? _workflowFilePath;
    private CancellationTokenSource? _workflowCancellation;
    private Task? _workflowTask;

    private void InitializeWorkflow()
    {
        WorkflowEndpointBox.Text = HuggingFaceWorkflowClient.DefaultEndpoint;
        WorkflowModelBox.Text = HuggingFaceWorkflowClient.DefaultModel;
        WorkflowTaskBox.MaxLength = AutonomousWorkflowRunner.MaximumTaskLength;
        WorkflowGeminiBox.ItemsSource = _workflowGeminiTargets;
        WorkflowGeminiBox.SelectedItem = NewGeminiChat;
        WorkflowPowerShellModeBox.SelectionChanged += (_, _) => UpdateWorkflowPowerShellSelection();
        UpdateWorkflowPowerShellSelection();
    }

    private void SetWorkflowGeminiTargets(IReadOnlyList<BrowserPageSelection> pages)
    {
        var current = WorkflowGeminiBox.SelectedItem as WorkflowGeminiTarget;
        _workflowGeminiTargets = [
            NewGeminiChat,
            .. pages.Where(page => page.SiteName == "Gemini")
                .Select(page => new WorkflowGeminiTarget(page.DisplayName, page.Url))
        ];
        var matching = _workflowGeminiTargets.Where(target => current is not null && target.Url == current.Url)
            .Take(2).ToArray();
        WorkflowGeminiBox.ItemsSource = _workflowGeminiTargets;
        WorkflowGeminiBox.SelectedItem = matching.Length == 1 ? matching[0] : null;
    }

    private void RememberWorkflowGeminiTarget(string url)
    {
        var target = _workflowGeminiTargets.FirstOrDefault(item => item.Url == url);
        if (target is null)
        {
            target = new WorkflowGeminiTarget($"Gemini — {new Uri(url).AbsolutePath}", url);
            _workflowGeminiTargets = [.. _workflowGeminiTargets, target];
            WorkflowGeminiBox.ItemsSource = _workflowGeminiTargets;
        }

        WorkflowGeminiBox.SelectedItem = target;
    }

    private void ChooseWorkflowFile_Click(object sender, RoutedEventArgs e)
    {
        var dialog = new OpenFileDialog
        {
            Title = "Scegli un documento per la ricerca",
            Filter = "Testo e Markdown (*.txt;*.md;*.markdown)|*.txt;*.md;*.markdown",
            CheckFileExists = true
        };
        if (dialog.ShowDialog(this) != true)
        {
            return;
        }

        _workflowFilePath = dialog.FileName;
        WorkflowFileStatus.Text = Path.GetFileName(dialog.FileName);
        WorkflowFileStatus.ToolTip = dialog.FileName;
        ClearWorkflowFileButton.IsEnabled = true;
    }

    private void ClearWorkflowFile_Click(object sender, RoutedEventArgs e)
    {
        _workflowFilePath = null;
        WorkflowFileStatus.Text = "Nessun file selezionato.";
        WorkflowFileStatus.ToolTip = null;
        ClearWorkflowFileButton.IsEnabled = false;
    }

    private void StartWorkflow_Click(object sender, RoutedEventArgs e)
    {
        if (!BrowserMessageActions.IsEnabled || _workflowTask is { IsCompleted: false })
        {
            return;
        }

        _workflowTask = RunWorkflowAsync();
    }

    private async Task RunWorkflowAsync()
    {
        var task = WorkflowTaskBox.Text.Trim();
        if (task.Length == 0)
        {
            WorkflowStatus.Text = "Scrivi un incarico prima di avviare il flusso.";
            WorkflowTaskBox.Focus();
            return;
        }

        if (WorkflowGeminiBox.SelectedItem is not WorkflowGeminiTarget target)
        {
            WorkflowStatus.Text = "Scegli una conversazione Gemini dal menu.";
            return;
        }

        var endpoint = WorkflowEndpointBox.Text.Trim();
        var model = WorkflowModelBox.Text.Trim();
        var sourcePath = _workflowFilePath;
        var initialGeminiUrl = target.Url;
        string? confirmedGeminiUrl = null;
        using var cancellation = BeginWorkflowExecution();
        WorkflowOutputBox.Clear();
        WorkflowProgressBar.Value = 0;

        try
        {
            _workflowHuggingFace.ValidateConfiguration(endpoint, model);
            if (sourcePath is not null && !File.Exists(sourcePath))
            {
                throw new FileNotFoundException("Il documento selezionato non è più disponibile.");
            }

            var runLocalProcedure = GetWorkflowPowerShellProcedure();
            if (!_browser.IsConnected)
            {
                WorkflowStatus.Text = "Collegamento al profilo Chrome POINT…";
                await _browser.ConnectAsync(cancellation.Token);
            }

            WorkflowBrowserStatus.Text = "Chrome POINT collegato.";
            var progress = new Progress<AutonomousWorkflowProgress>(step =>
            {
                if (_workflowCancellation == cancellation && !cancellation.IsCancellationRequested)
                {
                    WorkflowProgressBar.Maximum = step.Total;
                    WorkflowProgressBar.Value = step.Step - 1;
                    WorkflowStatus.Text = $"{step.Step}/{step.Total} · {step.Message}";
                }
            });

            async Task<string> AskGeminiAsync(string prompt, CancellationToken token)
            {
                var expectedUrl = confirmedGeminiUrl ?? initialGeminiUrl;
                var reply = expectedUrl is null
                    ? await _browser.ExchangeNewGeminiAsync(prompt, token)
                    : await _browser.ExchangeTextAsync("Gemini", expectedUrl, prompt, token);

                if (reply.ConversationUrl is not { Length: > 0 } replyUrl
                    || (expectedUrl is not null && !string.Equals(replyUrl, expectedUrl, StringComparison.Ordinal)))
                {
                    throw new InvalidOperationException("POINT non ha potuto identificare con certezza la conversazione Gemini.");
                }

                confirmedGeminiUrl = replyUrl;
                return reply.Text;
            }

            Func<string, CancellationToken, Task<string>>? retrieveContext = sourcePath is null
                ? null
                : (query, token) => new ManagedHuggingFaceRetrieval().RetrieveAsync(query, sourcePath, token);
            WorkflowStatus.Text = "Avvio del flusso…";
            WorkflowOutputBox.Text = await _workflowRunner.RunAsync(
                task,
                AskGeminiAsync,
                (prompt, token) => _workflowHuggingFace.SendAsync(endpoint, model, prompt, token),
                retrieveContext,
                progress,
                cancellation.Token,
                runLocalProcedure: runLocalProcedure);
            WorkflowProgressBar.Value = WorkflowProgressBar.Maximum;
            WorkflowStatus.Text = "Flusso completato.";
        }
        catch (OperationCanceledException) when (cancellation.IsCancellationRequested)
        {
            WorkflowStatus.Text = "Flusso annullato.";
        }
        catch (Exception ex)
        {
            WorkflowStatus.Text = $"Flusso interrotto. {ex.Message}";
        }
        finally
        {
            if (confirmedGeminiUrl is not null)
            {
                RememberWorkflowGeminiTarget(confirmedGeminiUrl);
            }

            EndWorkflowExecution();
        }
    }

    private CancellationTokenSource BeginWorkflowExecution()
    {
        var cancellation = new CancellationTokenSource();
        _workflowCancellation = cancellation;
        SetBrowserActionsEnabled(false);
        WorkflowTaskBox.IsReadOnly = true;
        CancelWorkflowButton.IsEnabled = true;
        WorkflowPowerShellStatus.Text = string.Empty;
        return cancellation;
    }

    private void EndWorkflowExecution()
    {
        _workflowCancellation = null;
        CancelWorkflowButton.IsEnabled = false;
        WorkflowTaskBox.IsReadOnly = false;
        SetBrowserActionsEnabled(true);
    }

    private void CancelWorkflow_Click(object sender, RoutedEventArgs e) => CancelWorkflow();

    private void CancelWorkflow()
    {
        if (_workflowCancellation is not { IsCancellationRequested: false } cancellation)
        {
            return;
        }

        CancelWorkflowButton.IsEnabled = false;
        WorkflowStatus.Text = "Annullamento in corso…";
        cancellation.Cancel();
    }

    internal async Task StopWorkflowAsync()
    {
        if (_workflowTask is { IsCompleted: false } running)
        {
            CancelWorkflow();
            await running;
        }
    }

    private sealed record WorkflowGeminiTarget(string DisplayName, string? Url);
}

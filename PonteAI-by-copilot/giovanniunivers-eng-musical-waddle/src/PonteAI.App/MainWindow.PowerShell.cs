using System.IO;
using System.Windows;
using System.Windows.Controls;
using Microsoft.Win32;
using PonteAI.Core.Commands;

namespace PonteAI.App;

public partial class MainWindow
{
    private SessionPowerShellProcedure? _workflowPowerShellScript;

    private PowerShellMode SelectedPowerShellMode => (PowerShellMode)WorkflowPowerShellModeBox.SelectedIndex;

    private void UpdateWorkflowPowerShellSelection()
    {
        var mode = SelectedPowerShellMode;
        ChooseWorkflowPowerShellButton.Visibility = mode == PowerShellMode.Script ? Visibility.Visible : Visibility.Collapsed;
        WorkflowPowerShellSelection.Text = mode switch
        {
            PowerShellMode.Slicer => "Verifica l’installazione e lo stato locale di 3D Slicer.",
            PowerShellMode.Script when _workflowPowerShellScript is { } script =>
                $"Autorizzato per questa sessione · {Path.GetFileName(script.FilePath)}",
            PowerShellMode.Script => "Seleziona lo script e controlla il contenuto prima di autorizzarlo.",
            _ => string.Empty
        };
        WorkflowPowerShellSelection.ToolTip = mode == PowerShellMode.Script ? _workflowPowerShellScript?.FilePath : null;
        RunPowerShellOnlyButton.IsEnabled = StartWorkflowButton.IsEnabled
            && (mode == PowerShellMode.Slicer || (mode == PowerShellMode.Script && _workflowPowerShellScript is not null));
    }

    private void OpenPowerShell_Click(object sender, RoutedEventArgs e)
    {
        try
        {
            VisiblePowerShell.OpenInteractive();
        }
        catch (Exception ex)
        {
            MessageBox.Show(this, ex.Message, "Avvio PowerShell", MessageBoxButton.OK, MessageBoxImage.Error);
        }
    }

    private void ChooseWorkflowPowerShell_Click(object sender, RoutedEventArgs e)
    {
        var picker = new OpenFileDialog
        {
            Title = "Scegli uno script PowerShell locale",
            Filter = "Script PowerShell (*.ps1)|*.ps1",
            CheckFileExists = true
        };
        if (picker.ShowDialog(this) == true)
        {
            _workflowTask = AuthorizePowerShellAsync(picker.FileName);
        }
    }

    private async Task AuthorizePowerShellAsync(string filePath)
    {
        using var cancellation = BeginWorkflowExecution();
        try
        {
            var procedure = await SessionPowerShellProcedure.LoadAsync(filePath, [], cancellation.Token);
            cancellation.Token.ThrowIfCancellationRequested();
            if (ConfirmPowerShellScript(procedure))
            {
                _workflowPowerShellScript = procedure;
            }
        }
        catch (OperationCanceledException) when (cancellation.IsCancellationRequested)
        {
            WorkflowPowerShellStatus.Text = "Autorizzazione annullata.";
        }
        catch (Exception ex)
        {
            WorkflowPowerShellStatus.Text = $"Script non autorizzato. {ex.Message}";
        }
        finally
        {
            EndWorkflowExecution();
        }
    }

    private bool ConfirmPowerShellScript(SessionPowerShellProcedure procedure)
    {
        var layout = new DockPanel { Margin = new Thickness(12) };
        var heading = new TextBlock
        {
            Text = $"{procedure.FilePath}{Environment.NewLine}Lo script potrà essere eseguito in questa sessione con i permessi dell’account corrente.",
            Margin = new Thickness(4, 4, 4, 8),
            TextWrapping = TextWrapping.Wrap
        };
        DockPanel.SetDock(heading, Dock.Top);
        layout.Children.Add(heading);

        var dialog = new Window
        {
            Title = "Anteprima dello script PowerShell",
            Owner = this,
            WindowStartupLocation = WindowStartupLocation.CenterOwner,
            Width = 740,
            Height = 520,
            ShowInTaskbar = false,
            Content = layout
        };
        var buttons = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right };
        var confirm = new Button { Content = "Autorizza per la sessione" };
        confirm.Click += (_, _) => dialog.DialogResult = true;
        buttons.Children.Add(confirm);
        buttons.Children.Add(new Button { Content = "Annulla", IsCancel = true });
        DockPanel.SetDock(buttons, Dock.Bottom);
        layout.Children.Add(buttons);
        layout.Children.Add(new TextBox
        {
            Text = procedure.Preview,
            IsReadOnly = true,
            AcceptsReturn = true,
            FontFamily = new System.Windows.Media.FontFamily("Consolas"),
            HorizontalScrollBarVisibility = ScrollBarVisibility.Auto,
            VerticalScrollBarVisibility = ScrollBarVisibility.Auto
        });
        return dialog.ShowDialog() == true;
    }

    private void RunPowerShellOnly_Click(object sender, RoutedEventArgs e)
    {
        if (RunPowerShellOnlyButton.IsEnabled && _workflowTask is not { IsCompleted: false })
        {
            _workflowTask = RunPowerShellOnlyAsync();
        }
    }

    private async Task RunPowerShellOnlyAsync()
    {
        using var cancellation = BeginWorkflowExecution();
        WorkflowStatus.Text = "Esecuzione locale in corso…";
        WorkflowProgressBar.IsIndeterminate = true;
        try
        {
            var run = GetWorkflowPowerShellProcedure()
                ?? throw new InvalidOperationException("Seleziona una procedura PowerShell.");
            WorkflowStatus.Text = await run(cancellation.Token);
        }
        catch (OperationCanceledException) when (cancellation.IsCancellationRequested)
        {
            WorkflowStatus.Text = "Esecuzione locale annullata.";
        }
        catch (Exception ex)
        {
            WorkflowStatus.Text = $"Esecuzione locale interrotta. {ex.Message}";
        }
        finally
        {
            WorkflowProgressBar.IsIndeterminate = false;
            EndWorkflowExecution();
        }
    }

    private Func<CancellationToken, Task<string>>? GetWorkflowPowerShellProcedure() => SelectedPowerShellMode switch
    {
        PowerShellMode.Slicer => token => RunVisiblePowerShellAsync(
            "Verifica 3D Slicer",
            ct => VisiblePowerShell.CheckSlicerAsync(TimeSpan.FromSeconds(20), ct),
            token),
        PowerShellMode.Script when _workflowPowerShellScript is { } procedure => token => RunVisiblePowerShellAsync(
            "Procedura PowerShell",
            ct => procedure.ExecuteAsync(TimeSpan.FromMinutes(15), ct),
            token),
        PowerShellMode.Script => throw new InvalidOperationException("Scegli e autorizza prima lo script PowerShell."),
        _ => null
    };

    private async Task<string> RunVisiblePowerShellAsync(
        string label, Func<CancellationToken, Task<int>> execute, CancellationToken cancellationToken)
    {
        WorkflowPowerShellStatus.Text = $"{label} in corso nella finestra PowerShell…";
        int exitCode;
        try
        {
            exitCode = await execute(cancellationToken);
        }
        catch (OperationCanceledException) when (cancellationToken.IsCancellationRequested)
        {
            WorkflowPowerShellStatus.Text = $"{label} annullata.";
            throw;
        }
        catch
        {
            WorkflowPowerShellStatus.Text = $"{label} interrotta.";
            throw;
        }

        WorkflowPowerShellStatus.Text = $"{label} · codice di uscita {exitCode}.";
        if (exitCode != 0)
        {
            throw new InvalidOperationException($"PowerShell ha restituito il codice {exitCode}. Controlla la finestra PowerShell.");
        }

        return $"{label} completata.";
    }

    private enum PowerShellMode
    {
        None,
        Slicer,
        Script
    }
}

using System.IO;
using System.ComponentModel;
using System.Windows;
using PonteAI.Api;
using PonteAI.Browser;
using PonteAI.Core.Commands;
using PonteAI.Mcp;

namespace PonteAI.App;

public partial class App : Application
{
    private McpServerHost? _mcpHost;
    private BrowserChatService? _browser;
    private bool _shutdownInProgress;
    private bool _shutdownComplete;

    protected override async void OnStartup(StartupEventArgs e)
    {
        base.OnStartup(e);

        try
        {
            var dataDirectory = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "PonteAI");
            var coordinator = new CommandCoordinator(
                new DefaultCommandPolicy(),
                new PowerShellExecutor(),
                new SqliteAuditStore(Path.Combine(dataDirectory, "audit.db")));
            await coordinator.InitializeAsync();

            _browser = new BrowserChatService();
            _mcpHost = new McpServerHost();
            await _mcpHost.StartAsync(coordinator);
            var chat = new ApiChatClient(coordinator);

            var window = new MainWindow(coordinator, _mcpHost, _browser, chat);
            window.Closing += MainWindow_Closing;
            MainWindow = window;
            window.Show();
        }
        catch (Exception ex)
        {
            var message = ex.Message;
            try
            {
                await DisposeIntegrationsAsync();
            }
            catch (Exception cleanupError)
            {
                message += Environment.NewLine + cleanupError.Message;
            }

            MessageBox.Show(
                $"Impossibile avviare POINT.{Environment.NewLine}{message}",
                "POINT",
                MessageBoxButton.OK,
                MessageBoxImage.Error);
            Shutdown(1);
        }
    }

    private async void MainWindow_Closing(object? sender, CancelEventArgs e)
    {
        if (_shutdownComplete)
        {
            return;
        }

        e.Cancel = true;
        if (_shutdownInProgress)
        {
            return;
        }

        _shutdownInProgress = true;
        string? shutdownError = null;
        await Task.Yield();
        try
        {
            if (sender is MainWindow mainWindow)
            {
                mainWindow.IsEnabled = false;
                await mainWindow.StopWorkflowAsync();
            }

            await DisposeIntegrationsAsync();
        }
        catch (Exception ex)
        {
            shutdownError = ex.Message;
        }
        finally
        {
            _shutdownComplete = true;
            _shutdownInProgress = false;
        }

        if (shutdownError is not null)
        {
            MessageBox.Show(
                MainWindow,
                $"Chiusura delle integrazioni incompleta: {shutdownError}",
                "POINT",
                MessageBoxButton.OK,
                MessageBoxImage.Warning);
        }

        if (sender is Window window)
        {
            window.Close();
        }
    }

    private async Task DisposeIntegrationsAsync()
    {
        try
        {
            if (_browser is not null)
            {
                await _browser.DisposeAsync();
            }
        }
        finally
        {
            if (_mcpHost is not null)
            {
                await _mcpHost.DisposeAsync();
            }
        }
    }
}

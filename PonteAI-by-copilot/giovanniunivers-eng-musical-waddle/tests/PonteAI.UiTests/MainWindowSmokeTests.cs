using System.IO;
using System.Net;
using System.Net.Http;
using FlaUI.Core;
using FlaUI.Core.AutomationElements;
using FlaUI.Core.Tools;
using FlaUI.UIA3;
using Xunit;

namespace PonteAI.UiTests;

public sealed class MainWindowSmokeTests
{
    [Fact]
    public async Task AppStartsAndShowsMainWindowAndLocalServer()
    {
        var appPath = Path.GetFullPath(Path.Combine(
            AppContext.BaseDirectory,
            "..", "..", "..", "..", "..",
            "src", "PonteAI.App", "bin", "Debug", "net10.0-windows", "PonteAI.App.exe"));
        Assert.True(File.Exists(appPath), $"Eseguibile non trovato: {appPath}");

        using var application = Application.Launch(appPath);
        try
        {
            using var automation = new UIA3Automation();
            var window = Retry.WhileNull(
                () => application.GetMainWindow(automation),
                TimeSpan.FromSeconds(30)).Result;

            Assert.NotNull(window);
            Assert.Equal("POINT", window!.Title);
            var navigation = Retry.WhileNull(
                () => window.FindFirstDescendant(condition => condition.ByAutomationId("MainNavigation")),
                TimeSpan.FromSeconds(15)).Result;
            Assert.NotNull(navigation);
            Assert.True(navigation!.IsOffscreen == false, "La navigazione principale non è visibile.");
            var startWorkflow = Retry.WhileNull(
                () => navigation.FindFirstDescendant(condition => condition.ByAutomationId("StartWorkflowButton")),
                TimeSpan.FromSeconds(15)).Result;
            Assert.NotNull(startWorkflow);
            Assert.False(startWorkflow!.IsOffscreen, "Il flusso automatico deve essere visibile all'avvio.");
            var openPowerShell = Retry.WhileNull(
                () => navigation.FindFirstDescendant(condition => condition.ByName("Apri PowerShell")),
                TimeSpan.FromSeconds(15)).Result;
            Assert.NotNull(openPowerShell);
            Assert.False(openPowerShell!.IsOffscreen, "La console PowerShell deve essere accessibile all'avvio.");
            using var client = new HttpClient();
            using var response = await client.GetAsync("http://127.0.0.1:8765/health");
            Assert.Equal(HttpStatusCode.OK, response.StatusCode);

            var mode = navigation.FindFirstDescendant(condition => condition.ByAutomationId("WorkflowPowerShellModeBox"));
            Assert.NotNull(mode);
            mode!.AsComboBox().Select("Verifica 3D Slicer");
            var localRun = navigation.FindFirstDescendant(condition => condition.ByAutomationId("RunPowerShellOnlyButton"));
            Assert.NotNull(localRun);
            localRun!.Patterns.Invoke.Pattern.Invoke();
            var finished = Retry.WhileNull(() =>
            {
                var status = navigation.FindFirstDescendant(condition => condition.ByAutomationId("WorkflowPowerShellStatus"));
                return status?.Name.Contains("codice di uscita 0", StringComparison.Ordinal) == true ? status : null;
            }, TimeSpan.FromSeconds(25)).Result;
            Assert.NotNull(finished);
        }
        finally
        {
            application.Close();
        }
    }
}

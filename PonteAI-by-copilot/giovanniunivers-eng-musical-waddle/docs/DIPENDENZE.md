# Registro dipendenze

Feed NuGet configurato: `https://api.nuget.org/v3/index.json`. Le versioni dirette sono fissate in `Directory.Packages.props`; `global.json` fissa lo SDK 10.0.404. I dieci `packages.lock.json` sono da conservare nei commit. `tools\Build.ps1` usa `--locked-mode` quando i lockfile sono presenti.

| Pacchetto | Versione | Progetto | Provenienza e motivazione |
|---|---:|---|---|
| WPF-UI | 4.3.0 | App | NuGet, controlli Fluent WPF; selezionato per .NET 10 Windows. |
| CommunityToolkit.Mvvm | 8.4.0 | App | NuGet, infrastruttura MVVM per view model WPF. |
| Microsoft.Data.Sqlite | 10.0.15 | Core | NuGet, persistenza locale del registro; allineato al runtime .NET 10. |
| Microsoft.Playwright | 1.65.1 | Browser | NuGet, collegamento CDP e automazione delle schede Chromium. |
| ModelContextProtocol | 2.4.0 | MCP | NuGet, API del protocollo MCP C#. |
| ModelContextProtocol.AspNetCore | 2.4.0 | MCP | NuGet, trasporto HTTP MCP con ASP.NET Core su loopback. |
| Microsoft.Copilot.SDK | 2.0.1 | Agents | NuGet, SDK ufficiale Microsoft per il Copilot CLI; il collegamento effettivo dei client usa lo snippet MCP. |
| Microsoft.NET.Test.Sdk | 17.14.1 | Test, UiTests | NuGet, test runner .NET. |
| xunit | 2.9.3 | Test, UiTests | NuGet, test unitari e smoke test. |
| xunit.runner.visualstudio | 3.1.5 | Test, UiTests | NuGet, adapter xUnit per `dotnet test`. |
| FlaUI.Core | 5.0.0 | UiTests | NuGet, automazione UIA per smoke test WPF; solo test. |
| FlaUI.UIA3 | 5.0.0 | UiTests | NuGet, provider UI Automation 3; solo test. |

Le dipendenze transitive non sono ricostruite a mano: la fonte autorevole è `packages.lock.json` di ciascun progetto. Restore e build della soluzione sono stati verificati con SDK locale 10.0.404; anche i test automatici e lo smoke test dell'avvio WPF/server sono stati eseguiti.

Il progetto UiTests ora referenzia direttamente l'app WPF per collaudare la finestra con provider locali simulati; il suo lockfile comprende pertanto anche le dipendenze transitive già usate dall'app. Non sono stati aggiunti pacchetti diretti.

La CLI di progetto e il suo host di prova riusano i progetti esistenti senza nuovi pacchetti diretti; i rispettivi lockfile registrano le dipendenze risolte.

Lo SDK locale viene scaricato come archivio ufficiale Microsoft in `.tools\dotnet` e verificato con SHA-512 letto dai metadati della release. Non viene installato globalmente. Nessuna dipendenza opzionale di server MCP di terze parti viene installata o avviata automaticamente.

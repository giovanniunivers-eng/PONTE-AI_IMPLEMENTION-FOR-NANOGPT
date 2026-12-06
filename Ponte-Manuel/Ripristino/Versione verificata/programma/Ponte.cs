using System;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Collections.Generic;
using System.Runtime.InteropServices;

class Ponte {
    [DllImport("kernel32.dll")]
    static extern uint GetConsoleProcessList([Out] uint[] processList, uint count);
    // Quote according to the Windows argv rules, including trailing backslashes.
    static string Arg(string value) {
        var s = new StringBuilder("\"");
        int slashes = 0;
        foreach (char c in value) {
            if (c == '\\') { slashes++; continue; }
            s.Append('\\', c == '"' ? slashes * 2 + 1 : slashes);
            s.Append(c); slashes = 0;
        }
        return s.Append('\\', slashes * 2).Append('"').ToString();
    }
    static int Main(string[] args) {
        string button = Path.GetFileNameWithoutExtension(System.Reflection.Assembly.GetEntryAssembly().Location);
        bool interactive = args.Length == 0 && button != "Avvia il ponte" && !Console.IsInputRedirected
                           && GetConsoleProcessList(new uint[2], 2) == 1;
        try {
            string root = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments),
                                       @"Interpreter-Tools\PontePersonale");
            string ps = Path.Combine(Environment.SystemDirectory, @"WindowsPowerShell\v1.0\powershell.exe");
            var desktop = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory), "Ponte Manuel");
            var script = Path.Combine(root, "Ponte.ps1");
            bool bootstrap = button == "Avvia il ponte" && (args.Length == 0 || args[0] == "avvia" || args[0] == "accesso") &&
                (!File.Exists(script) || !File.Exists(Path.Combine(root,"Motore.ps1")) || !File.Exists(Path.Combine(root,"runtime.py")));
            if (bootstrap || button == "Ripristina la versione verificata" || button == "Ripara il ponte" ||
                (button == "Avvia il ponte" && args.Length == 1 && (args[0] == "ripristina" || args[0] == "ripara"))) {
                bool repair = bootstrap || button == "Ripara il ponte" || (args.Length == 1 && args[0] == "ripara");
                script = Path.Combine(desktop, @"Ripristino\Ripristina.ps1");
                args = repair ? new string[] {"-Ripara"} : new string[0];
            } else if (button != "Avvia il ponte") {
                bool found = false;
                foreach (string row in File.ReadAllLines(Path.Combine(root, "Azioni.tsv"))) {
                    string[] fields = row.Split('|');
                    if (fields.Length == 2 && Path.GetFileName(fields[0]) == button) {
                        args = fields[1].Split(' '); found = true; break;
                    }
                }
                if (!found) throw new InvalidOperationException("Comando sconosciuto.");
            }
            var parts = new List<string> { "-NoLogo", "-NoProfile", "-ExecutionPolicy", "RemoteSigned", "-File", Arg(script) };
            foreach(string arg in args) parts.Add(Arg(arg));
            var p = Process.Start(new ProcessStartInfo(ps, string.Join(" ", parts.ToArray())) { UseShellExecute = false });
            p.WaitForExit(); return p.ExitCode;
        } catch(Exception ex) { Console.Error.WriteLine(ex.Message); return 1; }
        finally { if (interactive) { Console.WriteLine("Premi Invio per chiudere."); Console.ReadLine(); } }
    }
}

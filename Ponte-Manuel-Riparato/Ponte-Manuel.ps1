#requires -Version 5.1
param(
    [string]$RestoreDraftPath,
    [string]$RestoreResultPath,
    [switch]$ReadGeminiOnStartup
)

$ErrorActionPreference = 'Stop'
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = [Security.Principal.WindowsPrincipal]::new($identity)
$script:manuelIsAdmin = $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()

$backend = Join-Path $PSScriptRoot 'ciclo.py'
$utf8 = [System.Text.UTF8Encoding]::new($false)
$script:manuelJob = $null
$script:manuelClosing = $false
$script:manuelRecoverOnStartup = [bool]$ReadGeminiOnStartup
$script:manuelReferenceDocument = $null
$script:manuelReferenceImage = $null
$script:manuelStatusLines = [System.Collections.Generic.Queue[string]]::new()
$script:manuelPreferenceLoadError = $null

function Find-ManuelPython {
    foreach ($candidate in @(
        (Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'),
        (Join-Path $PSScriptRoot 'python\python.exe'),
        (Join-Path $PSScriptRoot '.venv\Scripts\python.exe')
    )) {
        if (Test-Path -LiteralPath $candidate -PathType Leaf) {
            return @{ File = $candidate; Prefix = '' }
        }
    }

    $python = Get-Command python.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($python -and $python.Source -notmatch '\\WindowsApps\\') {
        return @{ File = $python.Source; Prefix = '' }
    }
    $launcher = Get-Command py.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($launcher) {
        return @{ File = $launcher.Source; Prefix = '-3 ' }
    }
    throw 'Python non trovato. Installa Python 3 oppure ripristina il runtime locale di Codex.'
}

function New-ManuelButton($Caption) {
    $control = [System.Windows.Forms.Button]::new()
    $control.Text = $Caption
    $control.AutoSize = $true
    $control.Padding = [System.Windows.Forms.Padding]::new(5, 1, 5, 1)
    $control
}

function New-ManuelTextArea($Title, $ReadOnly) {
    $group = [System.Windows.Forms.GroupBox]::new()
    $group.Text = $Title
    $group.Dock = 'Fill'
    $group.Padding = [System.Windows.Forms.Padding]::new(8)
    $box = [System.Windows.Forms.TextBox]::new()
    $box.Dock = 'Fill'
    $box.Multiline = $true
    $box.ReadOnly = $ReadOnly
    $box.ScrollBars = 'Vertical'
    $group.Controls.Add($box)
    @{ Group = $group; Box = $box }
}

$form = [System.Windows.Forms.Form]::new()
$form.Text = if ($script:manuelIsAdmin) { 'Ponte Manuel (Amministratore)' } else { 'Ponte Manuel' }
$form.StartPosition = 'CenterScreen'
$form.Size = [System.Drawing.Size]::new(920, 740)
$form.MinimumSize = [System.Drawing.Size]::new(740, 620)
$form.Font = [System.Drawing.Font]::new('Segoe UI', 10)

$layout = [System.Windows.Forms.TableLayoutPanel]::new()
$layout.ColumnCount = 1
$layout.RowCount = 8
$layout.Dock = 'Fill'
$layout.Padding = [System.Windows.Forms.Padding]::new(14)
[void]$layout.RowStyles.Add([System.Windows.Forms.RowStyle]::new('AutoSize'))
[void]$layout.RowStyles.Add([System.Windows.Forms.RowStyle]::new('AutoSize'))
[void]$layout.RowStyles.Add([System.Windows.Forms.RowStyle]::new('AutoSize'))
[void]$layout.RowStyles.Add([System.Windows.Forms.RowStyle]::new('AutoSize'))
[void]$layout.RowStyles.Add([System.Windows.Forms.RowStyle]::new('Percent', 36))
[void]$layout.RowStyles.Add([System.Windows.Forms.RowStyle]::new('AutoSize'))
[void]$layout.RowStyles.Add([System.Windows.Forms.RowStyle]::new('Absolute', 113))
[void]$layout.RowStyles.Add([System.Windows.Forms.RowStyle]::new('Percent', 64))
$form.Controls.Add($layout)

$title = [System.Windows.Forms.Label]::new()
$title.Text = 'Ponte Manuel'
$title.Font = [System.Drawing.Font]::new('Segoe UI', 17, [System.Drawing.FontStyle]::Bold)
$title.AutoSize = $true
$layout.Controls.Add($title, 0, 0)

$sites = [System.Windows.Forms.TableLayoutPanel]::new()
$sites.AutoSize = $true
$sites.Dock = 'Fill'
$sites.ColumnCount = 2
$sites.RowCount = 3
[void]$sites.ColumnStyles.Add([System.Windows.Forms.ColumnStyle]::new('Absolute', 135))
[void]$sites.ColumnStyles.Add([System.Windows.Forms.ColumnStyle]::new('Percent', 100))
$layout.Controls.Add($sites, 0, 1)

$siteBoxes = @{}
$participantBoxes = @{}
$siteNames = [ordered]@{ gemini = 'Gemini'; chatgpt = 'ChatGPT'; venice = 'Venice' }
$siteRow = 0
foreach ($site in $siteNames.Keys) {
    if ($site -eq 'gemini') {
        $label = [System.Windows.Forms.Label]::new()
        $label.Text = $siteNames[$site]
    } else {
        $label = [System.Windows.Forms.CheckBox]::new()
        $label.Text = $siteNames[$site]
        $participantBoxes[$site] = $label
    }
    $label.AutoSize = $true
    $label.Anchor = 'Left'
    $box = [System.Windows.Forms.TextBox]::new()
    $box.Dock = 'Fill'
    $box.AccessibleName = ('Indirizzo ' + $siteNames[$site])
    $siteBoxes[$site] = $box
    $sites.Controls.Add($label, 0, $siteRow)
    $sites.Controls.Add($box, 1, $siteRow)
    $siteRow++
}

$references = [System.Windows.Forms.FlowLayoutPanel]::new()
$references.AutoSize = $true
$references.Dock = 'Fill'
$layout.Controls.Add($references, 0, 2)
$referenceTitle = [System.Windows.Forms.Label]::new()
$referenceTitle.Text = 'Riferimenti Hugging Face (facoltativi)'
$referenceTitle.AutoSize = $true
$referenceTitle.Font = [System.Drawing.Font]::new('Segoe UI', 10, [System.Drawing.FontStyle]::Bold)
$referenceText = New-ManuelButton 'Scegli testo o Markdown'
$referencePng = New-ManuelButton 'Aggiungi PNG di confronto'
$clearReferences = New-ManuelButton 'Rimuovi riferimenti'
$referenceSelection = [System.Windows.Forms.Label]::new()
$referenceSelection.AutoSize = $true
$referenceHint = [System.Windows.Forms.Label]::new()
$referenceHint.AutoSize = $true
$referenceHint.Text = 'I file vanno a Hugging Face. Dei riferimenti, le chat ricevono solo i passaggi pertinenti.'
$references.Controls.AddRange(@($referenceTitle, $referenceText, $referencePng, $clearReferences, $referenceSelection, $referenceHint))
$references.SetFlowBreak($referenceTitle, $true)
$references.SetFlowBreak($clearReferences, $true)
$references.SetFlowBreak($referenceSelection, $true)

$script:manuelPreferencesPath = Join-Path $env:LOCALAPPDATA 'PonteManuelRiparato\ui-preferences.json'
function Save-ManuelPreferences {
    $directory = Split-Path -Parent $script:manuelPreferencesPath
    [void][System.IO.Directory]::CreateDirectory($directory)
    $temporary = $script:manuelPreferencesPath + '.' + [guid]::NewGuid().ToString('N') + '.tmp'
    $preferences = [ordered]@{
        reminders_enabled = [bool]$reminderCheckBox.Checked
        reminder_interval_seconds = [int]$reminderInterval.Value
    }
    try {
        [System.IO.File]::WriteAllText($temporary, ($preferences | ConvertTo-Json -Compress), $utf8)
        if ([System.IO.File]::Exists($script:manuelPreferencesPath)) {
            [System.IO.File]::Replace($temporary, $script:manuelPreferencesPath, $null)
        } else {
            [System.IO.File]::Move($temporary, $script:manuelPreferencesPath)
        }
    } finally {
        if ([System.IO.File]::Exists($temporary)) { [System.IO.File]::Delete($temporary) }
    }
}

$preferences = [System.Windows.Forms.FlowLayoutPanel]::new()
$preferences.AutoSize = $true
$preferences.Dock = 'Fill'
$layout.Controls.Add($preferences, 0, 3)
$reminderCheckBox = [System.Windows.Forms.CheckBox]::new()
$reminderCheckBox.Text = 'Richiami automatici Gemini'
$reminderCheckBox.AutoSize = $true
$reminderIntervalLabel = [System.Windows.Forms.Label]::new()
$reminderIntervalLabel.Text = 'Intervallo (secondi)'
$reminderIntervalLabel.AutoSize = $true
$reminderIntervalLabel.Padding = [System.Windows.Forms.Padding]::new(12, 4, 0, 0)
$reminderInterval = [System.Windows.Forms.NumericUpDown]::new()
$reminderInterval.Minimum = 60
$reminderInterval.Maximum = 3600
$reminderInterval.Increment = 60
$reminderInterval.Value = 300
$reminderInterval.Width = 90
$preferences.Controls.AddRange(@($reminderCheckBox, $reminderIntervalLabel, $reminderInterval))
try {
    if (Test-Path -LiteralPath $script:manuelPreferencesPath -PathType Leaf) {
        $savedPreferences = [System.IO.File]::ReadAllText($script:manuelPreferencesPath, $utf8) | ConvertFrom-Json -ErrorAction Stop
        if ($savedPreferences.reminders_enabled -is [bool]) { $reminderCheckBox.Checked = $savedPreferences.reminders_enabled }
        $savedInterval = [int]$savedPreferences.reminder_interval_seconds
        if ($savedInterval -ge 60 -and $savedInterval -le 3600) { $reminderInterval.Value = $savedInterval }
    }
} catch { $script:manuelPreferenceLoadError = $_.Exception.Message }
$reminderCheckBox.Add_CheckedChanged({ try { Save-ManuelPreferences } catch { Write-ManuelStatus ('Preferenze richiami non salvate: ' + $_.Exception.Message) } })
$reminderInterval.Add_ValueChanged({ try { Save-ManuelPreferences } catch { Write-ManuelStatus ('Preferenze richiami non salvate: ' + $_.Exception.Message) } })

$taskArea = New-ManuelTextArea 'Incarico per Gemini e i partecipanti selezionati' $false
$taskArea.Box.MaxLength = 4000
$layout.Controls.Add($taskArea.Group, 0, 4)

$actions = [System.Windows.Forms.FlowLayoutPanel]::new()
$actions.Dock = 'Fill'
$actions.AutoSize = $true
$layout.Controls.Add($actions, 0, 5)
$start = New-ManuelButton 'Avvia'
$sendGemini = New-ManuelButton 'Invia a Gemini'
$connectGemini = New-ManuelButton 'Collega assistenti'
$recoverGemini = New-ManuelButton 'Leggi ultima risposta'
$pause = New-ManuelButton 'Pausa'
$resume = New-ManuelButton 'Riprendi'
$stop = New-ManuelButton 'Arresta'
$diagnostics = New-ManuelButton 'Diagnostica'
$openBrowser = New-ManuelButton 'Apri Chrome del ponte'
$openShell = New-ManuelButton 'Apri PowerShell'
$actions.Controls.AddRange(@($connectGemini, $sendGemini, $recoverGemini, $start, $pause, $resume, $stop, $diagnostics, $openBrowser, $openShell))

$statusArea = New-ManuelTextArea 'Stato e diagnostica' $true
$resultArea = New-ManuelTextArea 'Risultato finale' $true
$layout.Controls.Add($statusArea.Group, 0, 6)
$layout.Controls.Add($resultArea.Group, 0, 7)

function Write-ManuelStatus([string]$Message) {
    if ([string]::IsNullOrWhiteSpace($Message)) { return }
    if ($Message.Length -gt 1500) { $Message = $Message.Substring(0, 1500) + '...' }
    $script:manuelStatusLines.Enqueue($Message)
    while ($script:manuelStatusLines.Count -gt 45) { [void]$script:manuelStatusLines.Dequeue() }
    $statusArea.Box.Lines = $script:manuelStatusLines.ToArray()
    $statusArea.Box.SelectionStart = $statusArea.Box.TextLength
    $statusArea.Box.ScrollToCaret()
}

function Update-ManuelButtons {
    $busy = $null -ne $script:manuelJob
    $running = $busy -and $script:manuelJob.Mode -in @('run', 'gemini')
    $reading = $busy -and $script:manuelJob.Mode -eq 'recover'
    $stopping = $busy -and $script:manuelJob.Stopping
    $paused = $busy -and $script:manuelJob.Paused
    $start.Enabled = -not $busy
    $sendGemini.Enabled = -not $busy
    $connectGemini.Enabled = -not $busy
    $recoverGemini.Enabled = -not $busy
    $diagnostics.Enabled = -not $busy
    $openBrowser.Enabled = -not $busy
    $pause.Enabled = $running -and -not $paused -and -not $stopping
    $resume.Enabled = $running -and $paused -and -not $stopping
    $stop.Enabled = ($running -or $reading) -and -not $stopping
    $taskArea.Box.ReadOnly = $busy
    $sites.Enabled = -not $busy
    $references.Enabled = -not $busy
    $referencePng.Enabled = [bool]$script:manuelReferenceDocument
    $clearReferences.Enabled = [bool]$script:manuelReferenceDocument
    $referenceSelection.Visible = [bool]$script:manuelReferenceDocument
    if ($script:manuelReferenceDocument) {
        $referenceSelection.Text = 'Testo: ' + [System.IO.Path]::GetFileName($script:manuelReferenceDocument)
        if ($script:manuelReferenceImage) {
            $referenceSelection.Text += ' | PNG: ' + [System.IO.Path]::GetFileName($script:manuelReferenceImage)
        }
    }
}

function Select-ManuelReference([string]$Title, [string]$Filter) {
    $dialog = [System.Windows.Forms.OpenFileDialog]::new()
    try {
        $dialog.Title = $Title
        $dialog.Filter = $Filter
        $dialog.CheckFileExists = $true
        if ($dialog.ShowDialog($form) -eq [System.Windows.Forms.DialogResult]::OK) { $dialog.FileName }
    } finally {
        $dialog.Dispose()
    }
}

function New-ManuelPayload([string]$ControlDir) {
    $urls = @{}
    foreach ($site in $siteNames.Keys) { $urls[$site] = $siteBoxes[$site].Text.Trim() }
    $participants = @()
    foreach ($site in @('chatgpt', 'venice')) {
        if ($participantBoxes[$site].Checked) { $participants += $site }
    }
    $reminderSeconds = if ($reminderCheckBox.Checked) { [int]$reminderInterval.Value } else { 0 }
    @{ urls = $urls; participants = $participants; control_dir = $ControlDir; reminder_interval_seconds = $reminderSeconds }
}

function Remove-ManuelControls([string]$ControlDir) {
    try {
        foreach ($marker in @('pause', 'stop')) {
            [System.IO.File]::Delete((Join-Path $ControlDir $marker))
        }
        [System.IO.Directory]::Delete($ControlDir, $false)
    } catch {
        # A backend diagnostic file can remain in this per-run temporary folder.
    }
}

function Start-ManuelJob([ValidateSet('settings', 'run', 'gemini', 'recover', 'connect', 'diagnostics', 'browser')][string]$Mode) {
    if ($script:manuelJob) { return }
    $controlDir = Join-Path ([System.IO.Path]::GetTempPath()) ('PonteManuel-' + [guid]::NewGuid().ToString('N'))
    $process = [System.Diagnostics.Process]::new()
    $launched = $false
    try {
        if (-not (Test-Path -LiteralPath $backend -PathType Leaf)) { throw 'Manca ciclo.py nella cartella del ponte.' }
        $runtime = Find-ManuelPython
        $config = New-ManuelPayload $controlDir
        if ($Mode -eq 'recover') {
            $config.urls = @{ gemini = $config.urls.gemini }
            $config.participants = @()
        }
        if ($Mode -in @('run', 'gemini')) {
            $config.task = $taskArea.Box.Text.Trim()
            if (-not $config.task) { throw 'Scrivi un incarico prima di avviare.' }
            if ($Mode -eq 'gemini') { $config.participants = @() }
            if ($script:manuelReferenceDocument) {
                if (-not (Test-Path -LiteralPath $script:manuelReferenceDocument -PathType Leaf)) { throw 'Il documento di riferimento non esiste piu.' }
                $config.reference_document = $script:manuelReferenceDocument
                if ($script:manuelReferenceImage) {
                    if (-not (Test-Path -LiteralPath $script:manuelReferenceImage -PathType Leaf)) { throw 'Il PNG di confronto non esiste piu.' }
                    $config.reference_image = $script:manuelReferenceImage
                }
            }
        }

        [void][System.IO.Directory]::CreateDirectory($controlDir)
        $info = $process.StartInfo
        $info.FileName = $runtime.File
        $info.Arguments = ('{0}-u "{1}" {2}' -f $runtime.Prefix, $backend, $Mode)
        $info.WorkingDirectory = $PSScriptRoot
        $info.UseShellExecute = $false
        $info.CreateNoWindow = $true
        $info.RedirectStandardInput = $true
        $info.RedirectStandardOutput = $true
        $info.RedirectStandardError = $true
        $info.StandardOutputEncoding = $utf8
        $info.StandardErrorEncoding = $utf8
        $info.EnvironmentVariables['PYTHONIOENCODING'] = 'utf-8'
        $launched = $process.Start()
        if (-not $launched) { throw 'Avvio del processo del ponte non riuscito.' }

        $inputStream = $process.StandardInput.BaseStream
        $sendTask = $null
        if ($Mode -eq 'settings') {
            $inputStream.Close()
        } else {
            $encoded = $utf8.GetBytes(($config | ConvertTo-Json -Depth 5 -Compress) + "`n")
            $sendTask = $inputStream.WriteAsync($encoded, 0, $encoded.Length)
        }

        $script:manuelJob = [pscustomobject]@{
            Process = $process; Mode = $Mode; ControlDir = $controlDir
            OutTask = $process.StandardOutput.ReadLineAsync(); ErrorTask = $process.StandardError.ReadLineAsync()
            SendTask = $sendTask; InputStream = $inputStream
            Paused = $false; Stopping = $false; HasError = $false; HasResult = $false; PartialResult = $false; StableResult = $false
        }
        $script:manuelStatusLines.Clear()
        if ($Mode -in @('run', 'gemini')) { $resultArea.Box.Clear() }
        $activity = @{
            settings = 'Caricamento degli indirizzi...'; run = 'Ciclo avviato...'
            gemini = 'Invio a Gemini...'; connect = 'Ricerca delle conversazioni degli assistenti...'
            recover = 'Lettura dell''ultima risposta di Gemini...'
            diagnostics = 'Verifica locale di sola lettura...'; browser = 'Apertura del profilo Chrome del ponte...'
        }
        Write-ManuelStatus $activity[$Mode]
        Update-ManuelButtons
    } catch {
        if ($launched -and -not $process.HasExited) { $process.Kill() }
        $process.Dispose()
        if ([System.IO.Directory]::Exists($controlDir)) { Remove-ManuelControls $controlDir }
        Write-ManuelStatus $_.Exception.Message
    }
}

function Read-ManuelMessage($Job, [string]$Line) {
    if ([string]::IsNullOrWhiteSpace($Line)) { return }
    try { $message = $Line | ConvertFrom-Json -ErrorAction Stop }
    catch { $Job.HasError = $true; Write-ManuelStatus 'Risposta del processo in formato non leggibile.'; return }

    if ($Job.Mode -eq 'settings') {
        foreach ($site in $siteNames.Keys) {
            $siteBoxes[$site].Text = [string]$message.urls.$site
        }
        $Job.HasResult = $true
        return
    }
    switch ($message.type) {
        'status' { Write-ManuelStatus ([string]$message.message) }
        'connections' {
            if ($Job.Mode -in @('connect', 'run', 'gemini')) {
                $connectedCount = 0
                foreach ($site in $siteNames.Keys) {
                    $property = $message.urls.PSObject.Properties[$site]
                    if ($property -and $property.Value) {
                        $siteBoxes[$site].Text = [string]$property.Value
                        $connectedCount++
                    }
                }
                Write-ManuelStatus ([string]$message.message)
                if ($Job.Mode -eq 'connect' -and $connectedCount -gt 0) { $Job.HasResult = $true }
            }
        }
        'result' {
            if ($Job.Mode -in @('run', 'gemini', 'recover')) { $resultArea.Box.Text = [string]$message.text }
            else { Write-ManuelStatus ([string]$message.text) }
            $Job.HasResult = $true
            $Job.PartialResult = $message.partial -eq $true
            $Job.StableResult = $message.stable -eq $true
        }
        'error' {
            $Job.HasError = $true
            Write-ManuelStatus ([string]$message.message)
        }
    }
}

function Restore-ManuelDraft {
    if ($RestoreDraftPath) {
        try {
            $taskArea.Box.Text = [System.IO.File]::ReadAllText($RestoreDraftPath, $utf8)
            Write-ManuelStatus 'Incarico ripristinato.'
        } catch {
            Write-ManuelStatus ('Impossibile ripristinare l''incarico. ' + $_.Exception.Message)
        }
    }
    if ($RestoreResultPath) {
        try {
            $resultArea.Box.Text = [System.IO.File]::ReadAllText($RestoreResultPath, $utf8)
            Write-ManuelStatus 'Risultato precedente ripristinato.'
        } catch {
            Write-ManuelStatus ('Impossibile ripristinare il risultato. ' + $_.Exception.Message)
        }
    }
}

function Complete-ManuelStartup {
    if ($script:manuelPreferenceLoadError) {
        Write-ManuelStatus ('Preferenze richiami non caricate: ' + $script:manuelPreferenceLoadError)
        $script:manuelPreferenceLoadError = $null
    }
    Restore-ManuelDraft
    if ($script:manuelRecoverOnStartup -and -not $script:manuelClosing) {
        $script:manuelRecoverOnStartup = $false
        Start-ManuelJob recover
    }
}

function Complete-ManuelJob($Job) {
    $exitCode = $Job.Process.ExitCode
    if ($Job.Stopping) { Write-ManuelStatus 'Arrestato.' }
    elseif ($exitCode -ne 0) { Write-ManuelStatus "Processo terminato con codice $exitCode." }
    elseif ($Job.HasError) { Write-ManuelStatus 'Interrotto. Controlla i messaggi sopra.' }
    elseif ($Job.Mode -in @('run', 'gemini', 'recover') -and -not $Job.HasResult) { Write-ManuelStatus 'Fine del processo senza un risultato.' }
    elseif ($Job.Mode -eq 'connect' -and -not $Job.HasResult) { Write-ManuelStatus 'Nessuna conversazione collegata. Controlla gli indirizzi e le schede aperte.' }
    elseif ($Job.Mode -eq 'settings' -and -not $Job.HasResult) { Write-ManuelStatus 'Indirizzi predefiniti non disponibili.' }
    elseif ($Job.Mode -eq 'settings') { Write-ManuelStatus 'Pronto. Collega gli assistenti, poi scrivi un incarico.' }
    elseif ($Job.PartialResult) { Write-ManuelStatus 'Testo visibile recuperato. Gemini segnala che la risposta è ancora in elaborazione.' }
    elseif ($Job.StableResult) { Write-ManuelStatus 'Risposta recuperata. Il testo in Gemini è stabile e il campo di scrittura è libero.' }
    else { Write-ManuelStatus 'Completato.' }

    $Job.Process.Dispose()
    Remove-ManuelControls $Job.ControlDir
    $script:manuelJob = $null
    if ($Job.Mode -eq 'settings' -and -not $script:manuelClosing) { Complete-ManuelStartup }
    Update-ManuelButtons
    if ($script:manuelClosing) { $form.Close() }
}

function Update-ManuelJob {
    $job = $script:manuelJob
    if (-not $job) { return }
    if ($job.SendTask -and $job.SendTask.IsCompleted) {
        try { [void]$job.SendTask.GetAwaiter().GetResult() }
        catch { $job.HasError = $true; Write-ManuelStatus ('Impossibile passare i dati al processo. ' + $_.Exception.Message) }
        $job.InputStream.Close()
        $job.SendTask = $null
    }

    for ($i = 0; $i -lt 25 -and $job.OutTask -and $job.OutTask.IsCompleted; $i++) {
        try {
            $line = $job.OutTask.GetAwaiter().GetResult()
            $job.OutTask = if ($null -eq $line) { $null } else { $job.Process.StandardOutput.ReadLineAsync() }
            Read-ManuelMessage $job $line
        } catch {
            $job.OutTask = $null
            $job.HasError = $true
            Write-ManuelStatus $_.Exception.Message
        }
    }
    for ($i = 0; $i -lt 20 -and $job.ErrorTask -and $job.ErrorTask.IsCompleted; $i++) {
        try {
            $line = $job.ErrorTask.GetAwaiter().GetResult()
            $job.ErrorTask = if ($null -eq $line) { $null } else { $job.Process.StandardError.ReadLineAsync() }
            if ($line) { Write-ManuelStatus $line }
        } catch {
            $job.ErrorTask = $null
            Write-ManuelStatus $_.Exception.Message
        }
    }
    if ($job.Process.HasExited -and -not $job.OutTask -and -not $job.ErrorTask) { Complete-ManuelJob $job }
}

function Set-ManuelRunControl([ValidateSet('pause', 'resume', 'stop')][string]$Action) {
    $job = $script:manuelJob
    if (-not $job -or $job.Stopping -or $job.Process.HasExited) { return }
    try {
        $pauseFile = Join-Path $job.ControlDir 'pause'
        switch ($Action) {
            'pause' {
                [System.IO.File]::WriteAllText($pauseFile, '')
                $job.Paused = $true
                Write-ManuelStatus 'Pausa richiesta. Il ciclo si ferma al prossimo controllo.'
            }
            'resume' {
                [System.IO.File]::Delete($pauseFile)
                $job.Paused = $false
                Write-ManuelStatus 'Ripresa richiesta.'
            }
            'stop' {
                [System.IO.File]::WriteAllText((Join-Path $job.ControlDir 'stop'), '')
                $job.Stopping = $true
                Write-ManuelStatus 'Arresto richiesto.'
            }
        }
        Update-ManuelButtons
    } catch { Write-ManuelStatus $_.Exception.Message }
}

$start.Add_Click({ Start-ManuelJob run })
$sendGemini.Add_Click({ Start-ManuelJob gemini })
$connectGemini.Add_Click({ Start-ManuelJob connect })
$recoverGemini.Add_Click({ Start-ManuelJob recover })
$diagnostics.Add_Click({ Start-ManuelJob diagnostics })
$openBrowser.Add_Click({ Start-ManuelJob browser })
$pause.Add_Click({ Set-ManuelRunControl pause })
$resume.Add_Click({ Set-ManuelRunControl resume })
$stop.Add_Click({ Set-ManuelRunControl stop })
$referenceText.Add_Click({
    $file = Select-ManuelReference 'Scegli un riferimento testuale' 'Testo e Markdown (*.txt;*.md)|*.txt;*.md'
    if ($file) {
        $script:manuelReferenceDocument = $file
        $script:manuelReferenceImage = $null
        Update-ManuelButtons
    }
})
$referencePng.Add_Click({
    $file = Select-ManuelReference 'Scegli il PNG da confrontare con il testo' 'Immagine PNG (*.png)|*.png'
    if ($file) {
        $script:manuelReferenceImage = $file
        Update-ManuelButtons
    }
})
$clearReferences.Add_Click({
    $script:manuelReferenceDocument = $null
    $script:manuelReferenceImage = $null
    Update-ManuelButtons
})
$openShell.Add_Click({
    try {
        $shell = Get-Command pwsh.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        $shellPath = if ($shell) { $shell.Source } else { Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe' }
        Start-Process -FilePath $shellPath -WorkingDirectory $PSScriptRoot -WindowStyle Normal
    } catch { Write-ManuelStatus $_.Exception.Message }
})
$form.Add_Shown({
    Start-ManuelJob settings
    if (-not $script:manuelJob) { Complete-ManuelStartup }
})
$form.Add_FormClosing({
    param($closingSender, $closingEvent)
    if ($script:manuelJob) {
        $closingEvent.Cancel = $true
        $script:manuelClosing = $true
        Set-ManuelRunControl stop
    }
})

$timer = [System.Windows.Forms.Timer]::new()
$timer.Interval = 100
$timer.Add_Tick({ Update-ManuelJob })
Update-ManuelButtons
$timer.Start()
try { [void]$form.ShowDialog() }
finally { $timer.Dispose(); $form.Dispose() }

# Area di prova manuale: PowerShell -> POINT -> Gemini nel Chrome dedicato -> risposta qui.
# Non esegue mai il testo ricevuto: lo mostra soltanto.
[CmdletBinding()]
param()

$root = Split-Path -Parent $PSScriptRoot
$point = Join-Path $root 'POINT.cmd'
$cli = Join-Path $root 'src\PonteAI.Cli\bin\Debug\net10.0-windows\PonteAI.Cli.dll'
$dotnet = Join-Path $root '.tools\dotnet\dotnet.exe'
$cdp = 'http://127.0.0.1:9223'
$geminiHome = 'https://gemini.google.com/app'
$homePattern = '^https://gemini\.google\.com/app/?(\?[^#]*)?$'
$chatPattern = '^https://gemini\.google\.com/app/[A-Za-z0-9_-]+/?(?:\?[^#]*)?$'
$chromeProfile = Join-Path (Join-Path $env:LOCALAPPDATA 'PonteAI') 'ChromeProfile'
$logDir = Join-Path (Join-Path $env:LOCALAPPDATA 'PonteAI') 'Prove'

[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)

function Stop-Prova([string]$message) {
    Write-Host ''
    Write-Host $message -ForegroundColor Red
    exit 1
}

function Get-Tabs {
    (Invoke-WebRequest -UseBasicParsing -Uri "$cdp/json/list" -TimeoutSec 4 -ErrorAction Stop).Content | ConvertFrom-Json
}

function Test-Cdp {
    try { $null = Get-Tabs; $true } catch { $false }
}

function Open-GeminiHome {
    $homes = @(Get-Tabs | Where-Object { $_.type -eq 'page' -and $_.url -match $homePattern })
    if ($homes.Count -gt 1) {
        throw 'Sono aperte piu pagine iniziali Gemini. Lasciarne una sola e riprovare.'
    }
    if ($homes.Count -eq 1) { return [string]$homes[0].id }

    $response = Invoke-WebRequest -UseBasicParsing -Uri "$cdp/json/new?$geminiHome" -Method Put -TimeoutSec 8 -ErrorAction Stop
    $newTab = $response.Content | ConvertFrom-Json -ErrorAction Stop
    if (-not $newTab.id) { throw 'Chrome non ha restituito la nuova scheda Gemini.' }
    return [string]$newTab.id
}

function Test-DedicatedChrome {
    $listeners = @(Get-NetTCPConnection -LocalPort 9223 -State Listen -ErrorAction SilentlyContinue)
    $owners = @($listeners | Select-Object -ExpandProperty OwningProcess -Unique)
    if ($owners.Count -ne 1) { return $false }
    if (@($listeners | Where-Object { $_.LocalAddress -notin @('127.0.0.1', '::1') }).Count -gt 0) { return $false }
    $proc = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $owners[0])
    $flag = '--user-data-dir=(?:"' + [regex]::Escape($chromeProfile) + '"|' + [regex]::Escape($chromeProfile) + ')(?=\s|"|$)'
    return ($proc.Name -ieq 'chrome.exe' -and $proc.CommandLine -match $flag)
}

Write-Host '=== POINT - area di prova Gemini ===' -ForegroundColor Cyan
Write-Host 'Scrivi una domanda: POINT la invia a Gemini nel Chrome dedicato e qui vedi la risposta.'
Write-Host 'La risposta viene solo mostrata, mai eseguita.'
Write-Host ''

if (-not (Test-Path -LiteralPath $dotnet)) { Stop-Prova 'SDK locale assente. Avvia prima Avvia-POINT.cmd.' }
if (-not (Test-Path -LiteralPath $cli)) {
    Write-Host 'Compilo la CLI di POINT...'
    & $dotnet build (Join-Path $root 'src\PonteAI.Cli\PonteAI.Cli.csproj') --nologo -v quiet | Out-Null
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $cli)) { Stop-Prova 'Compilazione non riuscita. Avvia prima Avvia-POINT.cmd.' }
}

if (-not (Test-Cdp)) {
    $chrome = $env:PONTEAI_CHROME
    if (-not $chrome) { $chrome = Join-Path $env:ProgramFiles 'Google\Chrome\Application\chrome.exe' }
    if (-not (Test-Path -LiteralPath $chrome)) { Stop-Prova "Chrome non trovato: $chrome" }
    New-Item -ItemType Directory -Force -Path $chromeProfile | Out-Null
    Write-Host 'Avvio il Chrome dedicato di POINT (profilo separato dal tuo Chrome personale)...'
    Start-Process -FilePath $chrome -ArgumentList @('--remote-debugging-port=9223', "--user-data-dir=`"$chromeProfile`"", '--no-first-run', $geminiHome) | Out-Null
    for ($i = 0; $i -lt 20 -and -not (Test-Cdp); $i++) { Start-Sleep -Milliseconds 500 }
    if (-not (Test-Cdp)) { Stop-Prova 'Il Chrome dedicato non risponde sulla porta 9223.' }
}
if (-not (Test-DedicatedChrome)) { Stop-Prova 'La porta 9223 non appartiene al Chrome dedicato di POINT. Prova interrotta.' }

try { $tabId = Open-GeminiHome } catch { Stop-Prova $_.Exception.Message }

Write-Host ''
Write-Host 'Nella finestra Chrome di POINT deve esserci Gemini con il tuo accesso fatto.' -ForegroundColor Yellow
Write-Host 'Se serve, accedi ora con il tuo account. Lascia aperta UNA sola pagina iniziale di Gemini.' -ForegroundColor Yellow
Read-Host 'Quando sei pronto premi Invio' | Out-Null

New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$log = Join-Path $logDir ('gemini-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff') + '.txt')
$conversation = $null

Write-Host ''
Write-Host 'Comandi: scrivi la domanda e premi Invio. "nuova" = nuova chat, "esci" o riga vuota = fine.' -ForegroundColor Cyan
while ($true) {
    Write-Host ''
    $question = Read-Host 'Tu'
    if ([string]::IsNullOrWhiteSpace($question) -or $question.Trim() -ieq 'esci') { break }
    try {
        if ($question.Trim() -ieq 'nuova') {
            $tabId = Open-GeminiHome
            $conversation = $null
            Write-Host 'Pagina iniziale Gemini selezionata. Aspetta il caricamento e scrivi la domanda.'
            continue
        }

        $tabs = @(Get-Tabs | Where-Object { $_.type -eq 'page' })
        $tab = $tabs | Where-Object { $_.id -ceq $tabId } | Select-Object -First 1
        if ($conversation) {
            if ($tab.url -cne $conversation) {
                throw 'La conversazione Gemini e cambiata. Ripristinala o usa "nuova".'
            }
            $arguments = @('chat', '--provider', 'gemini', '--conversazione', $conversation, '--incarico-stdin')
        } elseif ($tab.url -match $homePattern) {
            if (@($tabs | Where-Object { $_.url -match $homePattern }).Count -ne 1) {
                throw 'Lascia aperta una sola pagina iniziale di Gemini e riprova.'
            }
            $arguments = @('chat', '--provider', 'gemini', '--nuova', '--incarico-stdin')
        } else {
            throw 'La scheda Gemini selezionata non e pronta. Controlla Chrome o usa "nuova" per sceglierne una nuova.'
        }
    } catch {
        Write-Host $_.Exception.Message -ForegroundColor Red
        continue
    }

    Write-Host 'Invio a Gemini e attendo la risposta (fino a un minuto dopo il caricamento)...' -ForegroundColor DarkGray
    $watch = [Diagnostics.Stopwatch]::StartNew()
    $result = @($question | & $point @arguments 2>&1)
    $exit = $LASTEXITCODE
    $watch.Stop()
    $text = ($result | ForEach-Object { [string]$_ }) -join [Environment]::NewLine
    $seconds = [math]::Round($watch.Elapsed.TotalSeconds, 1)

    if ($exit -eq 0) {
        Write-Host "Gemini ($seconds s):" -ForegroundColor Green
        Write-Host $text
        if (-not $conversation) {
            try {
                $tab = Get-Tabs | Where-Object { $_.id -ceq $tabId } | Select-Object -First 1
                if ($tab.url -notmatch $chatPattern) { throw 'URL assente o cambiato.' }
                $conversation = $tab.url
            } catch {
                Write-Host 'Conversazione non confermata. Usa "nuova" prima di inviare un altro messaggio.' -ForegroundColor Yellow
            }
        }
    } else {
        Write-Host "Non riuscito (codice $exit, $seconds s):" -ForegroundColor Red
        Write-Host $text
        Write-Host 'POINT non ritenta da solo. Controlla la finestra di Gemini prima di riprovare.' -ForegroundColor DarkGray
    }

    Add-Content -LiteralPath $log -Encoding UTF8 -Value @(
        "[$(Get-Date -Format 'HH:mm:ss')] Tu: $question",
        "Esito: codice $exit, $seconds s",
        $text,
        '')
}

Write-Host ''
if (Test-Path -LiteralPath $log) { Write-Host "Trascrizione salvata in: $log" }
Write-Host 'Fine della prova.'

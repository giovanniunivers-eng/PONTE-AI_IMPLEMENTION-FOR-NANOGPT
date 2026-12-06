param([Parameter(Mandatory)][ValidateSet('diagnostica','assistente','app-on','app-off','app-apri','app-stato')][string]$Azione,[string]$Nome)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'Motore.ps1')
$desktop = [Environment]::GetFolderPath('DesktopDirectory')
$dir = Join-Path $PSScriptRoot 'stato-locale'
[void][IO.Directory]::CreateDirectory($dir)
$apps = [ordered]@{'github'='GitHub';'github-copilot'='GitHub Copilot';'abacus'='AbacusAI Bot';'aiwith'='aiwithnorestrictions.com'}
if ($Azione -eq 'app-stato') {
    foreach ($id in $apps.Keys) { Write-Output ($apps[$id]+' = '+(Test-Path -LiteralPath (Join-Path $dir ("app-"+$id+".on")))) }
    return
}
if ($Azione -in 'app-on','app-off','app-apri') {
    if (!$apps.Contains($Nome)) { throw 'Applicazione sconosciuta.' }
    $flag = Join-Path $dir ("app-"+$Nome+".on")
    if ($Azione -eq 'app-off') {
        if (Test-Path -LiteralPath $flag) { Remove-Item -LiteralPath $flag }
        Write-Output ($apps[$Nome]+' scollegata dal ponte.'); return
    }
    if ($Azione -eq 'app-apri' -and !(Test-Path -LiteralPath $flag)) { throw 'Applicazione scollegata. Usa prima il suo pulsante Attiva.' }
    $link = Join-Path $desktop ($apps[$Nome]+'.lnk')
    if (!(Test-Path -LiteralPath $link -PathType Leaf)) { throw "Collegamento mancante. $link" }
    $target = (New-Object -ComObject WScript.Shell).CreateShortcut($link).TargetPath
    if (!(Test-Path -LiteralPath $target -PathType Leaf)) { throw 'Il programma indicato dal collegamento manca.' }
    Start-Process -FilePath $link
    if ($Azione -eq 'app-on') {
        [IO.File]::WriteAllText($flag, [DateTime]::UtcNow.ToString('o'))
    }
    Write-Output ($apps[$Nome]+' collegata al ponte.'); return
}
$state = Get-PonteState
$health = @('Ponte Manuel - rapporto locale', (Get-Date -Format s))
try { $p = Get-PontePython; $health += ('Python disponibile. '+[IO.Path]::GetFileName((Split-Path $p -Parent))) } catch { $health += 'Python da ripristinare.' }
try {
    $null = Invoke-RestMethod 'http://127.0.0.1:9222/json/version' -TimeoutSec 3
    $health += 'Chrome risponde sulla porta locale 9222.'
} catch { $health += 'Chrome non risponde sulla porta locale 9222.' }
if ($state) {
    $age = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds() - $state.controllo
    $health += "Ultimo controllo del runtime risale a $age secondi fa."
    foreach ($name in 'gemini','venice','chatgpt','huggingface') {
        $value = $state.canali.$name
        if ($value -notin 'chat letta','in risposta','aperta','apertura richiesta','scheda duplicata','pannello chiuso') { $value='da verificare nel pannello locale' }
        $health += ($name+' = '+$value)
    }
} else { $health += 'Il primo controllo del runtime deve ancora terminare.' }
$health += 'Applicazioni abilitate sul ponte:'
foreach ($key in $apps.Keys) { if (Test-Path -LiteralPath (Join-Path $dir ("app-"+$key+".on"))) { $health += $apps[$key] } }
$health += Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $PSScriptRoot 'Comandi per gli assistenti.txt')
$report = Join-Path $desktop 'Ponte Manuel\Rapporto per assistenza.txt'
[IO.File]::WriteAllLines($report,[string[]]$health,[Text.UTF8Encoding]::new($true))
if ($Azione -eq 'diagnostica') { $health; return }
if ($Nome -notin 'copilot','chatgpt') { throw 'Scegli copilot o chatgpt.' }
Set-Clipboard -Value ($health -join [Environment]::NewLine)
if ($Nome -eq 'copilot') {
    $app = Get-StartApps | Where-Object Name -eq 'Copilot' | Select-Object -First 1
    if (!$app) { Start-Process 'https://copilot.microsoft.com/' }
    else { Start-Process explorer.exe -ArgumentList ('shell:AppsFolder\'+$app.AppID) }
} else {
    $app = Get-StartApps | Where-Object { $_.Name -eq 'ChatGPT' -and $_.AppID -notmatch 'Codex' } | Select-Object -First 1
    if ($app) { Start-Process explorer.exe -ArgumentList ('shell:AppsFolder\'+$app.AppID) }
    else {
        $bridge = Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path (Split-Path $PSScriptRoot) 'ponte-locale.json') | ConvertFrom-Json
        $url = 'https://chatgpt.com/'
        $binding = Join-Path $dir 'scheda-chatgpt.json'
        if (Test-Path -LiteralPath $binding) {
            $selected = Get-Content -Raw -LiteralPath $binding | ConvertFrom-Json
            if ($selected.abilitato -and $selected.url -like 'https://chatgpt.com/*') { $url = $selected.url }
            if ($selected.abilitato -and $selected.scheda -match '^[a-fA-F0-9]+$') {
                try {
                    $tabs = Invoke-RestMethod 'http://127.0.0.1:9222/json/list' -TimeoutSec 2
                    if ($tabs | Where-Object { $_.id -eq $selected.scheda -and $_.url -eq $url }) {
                        $null = Invoke-WebRequest -UseBasicParsing -Uri ('http://127.0.0.1:9222/json/activate/'+$selected.scheda) -TimeoutSec 2
                        Write-Output 'Rapporto negli appunti. Incollalo nella chat.'; return
                    }
                } catch {}
            }
        }
        Start-Process -FilePath $bridge.chrome -ArgumentList ('--user-data-dir="'+$bridge.user_data_dir+'" --profile-directory="'+$bridge.profile+'" "'+$url+'"')
    }
}
Write-Output 'Rapporto pronto negli appunti. Incollalo nella conversazione per chiedere assistenza.'

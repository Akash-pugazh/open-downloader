# Run from PowerShell without administrator privileges. Keep this folder in place.
param([switch]$UpdateTools, [switch]$Open, [switch]$EnableSpotify)
$ErrorActionPreference = 'Stop'

function Refresh-Path {
    $env:Path = "$env:Path;$([Environment]::GetEnvironmentVariable('Path', 'Machine'));$([Environment]::GetEnvironmentVariable('Path', 'User'))"
}

Refresh-Path
$tools = [ordered]@{
    'yt-dlp.exe' = 'yt-dlp.yt-dlp'
    'ffmpeg.exe' = 'Gyan.FFmpeg'
    'deno.exe' = 'DenoLand.Deno'
    'pythonw.exe' = 'Python.Python.3.14'
}
foreach ($tool in $tools.GetEnumerator()) {
    $installed = Get-Command -Name $tool.Key -CommandType Application -ErrorAction SilentlyContinue
    if (-not $installed -or ($UpdateTools -and $tool.Key -ne 'pythonw.exe')) {
        # install is also Winget's install-or-upgrade command for an exact ID.
        & winget.exe install --id $tool.Value --exact --source winget --accept-source-agreements --accept-package-agreements --disable-interactivity
        # 0x8A15002B means no applicable upgrade was found.
        if ($LASTEXITCODE -notin 0, -1978335189) { throw "WinGet could not set up $($tool.Value) ($LASTEXITCODE)." }
        Refresh-Path
    }
    $null = Get-Command -Name $tool.Key -CommandType Application
}

$python = (Get-Command pythonw.exe -CommandType Application | Select-Object -First 1).Source
$venv = Join-Path $env:LOCALAPPDATA 'LocalVideoDownloader\spotdl-venv'
$spotifyPython = Join-Path $venv 'Scripts\python.exe'
if ($EnableSpotify -or ($UpdateTools -and (Test-Path $spotifyPython))) {
    if (-not (Test-Path $spotifyPython)) {
        $consolePython = Join-Path (Split-Path -Parent $python) 'python.exe'
        & $consolePython -m venv $venv
        if ($LASTEXITCODE -ne 0) { throw 'Could not create the isolated Spotify environment.' }
    }
    & $spotifyPython -m pip install --disable-pip-version-check -q -r (Join-Path $PSScriptRoot 'requirements-spotify.txt')
    if ($LASTEXITCODE -ne 0) { throw 'Could not install the Spotify dependencies.' }
    & $spotifyPython -m pip check
    if ($LASTEXITCODE -ne 0) { throw 'Spotify dependencies are inconsistent.' }
}
$server = Join-Path $PSScriptRoot 'server.py'
$startup = [Environment]::GetFolderPath('Startup')
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut((Join-Path $startup 'Open Downloader.lnk'))
$link.TargetPath = $python
$link.Arguments = '"' + $server + '"'
$link.WorkingDirectory = $PSScriptRoot
$link.Description = 'Start the localhost video downloader at sign-in'
$link.Save()
$legacy = Join-Path $startup 'Local Video Downloader.lnk'
if (Test-Path -LiteralPath $legacy) {
    $previousLink = $shell.CreateShortcut($legacy)
    if ($previousLink.Arguments -eq $link.Arguments) { Remove-Item -LiteralPath $legacy }
}

# Restart only the instance from this checkout, never other Python processes.
$previous = @(Get-CimInstance Win32_Process -Filter "Name = 'pythonw.exe'" | Where-Object {
    $_.CommandLine -and $_.CommandLine.Contains('"' + $server + '"')
})
if ($previous) {
    Write-Host 'Restarting the local server; in-progress downloads will be interrupted.'
    foreach ($proc in $previous) {
        & taskkill.exe /PID $proc.ProcessId /T /F | Out-Null
        if ($LASTEXITCODE -ne 0 -and (Get-Process -Id $proc.ProcessId -ErrorAction SilentlyContinue)) {
            throw "Could not restart process $($proc.ProcessId)."
        }
    }
}
$instance = Start-Process -FilePath $python -ArgumentList ('"' + $server + '"') -WorkingDirectory $PSScriptRoot -PassThru
$url = 'http://127.0.0.1:8765/'
$healthy = $false
for ($i = 0; $i -lt 20 -and -not $instance.HasExited; $i++) {
    try {
        $result = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 1
        if ($result.StatusCode -eq 200 -and $result.Content.Contains('<title>Open Downloader</title>')) {
            $healthy = $true
            break
        }
    } catch { Start-Sleep -Milliseconds 250 }
}
if (-not $healthy -or $instance.HasExited) { throw "Server did not start. Check $env:LOCALAPPDATA\LocalVideoDownloader\server.log and port 8765." }
Write-Host "Ready at $url (also starts at Windows sign-in)."
if ($Open) { Start-Process $url }

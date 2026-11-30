param(
    [string]$Python = "python",
    [string]$Version = "1.1.1"
)

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$runtime = Join-Path $root "runtime39"
$archive = Join-Path $root "python-3.9.13-embed-amd64.zip"
$dist = Join-Path $root "dist\v$Version"
$work = Join-Path $root "build\installer-v$Version\work"
$spec = Join-Path $root "build\installer-v$Version\spec"
New-Item -ItemType Directory -Path $dist, $work, $spec -Force | Out-Null

if (-not (Test-Path -LiteralPath $runtime)) {
    if (-not (Test-Path -LiteralPath $archive)) {
        Invoke-WebRequest `
            -Uri "https://www.python.org/ftp/python/3.9.13/python-3.9.13-embed-amd64.zip" `
            -OutFile $archive
    }
    Expand-Archive -LiteralPath $archive -DestinationPath $runtime
}

& (Join-Path $runtime "python.exe") (Join-Path $root "scripts\compile_payload.py")
if ($LASTEXITCODE -ne 0) {
    throw "Python 3.9 payload compilation failed."
}

& $Python -m PyInstaller `
    --noconfirm `
    --clean `
    --onefile `
    --console `
    --distpath $dist `
    --workpath $work `
    --specpath $spec `
    --name "TempoHub-NetEase-Installer-v$Version" `
    --add-data "$root\tools\patch_temphub.py;tools" `
    --add-data "$root\payload;payload" `
    --add-data "$root\ui\lyrics_settings_v2.py;ui" `
    --add-data "$root\scripts\create_shortcuts.ps1;scripts" `
    --add-data "$root\scripts\launch_netease_lyrics.ps1;scripts" `
    --add-data "$root\scripts\uninstall.ps1;scripts" `
    --add-data "$runtime;runtime39" `
    --hidden-import "PyInstaller.archive.readers" `
    --hidden-import "PyInstaller.archive.writers" `
    "$root\installer.py"
if ($LASTEXITCODE -ne 0) {
    throw "Installer build failed."
}

Write-Host "Installer: $(Join-Path $dist "TempoHub-NetEase-Installer-v$Version.exe")"

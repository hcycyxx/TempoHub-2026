param(
    [Parameter(Mandatory = $true)]
    [string]$AppDir
)

$ErrorActionPreference = "Stop"
$appDirPath = (Resolve-Path -LiteralPath $AppDir).Path
$folderName = Split-Path -Leaf $appDirPath
$versionLabel = if ($folderName -match "(v\d+\.\d+\.\d+)$") {
    $Matches[1]
} else {
    ""
}
$versionSuffix = if ($versionLabel) { " $versionLabel" } else { "" }
$exe = Join-Path $appDirPath "EDIFIER TempoHub.exe"
$pythonw = Join-Path $appDirPath "runtime\pythonw.exe"
$launcher = Join-Path $appDirPath "launch_netease_lyrics.ps1"
$settings = Join-Path $appDirPath "lyrics_settings.py"

if (-not (Test-Path -LiteralPath $exe)) {
    throw "Patched TempoHub executable is missing."
}
if (-not (Test-Path -LiteralPath $pythonw)) {
    throw "Python runtime is missing."
}

$shell = New-Object -ComObject WScript.Shell
$desktop = [Environment]::GetFolderPath("Desktop")

$mainLink = Join-Path $desktop ("EDIFIER TempoHub - 网易云歌词" + $versionSuffix + ".lnk")
$main = $shell.CreateShortcut($mainLink)
$main.TargetPath = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
$main.Arguments = (
    '-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "' +
    $launcher +
    '"'
)
$main.WorkingDirectory = $appDirPath
$main.IconLocation = "$exe,0"
$main.Description = "打开歌词控制台，由按钮手动拉起 TempoHub 和网易云"
$main.Save()

$settingsLink = Join-Path $desktop ("EDIFIER TempoHub - 歌词显示设置" + $versionSuffix + ".lnk")
$settingsShortcut = $shell.CreateShortcut($settingsLink)
$settingsShortcut.TargetPath = $pythonw
$settingsShortcut.Arguments = '"' + $settings + '"'
$settingsShortcut.WorkingDirectory = $appDirPath
$settingsShortcut.IconLocation = "$exe,0"
$settingsShortcut.Description = "Halo PixelBar 控制台"
$settingsShortcut.Save()

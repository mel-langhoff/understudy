# Optional: creates separately named shortcuts, not the old Understudy icons.
$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
$Target = Join-Path $Root '.venv\Scripts\pythonw.exe'
$Icon = Join-Path $Root 'understudy2\assets\understudy.ico'
if (!(Test-Path $Target)) { throw 'Understudy .venv was not found.' }
$Shell = New-Object -ComObject WScript.Shell
$Desktop = [Environment]::GetFolderPath('DesktopDirectory')
$Programs = [Environment]::GetFolderPath('Programs')
foreach ($Folder in @($Desktop, $Programs)) {
    $Path = Join-Path $Folder 'Understudy - Opening Night.lnk'
    $Shortcut = $Shell.CreateShortcut($Path)
    $Shortcut.TargetPath = $Target
    $Shortcut.WorkingDirectory = $Root
    $Shortcut.Arguments = '-m understudy2'
    if (Test-Path $Icon) { $Shortcut.IconLocation = $Icon + ',0' }
    $Shortcut.Description = 'Understudy 5.0 - Opening Night'
    $Shortcut.Save()
    Write-Output "Created $Path"
}

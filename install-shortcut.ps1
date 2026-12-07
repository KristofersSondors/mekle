$ErrorActionPreference = "Stop"

$appDir = "C:\Users\user2\Desktop\mekle"
$pythonw = Join-Path $appDir ".venv\Scripts\pythonw.exe"
$mainPy = Join-Path $appDir "main.py"
$iconPath = Join-Path $appDir "assets\icon.ico"

$wsh = New-Object -ComObject WScript.Shell

# Desktop shortcut
$sc = $wsh.CreateShortcut("C:\Users\user2\Desktop\Meklē.lnk")
$sc.TargetPath = $pythonw
$sc.Arguments = "`"$mainPy`""
$sc.WorkingDirectory = $appDir
$sc.IconLocation = "$iconPath,0"
$sc.Description = "Meklē — 100% Local AI Semantic Search"
$sc.Save()

# Start Menu shortcut
$startMenuDir = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"
$sc2 = $wsh.CreateShortcut((Join-Path $startMenuDir "Meklē.lnk"))
$sc2.TargetPath = $pythonw
$sc2.Arguments = "`"$mainPy`""
$sc2.WorkingDirectory = $appDir
$sc2.IconLocation = "$iconPath,0"
$sc2.Description = "Meklē — 100% Local AI Semantic Search"
$sc2.Save()

Write-Output "Installed Meklē Desktop & Start Menu shortcuts!"

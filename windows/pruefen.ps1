# Installiert BuildWatch.msi, prüft das installierte Programm und entfernt es wieder.
# Aufruf aus dem Quellordner, mit Verwalterrechten. pruef-lib enthält pytest, pytest-qt und pytest-timeout.
$ErrorActionPreference = "Stop"
$out = New-Item -ItemType Directory -Force pruefung
$msi = (Resolve-Path BuildWatch.msi).Path
$dir = "$env:ProgramFiles\BuildWatch"; $exe = "$dir\BuildWatch.exe"
$bad = @()

function Msi($what, $log) {
    $p = Start-Process msiexec -Wait -PassThru -ArgumentList $what, "`"$msi`"", "/qn", "/l*v", "`"$out\$log`""
    if ($p.ExitCode) { Get-Content "$out\$log" -Tail 40; throw "msiexec $what meldet $($p.ExitCode)" }
}
function Py($name, $argv, $sec) {
    $p = Start-Process $exe -PassThru -NoNewWindow -ArgumentList (@("--python") + $argv) `
        -RedirectStandardOutput "$out\$name.txt" -RedirectStandardError "$out\$name-fehler.txt"
    $null = $p.Handle
    if (-not $p.WaitForExit($sec * 1000)) { $p.Kill(); $script:bad += "$name dauert zu lange" }
    elseif ($p.ExitCode) { $script:bad += "$name meldet $($p.ExitCode)" }
    Get-Content "$out\$name.txt", "$out\$name-fehler.txt" -Tail 200 -Encoding utf8
}
function Shot($name) {
    Add-Type -AssemblyName System.Windows.Forms, System.Drawing
    $r = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
    $b = New-Object System.Drawing.Bitmap $r.Width, $r.Height
    [System.Drawing.Graphics]::FromImage($b).CopyFromScreen($r.Location, [System.Drawing.Point]::Empty, $r.Size)
    $b.Save("$out\$name.png")
}

$env:PYTHONUTF8 = "1"
Msi "/i" "installieren.log"
foreach ($f in $exe, "$env:ProgramData\Microsoft\Windows\Start Menu\Programs\BuildWatch.lnk", "$env:PUBLIC\Desktop\BuildWatch.lnk") {
    if (-not (Test-Path $f)) { $bad += "fehlt: $f" }
}

Write-Host "== Inhalt"
Py "summe" @("windows\pruefen.py", "summe", "`"$dir`"") 60
Write-Host "== Bausteine, Karte, DWG"
Py "bausteine" @("windows\pruefen.py", "bausteine", "pruefung") 180
Write-Host "== Tests mit dem installierten Programm"
# Ohne echte Oberfläche ("offscreen") fehlen unter Windows Schriften, PDF-Texte bleiben dann leer
Py "tests" @("windows\pruefen.py", "tests", "windows") 900

Write-Host "== Start wie durch den Benutzer, Projektdatei per Doppelklick"
Copy-Item windows\probe.buildwatch "$env:TEMP\Prüfung Köln.buildwatch"
Start-Process "$env:TEMP\Prüfung Köln.buildwatch"
Start-Sleep 25
$p = Get-Process BuildWatch -ErrorAction SilentlyContinue
Shot "programm"
if (-not $p) { $bad += "Programm läuft nach dem Start nicht" }
else {
    Write-Host "Fenster: $($p.MainWindowTitle)"
    if ($p.MainWindowTitle -notmatch "BuildWatch") { $bad += "kein Hauptfenster: $($p.MainWindowTitle)" }
    $null = $p.CloseMainWindow()
    if (-not $p.WaitForExit(15000)) { Shot "schliessen"; $p.Kill(); $bad += "Programm schließt nicht" }
}

Write-Host "== Update aus dem Programm"
$new = "$env:TEMP\Prüfung & Köln.msi"
Copy-Item Pruefpaket.msi $new
Py "update" @("windows\pruefen.py", "update", "`"$new`"") 60
$end = (Get-Date).AddSeconds(240); $p = $null
while (-not $p -and (Get-Date) -lt $end) { Start-Sleep 3; $p = Get-Process BuildWatch -ErrorAction SilentlyContinue | Where-Object MainWindowTitle }
if (-not $p) { $bad += "Programm startet nach dem Update nicht" }
else {
    $null = $p.CloseMainWindow()
    if (-not $p.WaitForExit(15000)) { $p.Kill(); $bad += "Programm schließt nach dem Update nicht" }
}

$found = @(Get-ItemProperty "HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*" | Where-Object DisplayName -eq "BuildWatch" | ForEach-Object DisplayVersion)
Write-Host "Installiert nach dem Update: $found"
if ("$found" -eq "99.0.0") { $msi = $new } else {
    $bad += "Update nicht installiert, vorhanden: $found"
    Get-Content "$new.log" -TotalCount 60 -ErrorAction Continue
    Get-WinEvent -FilterHashtable @{LogName = "Application"; ProviderName = "MsiInstaller"} -MaxEvents 6 | ForEach-Object Message
}

Msi "/x" "entfernen.log"
if (Test-Path $dir) { $bad += "Reste nach dem Entfernen: $((Get-ChildItem $dir -Recurse -File).Count) Dateien" }
if ($bad) { $bad | ForEach-Object { Write-Host "FEHLER: $_" }; exit 1 }
Write-Host "Alles in Ordnung"

# Install the built Windows app the way a user would, open it, and take a screenshot of its window, so a build is
# known to install and open, not only to pass its self-check. Used by .github/workflows/windows.yml.
#   powershell -File packaging\try_windows_install.ps1 dist-build\Audiobook-Maker-0.9.0-windows-x64-setup.exe shot.png
param([string]$Setup, [string]$Screenshot)
$ErrorActionPreference = "Stop"

Write-Host "== Install (silently, for this user)"
$p = Start-Process -FilePath $Setup -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART" -Wait -PassThru
if ($p.ExitCode -ne 0) { throw "The installer failed (exit code $($p.ExitCode))" }
$exe = "$env:LOCALAPPDATA\Programs\Audiobook Maker\Audiobook Maker.exe"
if (-not (Test-Path $exe)) { throw "Not installed where expected: $exe" }
$shortcut = "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Audiobook Maker.lnk"
if (-not (Test-Path $shortcut)) { throw "No Start menu entry: $shortcut" }

Write-Host "== Open it"
$app = Start-Process -FilePath $exe -PassThru
Start-Sleep -Seconds 40  # the first launch unpacks nothing, but loading Tk and the fonts takes a while on a runner
if ($app.HasExited) { throw "The app closed by itself (exit code $($app.ExitCode))" }
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$screen = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
$bitmap = New-Object System.Drawing.Bitmap $screen.Width, $screen.Height
[System.Drawing.Graphics]::FromImage($bitmap).CopyFromScreen($screen.Location, [System.Drawing.Point]::Empty, $screen.Size)
$bitmap.Save($Screenshot, [System.Drawing.Imaging.ImageFormat]::Png)
Stop-Process -Id $app.Id
$log = "$env:LOCALAPPDATA\Audiobook Maker\Logs\app.log"
if (Test-Path $log) { Write-Host "== app.log"; Get-Content $log }
if ((Test-Path $log) -and (Select-String -Path $log -Pattern "Traceback" -Quiet)) { throw "The app logged an error" }

Write-Host "== Uninstall"
$p = Start-Process -FilePath "$env:LOCALAPPDATA\Programs\Audiobook Maker\unins000.exe" `
    -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART" -Wait -PassThru
if ($p.ExitCode -ne 0) { throw "The uninstaller failed (exit code $($p.ExitCode))" }
Write-Host "== Installs, opens and uninstalls"

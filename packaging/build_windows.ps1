# Build Audiobook Maker for Windows (64-bit Intel/AMD) and its installer, Audiobook-Maker-<version>-windows-x64-setup.exe.
#   powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1           build, check, make the installer
#   $env:SKIP_NARRATE = "1"; powershell -File packaging\build_windows.ps1          skip the Kokoro narration check
# Needs: Windows 10 or 11, uv (https://docs.astral.sh/uv/), Inno Setup 6 (https://jrsoftware.org/isinfo.php) and the
# internet. Nothing is installed outside dist-build\ and packaging\bin\.
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"  # Invoke-WebRequest is many times slower while it draws a progress bar
$env:PYTHONUTF8 = "1"  # Python writes files and output as UTF-8, not the Windows code page (licences have names like Ř)
Set-Location (Split-Path -Parent $PSScriptRoot)
$Root = (Get-Location).Path
$Out = if ($env:OUT) { $env:OUT } else { Join-Path $Root "dist-build" }
$Version = (Select-String -Path version.py -Pattern '^VERSION = "(.*)"').Matches[0].Groups[1].Value
# FFmpeg 7.1.1 "essentials" build for 64-bit Windows from gyan.dev (GPL), from its GitHub mirror; see packaging/README.md.
$FfmpegZip = "https://github.com/GyanD/codexffmpeg/releases/download/7.1.1/ffmpeg-7.1.1-essentials_build.zip"
$FfmpegSha256 = "04861d3339c5ebe38b56c19a15cf2c0cc97f5de4fa8910e4d47e5e6404e4a2d4"

function Run {
    # Run a program and stop the build if it fails (PowerShell doesn't for outside programs).
    & $args[0] @($args | Select-Object -Skip 1)
    if ($LASTEXITCODE -ne 0) { throw "Failed ($LASTEXITCODE): $($args -join ' ')" }
}

Write-Host "== Audiobook Maker $Version"

Write-Host "== Python environment ($Out\venv)"
Run uv venv --python 3.11 --allow-existing "$Out\venv"
$Py = "$Out\venv\Scripts\python.exe"
Run uv pip install --python $Py -r requirements.txt -r packaging/requirements-build.txt

Write-Host "== FFmpeg"
New-Item -ItemType Directory -Force packaging\bin | Out-Null
if (-not ((Test-Path packaging\bin\ffmpeg.exe) -and (Test-Path packaging\bin\ffprobe.exe))) {
    $zip = "$Out\ffmpeg.zip"
    Invoke-WebRequest -Uri $FfmpegZip -OutFile $zip
    $got = (Get-FileHash -Algorithm SHA256 $zip).Hash.ToLower()
    if ($got -ne $FfmpegSha256) { Remove-Item $zip; throw "FFmpeg download has the wrong checksum: $got" }
    $unzipped = "$Out\ffmpeg"
    if (Test-Path $unzipped) { Remove-Item -Recurse -Force $unzipped }
    Expand-Archive $zip -DestinationPath $unzipped
    foreach ($tool in "ffmpeg.exe", "ffprobe.exe") {
        Copy-Item (Get-ChildItem -Recurse -Path $unzipped -Filter $tool | Select-Object -First 1).FullName packaging\bin\
    }
}

Write-Host "== Licences"
# Every bundled Python package's licence text, for Settings > Licences (see THIRD-PARTY-NOTICES.md).
$packagesFile = "$Out\python-licences.txt"
Run uv tool run --from pip-licenses==5.5.5 pip-licenses --python $Py --from=mixed --with-urls `
    --with-license-file --no-license-path --format=plain-vertical --output-file $packagesFile
$packages = Get-Content -Encoding UTF8 $packagesFile
$licences = @(
    "Audiobook Maker $Version`: licences of the software it includes"
    "A summary is in THIRD-PARTY-NOTICES.md. FFmpeg (bundled, GPL-3.0) has the same licence as the app, below."
    ""
    "==== Audiobook Maker and FFmpeg: GNU General Public License, version 3 ===="
    (Get-Content -Raw -Encoding UTF8 LICENSE)
    ""
    "==== Python packages ===="
) + $packages
[IO.File]::WriteAllLines("$Root\THIRD-PARTY-LICENSES.txt", [string[]]$licences)  # UTF-8, which the app reads

Write-Host "== Icon and version details"
Run $Py packaging/make_icon.py packaging/icon.png
Run $Py packaging/make_windows_files.py

Write-Host "== PyInstaller"
Run $Py -m PyInstaller --noconfirm --clean --distpath "$Out\dist" --workpath "$Out\work" packaging/audiobook_maker.spec
$App = "$Out\dist\Audiobook Maker"

Write-Host "== Self-check of the built app"
$check = @("--self-check")
if (-not $env:SKIP_NARRATE) {
    $check += "--narrate"
    # The narration check runs offline, so fetch Kokoro's model and one voice first if they aren't here yet.
    Run $Py -c "import downloads; downloads.fetch(['kokoro'], files={'kokoro': downloads.kokoro_files(['am_michael'])})"
}
# The app is a windowed program with nowhere to print, so it writes what it finds to a file, read here.
$log = "$Out\self-check.txt"
$check += @("--log", "`"$log`"")
$proc = Start-Process -FilePath "$App\Audiobook Maker.exe" -ArgumentList $check -Wait -PassThru -NoNewWindow
if (Test-Path $log) { Get-Content $log }
if ($proc.ExitCode -ne 0) { throw "The self-check failed (exit code $($proc.ExitCode))" }

Write-Host "== Installer"
$iscc = (Get-Command iscc.exe -ErrorAction SilentlyContinue).Source
if (-not $iscc) { $iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" }
if (-not (Test-Path $iscc)) { throw "Inno Setup 6 isn't installed (https://jrsoftware.org/isinfo.php)" }
Run $iscc /Q "/DAppVersion=$Version" "/DSourceDir=$App" "/DOutputDir=$Out" packaging\windows_installer.iss
$setup = "$Out\Audiobook-Maker-$Version-windows-x64-setup.exe"
"{0:N0} MB app folder" -f ((Get-ChildItem -Recurse $App | Measure-Object Length -Sum).Sum / 1MB)
"{0:N0} MB installer" -f ((Get-Item $setup).Length / 1MB)
Write-Host "== Done: $setup"

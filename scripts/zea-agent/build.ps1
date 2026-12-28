# Builds ZeaAgent.exe, the Windows app that lets Zea use this computer. Run from the repository root:
#   powershell -ExecutionPolicy Bypass -File scripts\zea-agent\build.ps1
# Needs Python 3.12 on the PATH. The result is dist\ZeaAgent.exe (about 22 MB, no Python needed to run it).
# The script runs the packaged app's own self-check and fails if anything is missing, so a broken build is never published.
$ErrorActionPreference = 'Stop'
$root = (Get-Location).Path
$agent = Join-Path $root 'backend\open_webui\static\zea-agent'   # absolute: PyInstaller resolves relative paths from the spec folder
$work = Join-Path $root 'build\zea-agent'
New-Item -ItemType Directory -Force $work | Out-Null

python -m pip install --quiet -r (Join-Path $agent 'requirements.txt') pyinstaller==6.22.3
if ($LASTEXITCODE -ne 0) { throw 'pip install failed' }
Push-Location $work
python (Join-Path $root 'scripts\zea-agent\make_icon.py')
Pop-Location
python -m PyInstaller --noconfirm --clean --onefile --windowed --name ZeaAgent `
  --icon (Join-Path $work 'zea.ico') --paths $agent --collect-all uiautomation --collect-all comtypes `
  --distpath (Join-Path $root 'dist') --workpath $work --specpath $work (Join-Path $agent 'zea_agent_app.py')
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed' }

$exe = Join-Path $root 'dist\ZeaAgent.exe'
if (-not (Test-Path $exe)) { throw 'The build did not produce dist\ZeaAgent.exe' }
$mb = [math]::Round((Get-Item $exe).Length / 1MB, 1)
if ($mb -lt 10) { throw "ZeaAgent.exe is only $mb MB: the libraries were not packaged" }

# The packaged app checks itself: window library and every library it needs must load.
$report = Join-Path $env:USERPROFILE '.zea-agent\selftest.json'
Remove-Item $report -ErrorAction SilentlyContinue
$p = Start-Process $exe -ArgumentList '--selftest' -Wait -PassThru
if (-not (Test-Path $report)) { throw 'The packaged app did not write its self-check report' }
$result = Get-Content $report -Raw | ConvertFrom-Json
foreach ($key in 'window', 'websockets', 'pyautogui', 'mss', 'PIL', 'uiautomation') {
  if ($result.$key -ne 'ok') { throw "Packaged app check failed: $key = $($result.$key)" }
}
"ZeaAgent.exe built: $mb MB, self-check passed (screen: $($result.screen))"

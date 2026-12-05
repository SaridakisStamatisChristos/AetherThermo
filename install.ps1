$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$python = if ($env:PYTHON) { $env:PYTHON } else { 'python' }
& $python -c "import sys; assert sys.version_info[:2] in ((3,11),(3,12)), 'Python 3.11 or 3.12 required'"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
if (!(Test-Path .venv)) { & $python -m venv .venv; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE } }
& .\.venv\Scripts\python.exe -m pip install '.[studio]'
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& .\.venv\Scripts\aetherthermo.exe doctor --json
exit $LASTEXITCODE

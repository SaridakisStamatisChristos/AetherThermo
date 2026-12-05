param([string]$Wheelhouse)
$ErrorActionPreference = 'Stop'
if ($Wheelhouse) { $env:AETHER_WHEELHOUSE = (Resolve-Path -LiteralPath $Wheelhouse).Path }
Set-Location $PSScriptRoot
$python = if ($env:PYTHON) { $env:PYTHON } else { 'python' }
& $python -c "import sys; assert sys.version_info[:2] in ((3,11),(3,12)), 'Python 3.11 or 3.12 required'"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
if ((Test-Path .venv) -and !(Test-Path .venv/.aetherthermo)) { throw "Refusing unrelated .venv" }
if (!(Test-Path .venv)) { & $python -m venv .venv; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }; New-Item .venv/.aetherthermo -ItemType File | Out-Null }
if ($env:AETHER_WHEELHOUSE) {
  & .\.venv\Scripts\python.exe -m pip install --no-index --find-links $env:AETHER_WHEELHOUSE --require-hashes -r (Join-Path $env:AETHER_WHEELHOUSE requirements.lock)
} else { & .\.venv\Scripts\python.exe -m pip install '.[studio]' }
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& .\.venv\Scripts\aetherthermo.exe doctor --json
exit $LASTEXITCODE

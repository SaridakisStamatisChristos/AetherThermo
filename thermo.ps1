$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
& .\.venv\Scripts\aetherthermo.exe serve @args
exit $LASTEXITCODE

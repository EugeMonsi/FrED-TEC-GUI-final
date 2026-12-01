$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path -LiteralPath '.venv/Scripts/python.exe')) {
    throw 'Ejecuta primero .\instalar.ps1'
}
& .\.venv\Scripts\python.exe main.py @args
exit $LASTEXITCODE

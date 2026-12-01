$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
python -m venv .venv
if ($LASTEXITCODE -ne 0) { throw 'No se pudo crear el entorno virtual.' }
& .\.venv\Scripts\python.exe -m pip install -r requirements-tested.txt
if ($LASTEXITCODE -ne 0) { throw 'No se pudieron instalar las dependencias.' }
Write-Host 'Instalación completa. Ejecuta .\iniciar.ps1'

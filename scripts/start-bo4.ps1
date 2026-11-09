param([int]$FrontendPort = 8543)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
$env:BO4_FARAH_CORS_ORIGINS = "http://localhost:$FrontendPort,http://127.0.0.1:$FrontendPort"
& '.\.venv\Scripts\python.exe' -m uvicorn ai.agents.bo4_farah_smart_shopping.bo4_farah_api:app --host 127.0.0.1 --port 8764 --no-access-log
exit $LASTEXITCODE

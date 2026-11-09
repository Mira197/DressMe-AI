param([switch]$DevelopmentOnly)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
if ($DevelopmentOnly) {
    # Explicit offline development mode; it does not satisfy the AI/n8n demo.
    $env:DATABASE_URL = 'sqlite+aiosqlite:///./.cache/dressme-dev.db'
    $env:PLANNER_EXECUTOR = 'direct'
    $env:AI_ENABLED = 'false'
    New-Item -ItemType Directory -Force -Path '.cache' | Out-Null
}
& '.\.venv\Scripts\python.exe' -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --workers 1
exit $LASTEXITCODE

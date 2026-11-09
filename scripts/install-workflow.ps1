$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
$ready = $false
for ($attempt = 0; $attempt -lt 120; $attempt++) {
    try {
        $response = Invoke-WebRequest -Uri 'http://127.0.0.1:5678/healthz/readiness' -TimeoutSec 3
        if ($response.StatusCode -eq 200) { $ready = $true; break }
    } catch { }
    Start-Sleep -Seconds 1
}
if (-not $ready) { throw 'n8n non prêt. Démarrez Docker et attendez la fin des migrations avant cet import.' }
& docker compose exec -T n8n n8n import:workflow --input=/workflows/bo6-planner.json
if ($LASTEXITCODE -ne 0) { throw 'Import n8n échoué.' }
& docker compose exec -T n8n n8n publish:workflow --id=BO6PlannerV1
if ($LASTEXITCODE -ne 0) { throw 'Publication n8n échouée. Publiez le workflow depuis localhost:5678.' }
& docker compose restart n8n
if ($LASTEXITCODE -ne 0) { throw 'Redémarrage du service DressMe n8n échoué.' }

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
if (-not (Test-Path -LiteralPath '.env')) {
    $dbSecret = [Guid]::NewGuid().ToString('N')
    $apiSecret = [Guid]::NewGuid().ToString('N') + [Guid]::NewGuid().ToString('N')
    $encryptionSecret = [Guid]::NewGuid().ToString('N') + [Guid]::NewGuid().ToString('N')
    $template = Get-Content -LiteralPath '.env.example' -Raw
    $template = $template.Replace('replace-with-local-password', $dbSecret)
    $template = $template.Replace('INTERNAL_API_TOKEN=replace-with-generated-secret', "INTERNAL_API_TOKEN=$apiSecret")
    $template = $template.Replace('N8N_ENCRYPTION_KEY=replace-with-generated-secret', "N8N_ENCRYPTION_KEY=$encryptionSecret")
    [System.IO.File]::WriteAllText((Join-Path $projectRoot '.env'), $template)
    Write-Host 'Configuration locale créée avec des secrets aléatoires.'
} else { Write-Host 'Configuration .env existante conservée.' }

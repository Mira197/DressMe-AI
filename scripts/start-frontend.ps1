param([int]$Port = 8543)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Join-Path (Split-Path -Parent $PSScriptRoot) 'frontend')
& npm.cmd run dev -- --port $Port
exit $LASTEXITCODE

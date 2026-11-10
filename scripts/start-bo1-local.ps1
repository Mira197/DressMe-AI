param()
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
if (Get-NetTCPConnection -State Listen -LocalPort 8761 -ErrorAction SilentlyContinue) {
    throw 'Port 8761 is occupied. Leave the running BO1 instance alone or close its terminal before restarting.'
}
& "$projectRoot\.venv-bo1\Scripts\python.exe" "$PSScriptRoot\bo1-local-server.py"
exit $LASTEXITCODE

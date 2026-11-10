param([Parameter(Mandatory=$true)][string]$SourceBo1)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$sourceRoot = (Resolve-Path -LiteralPath $SourceBo1).Path
$destinationRoot = Join-Path $projectRoot 'ai\bo1_aya'
# Only deployment assets; never databases, .env, or business source files.
$relativePaths = @(
    'bo1_aya_models\bo1_aya_clip_fashion_universe\bo1_aya_clip_model',
    'bo1_aya_models\bo1_aya_clip_fashion_universe\bo1_aya_corner_config.json',
    'bo1_aya_models\bo1_aya_triposr_v5_full_deploy',
    'bo1_aya_models\bo1_aya_v7_best.pt',
    'bo1_aya_models\BO1_AYA_V9X_PIPELINE_RECOVERY\checkpoints\V9G\bo1_aya_v9g_best.pt',
    'bo1_aya_models\bo1_aya_u2net.onnx',
    'bo1_aya_triposr_v9_full_deploy\dependencies\bo1_aya_native_cpu',
    'bo1_aya_models\BO1_AYA_COMPLETE_MODEL\v9x_final.glb'
)
foreach ($relative in $relativePaths) {
    $source = Join-Path $sourceRoot $relative
    if (-not (Test-Path -LiteralPath $source)) { throw "Source asset missing: $relative" }
    $item = Get-Item -LiteralPath $source
    $files = if ($item.PSIsContainer) { Get-ChildItem -LiteralPath $source -File -Recurse } else { @($item) }
    foreach ($file in $files) {
        $suffix = $file.FullName.Substring($sourceRoot.Length).TrimStart('\')
        $destination = Join-Path $destinationRoot $suffix
        if (Test-Path -LiteralPath $destination) {
            if ((Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash -ne (Get-FileHash -LiteralPath $destination -Algorithm SHA256).Hash) {
                throw "Existing asset differs; refusing overwrite: $suffix"
            }
            continue
        }
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $destination) | Out-Null
        Copy-Item -LiteralPath $file.FullName -Destination $destination
        Write-Output "Restored $suffix"
    }
}

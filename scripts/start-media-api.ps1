param([switch]$WithModel, [int]$Port = 8000)

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $repoRoot
foreach ($line in Get-Content -LiteralPath (Join-Path $repoRoot 'config/media-local.env.example')) {
    if ($line -match '^([A-Z_]+)=(.*)$') {
        # Explicit caller environment takes precedence over the example defaults.
        if (-not [Environment]::GetEnvironmentVariable($Matches[1], 'Process')) {
            [Environment]::SetEnvironmentVariable($Matches[1], $Matches[2], 'Process')
        }
    }
}
if ($WithModel) {
    foreach ($line in Get-Content -LiteralPath (Join-Path $repoRoot 'config/media-model.env.example')) {
        if ($line -match '^([A-Z_]+)=(.*)$') {
            [Environment]::SetEnvironmentVariable($Matches[1], $Matches[2], 'Process')
        }
    }
} else {
    $env:MEDIA_ENABLE_MODEL = '0'
}
& (Join-Path $repoRoot '.venv/Scripts/python.exe') -m uvicorn demo.media_api.app:app --host 127.0.0.1 --port $Port
exit $LASTEXITCODE

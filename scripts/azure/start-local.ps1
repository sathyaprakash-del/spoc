param([int]$ApiPort=18001)
$ErrorActionPreference='Stop'
$projectRoot=(Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$logs=Join-Path $projectRoot '.local-tests'
New-Item -ItemType Directory -Force -Path $logs|Out-Null
if (-not (Test-Path (Join-Path $projectRoot '.env'))) {throw 'Prepare the ignored isolated local .env first'}
if (Get-NetTCPConnection -State Listen -LocalPort $ApiPort -ErrorAction SilentlyContinue) {throw 'Local API port already in use; preserve the existing process'}
& (Join-Path $projectRoot '.venv/Scripts/python.exe') -m scripts.azure.native_clone start
if ($LASTEXITCODE) {throw 'Native PostgreSQL did not start'}
& (Join-Path $projectRoot '.venv/Scripts/python.exe') -m scripts.azure.native_clone stage-code
if ($LASTEXITCODE) {throw 'Local source refresh failed; inspect active jobs'}
$env:MEDIA_LOCAL_API_PORT="$ApiPort"
$api=Start-Process -FilePath (Join-Path $projectRoot '.venv/Scripts/python.exe') -ArgumentList @('-m','scripts.azure.serve_local') -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $logs "local-api-$ApiPort.log") -RedirectStandardError (Join-Path $logs "local-api-$ApiPort-error.log")
# Bind IPv6 localhost only; preserve the user's existing IPv4 127.0.0.1:5173/8000 services.
$env:SPOC_MEDIA_API="http://127.0.0.1:$ApiPort"
& (Join-Path $projectRoot '.venv/Scripts/python.exe') -m scripts.azure.prepare_local_frontend
if ($LASTEXITCODE) {throw 'Isolated frontend restore failed'}
$frontend=Start-Process -FilePath node.exe -ArgumentList @('node_modules/vite/bin/vite.js','--host','::1','--port','5173','--strictPort') -WorkingDirectory (Join-Path $logs 'frontend-runtime') -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $logs 'local-frontend.log') -RedirectStandardError (Join-Path $logs 'local-frontend-error.log')
$state=@{api_pid=$api.Id;frontend_pid=$frontend.Id;api_port=$ApiPort;url='http://localhost:5173/';database='gradient_media';postgres_port=15433;api_started=$api.StartTime.ToUniversalTime().ToString('o');frontend_started=$frontend.StartTime.ToUniversalTime().ToString('o')}
$state|ConvertTo-Json|Set-Content (Join-Path $logs 'local-processes.json')
$state|ConvertTo-Json

param([switch]$StopDatabase)
$ErrorActionPreference='Stop'
$projectRoot=(Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
& (Join-Path $projectRoot '.venv/Scripts/python.exe') -m scripts.azure.native_clone check-idle
if ($LASTEXITCODE) {throw 'Wait for the local worker before stopping'}
$state=Get-Content (Join-Path $projectRoot '.local-tests/local-processes.json') -Raw|ConvertFrom-Json
foreach($kind in @('frontend','api')) {
    $taskPid=$state."${kind}_pid"
    $process=Get-Process -Id $taskPid -ErrorAction SilentlyContinue
    if (-not $process) {continue}
    $expected=[datetime]::Parse($state."${kind}_started").ToUniversalTime()
    if ([math]::Abs(($process.StartTime.ToUniversalTime()-$expected).TotalSeconds) -gt 1) {throw 'Process identity changed; refusing to stop a reused PID'}
    $metadata=Get-CimInstance Win32_Process -Filter "ProcessId=$taskPid"
    $pattern=if($kind -eq 'api') {'scripts.azure.serve_local'} else {'vite.*--host ::1'}
    if ($metadata.CommandLine -notmatch $pattern) {throw 'Unexpected process command; preserve it'}
    & taskkill.exe /PID $taskPid /T /F
    if ($LASTEXITCODE) {throw 'Task-owned process did not stop'}
}
if ($StopDatabase) {
    $binary=if($env:GRADIENT_LOCAL_PG_BIN) {$env:GRADIENT_LOCAL_PG_BIN} else {'C:/Program Files/PostgreSQL/17/bin'}
    & (Join-Path $binary 'pg_ctl.exe') -D (Join-Path $projectRoot '.local-tests/native-postgres/data') -m fast -w stop
    if ($LASTEXITCODE) {throw 'Native cluster stop failed'}
}
Write-Output 'Only task-owned local API/frontend stopped; existing user services preserved.'

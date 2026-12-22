# Run from the project folder after: conda activate mqtt
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$backend = Join-Path $root 'backend'
$modelA = Join-Path $backend 'models\occupancy_model.joblib'
$modelB = Join-Path $backend 'models\time_recommender_model.joblib'
if (-not (Test-Path $modelA) -or -not (Test-Path $modelB)) {
    throw 'Dua file model belum ada di backend\models.'
}

$pythonExe = (Get-Command python -ErrorAction Stop).Source
. (Join-Path $root 'load_backend_env.ps1')

$pidFile = Join-Path $root '.backend.pid'
if (Test-Path $pidFile) {
    $oldId = [int](Get-Content $pidFile -Raw)
    $oldProcess = Get-CimInstance Win32_Process -Filter "ProcessId=$oldId" -ErrorAction SilentlyContinue
    if ($oldProcess -and $oldProcess.CommandLine -match 'uvicorn app:app') {
        throw "Backend sudah berjalan (PID $oldId). Cek /health atau jalankan stop_backend_background.ps1."
    }
    Remove-Item $pidFile
}

$logDir = Join-Path $root 'logs'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$outputLog = Join-Path $logDir 'backend.out.log'
$errorLog = Join-Path $logDir 'backend.err.log'
$process = Start-Process -FilePath $pythonExe `
    -ArgumentList @('-m', 'uvicorn', 'app:app', '--host', '127.0.0.1', '--port', '8000') `
    -WorkingDirectory $backend -RedirectStandardOutput $outputLog `
    -RedirectStandardError $errorLog -PassThru
Set-Content -Path $pidFile -Value $process.Id

for ($attempt = 0; $attempt -lt 40; $attempt++) {
    Start-Sleep -Milliseconds 500
    try {
        $health = Invoke-RestMethod -Uri 'http://127.0.0.1:8000/health' -TimeoutSec 2
        if ($health.status -eq 'ok' -and $health.models -eq 2 -and
            (Get-Process -Id $process.Id -ErrorAction SilentlyContinue)) {
            Write-Host "Backend siap di http://127.0.0.1:8000 (PID $($process.Id), model: 2)."
            Write-Host "Log: $outputLog dan $errorLog"
            return
        }
    } catch { }
    if (-not (Get-Process -Id $process.Id -ErrorAction SilentlyContinue)) { break }
}
Write-Warning "Backend belum sehat. Periksa log: $errorLog"
if (Test-Path $errorLog) { Get-Content $errorLog -Tail 20 }
throw 'Backend gagal start. Baca backend.err.log untuk detail.'

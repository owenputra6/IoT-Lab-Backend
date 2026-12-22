# Run from any directory after activating the desired Python/Conda environment.
$ErrorActionPreference = 'Stop'
$projectRoot = $PSScriptRoot
$backendDir = Join-Path $projectRoot 'backend'
if (-not (Test-Path (Join-Path $backendDir 'models\occupancy_model.joblib')) -or
    -not (Test-Path (Join-Path $backendDir 'models\time_recommender_model.joblib'))) {
    throw 'Dua model backend belum ada.'
}
. (Join-Path $projectRoot 'load_backend_env.ps1')
Set-Location $backendDir
& (Get-Command python -ErrorAction Stop).Source -m uvicorn app:app --host 127.0.0.1 --port 8000

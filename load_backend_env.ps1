# Dot-source from a backend launcher. Values already set in the current process win.
$projectRoot = $PSScriptRoot
$backendDir = Join-Path $projectRoot 'backend'
foreach ($dotenvPath in @((Join-Path $backendDir '.env'), (Join-Path $projectRoot '.env'))) {
    if (-not (Test-Path -LiteralPath $dotenvPath)) { continue }
    foreach ($line in Get-Content -LiteralPath $dotenvPath) {
        if ($line -notmatch '^\s*(?:export\s+)?(XIKEA_[A-Z0-9_]+)\s*=\s*(.*?)\s*$') { continue }
        $variableName = $matches[1]
        $variableValue = $matches[2].Trim()
        if ($variableValue.Length -ge 2 -and
            (($variableValue[0] -eq '"' -and $variableValue[-1] -eq '"') -or
             ($variableValue[0] -eq "'" -and $variableValue[-1] -eq "'"))) {
            $variableValue = $variableValue.Substring(1, $variableValue.Length - 2)
        } else {
            $variableValue = ($variableValue -split '\s+#', 2)[0].Trim()
        }
        if ($variableValue -and $variableValue -notlike 'replace-with-*' -and
            [string]::IsNullOrWhiteSpace([Environment]::GetEnvironmentVariable($variableName, 'Process'))) {
            [Environment]::SetEnvironmentVariable($variableName, $variableValue, 'Process')
        }
    }
}

if (-not $env:XIKEA_LLM_URL) { $env:XIKEA_LLM_URL = 'https://api.openai.com/v1/chat/completions' }
if (-not $env:XIKEA_LLM_MODEL) { $env:XIKEA_LLM_MODEL = 'gpt-6-luna' }
if (-not $env:XIKEA_API_KEY -or $env:XIKEA_API_KEY -like 'replace-with-*') {
    $env:XIKEA_API_KEY = Read-Host 'XiKea backend key belum ada di .env; masukkan key yang sama dengan ThingsBoard'
}
if ([string]::IsNullOrWhiteSpace($env:XIKEA_API_KEY)) { throw 'XIKEA_API_KEY kosong.' }
if (-not $env:XIKEA_LLM_API_KEY -or $env:XIKEA_LLM_API_KEY -like 'replace-with-*') {
    $env:XIKEA_LLM_API_KEY = Read-Host 'OpenAI API key belum ada di .env; masukkan key'
}
if ([string]::IsNullOrWhiteSpace($env:XIKEA_LLM_API_KEY)) { throw 'XIKEA_LLM_API_KEY kosong.' }
Write-Host 'Konfigurasi XiKea siap; key tidak ditampilkan.'

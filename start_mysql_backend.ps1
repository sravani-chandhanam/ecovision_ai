# One-command launcher for EcoVision AI backend connected to MySQL (ecovision_ai)
# Usage: .\start_mysql_backend.ps1

$ErrorActionPreference = "Stop"

$env:MYSQL_HOST = if ($env:MYSQL_HOST) { $env:MYSQL_HOST } else { "127.0.0.1" }
$env:MYSQL_PORT = if ($env:MYSQL_PORT) { $env:MYSQL_PORT } else { "3306" }
$env:MYSQL_USER = if ($env:MYSQL_USER) { $env:MYSQL_USER } else { "root" }
$env:MYSQL_DATABASE = if ($env:MYSQL_DATABASE) { $env:MYSQL_DATABASE } else { "ecovision_ai" }

if (-not $env:MYSQL_PASSWORD) {
    $secure = Read-Host "MySQL password for $($env:MYSQL_USER)@$($env:MYSQL_HOST):$($env:MYSQL_PORT)/$($env:MYSQL_DATABASE)" -AsSecureString
    $bstr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try {
        $env:MYSQL_PASSWORD = [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)
    } finally {
        [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
    }
}

$python = Join-Path $PSScriptRoot "backend\venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    throw "Backend Python venv not found at $python"
}

if (-not $env:FRUITSENSE_AUTH_SECRET) {
    $env:FRUITSENSE_AUTH_SECRET = (& $python -c "import secrets; print(secrets.token_urlsafe(48))").Trim()
}

Write-Host "Starting EcoVision AI backend with MySQL ($($env:MYSQL_DATABASE))..." -ForegroundColor Green
& $python (Join-Path $PSScriptRoot "backend\app.py")

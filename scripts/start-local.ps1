[CmdletBinding()]
param(
    [ValidateRange(1024, 65535)]
    [int]$Port = 8000
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonExecutable = Join-Path $projectRoot '.venv/Scripts/python.exe'

if (-not (Test-Path -LiteralPath $pythonExecutable)) {
    throw 'Create .venv and install the backend dependencies from backend/pyproject.toml.'
}
if (-not (Test-Path -LiteralPath (Join-Path $projectRoot 'threatlens-frontend/dist/index.html'))) {
    throw 'Run npm.cmd --prefix threatlens-frontend run build first.'
}

Push-Location $projectRoot
try {
    Write-Host "ThreatLens Webapp: http://127.0.0.1:$Port"
    Write-Host 'Press Ctrl+C to stop the local server.'
    & $pythonExecutable -m uvicorn threatlens.main:app --host 127.0.0.1 --port $Port --no-access-log --no-proxy-headers
    if ($LASTEXITCODE -ne 0) {
        throw "The web server exited with code $LASTEXITCODE."
    }
}
finally {
    Pop-Location
}

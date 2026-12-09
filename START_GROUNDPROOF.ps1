#requires -Version 5.1
[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $Root

function Fail([string]$Message) {
    Write-Host ""
    Write-Host "[FAILED] $Message" -ForegroundColor Red
    Write-Host "Press Enter to close this window."
    [void](Read-Host)
    exit 1
}

function Check-Command([string]$Name) {
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        Fail "Required command '$Name' was not found. Install the prerequisite and run again."
    }
}

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host " GroundProof - OWASP-only startup" -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "Project: $Root"

# Lock this launcher to the intended corpus and dedicated collection.
$env:CHUNKS_FILE = "data/processed/chunks_owasp_only.jsonl"
$env:COLLECTION_NAME = "groundproof_owasp_hybrid"
$env:VECTOR_SIZE = "768"
$env:GENERATION_MODEL = "qwen3.5:4b"
$env:EMBEDDING_MODEL = "embeddinggemma"
$env:PYTHONUTF8 = "1"

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
}

# Python 3.12 is the supported Windows baseline for this release.
Check-Command "py"
& py -3.12 --version *> $null
if ($LASTEXITCODE -ne 0) {
    Fail "Python 3.12 is required. Install Python 3.12 and enable the Python launcher."
}

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "`n[1/9] Creating Python virtual environment..." -ForegroundColor Yellow
    & py -3.12 -m venv .venv
    if ($LASTEXITCODE -ne 0) { Fail "Could not create .venv." }
}

$Python = Join-Path $Root ".venv\Scripts\python.exe"
Write-Host "`n[2/9] Installing/checking Python dependencies..." -ForegroundColor Yellow
& $Python -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { Fail "pip upgrade failed." }
& $Python -m pip install -r requirements-dev.txt
if ($LASTEXITCODE -ne 0) { Fail "Python dependency installation failed." }

Write-Host "`n[3/9] Checking Qdrant..." -ForegroundColor Yellow
$qdrantReady = $false
try {
    $null = Invoke-RestMethod -Uri "http://127.0.0.1:6333/" -TimeoutSec 2
    $qdrantReady = $true
    Write-Host "Using the already-running Qdrant service on port 6333." -ForegroundColor Green
} catch {
    Check-Command "docker"
    & docker info *> $null
    if ($LASTEXITCODE -ne 0) {
        Fail "Docker is installed but Docker Desktop is not running. Start Docker Desktop, then run this file again."
    }
    & docker compose up -d qdrant
    if ($LASTEXITCODE -ne 0) { Fail "Could not start the Qdrant container." }

    for ($i = 0; $i -lt 40; $i++) {
        try {
            $null = Invoke-RestMethod -Uri "http://127.0.0.1:6333/" -TimeoutSec 2
            $qdrantReady = $true
            break
        } catch {
            Start-Sleep -Seconds 2
        }
    }
}
if (-not $qdrantReady) { Fail "Qdrant did not become ready on port 6333." }

Check-Command "ollama"
Write-Host "`n[4/9] Checking Ollama..." -ForegroundColor Yellow
$ollamaReady = $false
try {
    $null = Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/tags" -TimeoutSec 3
    $ollamaReady = $true
} catch {
    $ollamaPath = (Get-Command ollama).Source
    Start-Process -FilePath $ollamaPath -ArgumentList "serve" -WindowStyle Hidden
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Seconds 2
        try {
            $null = Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/tags" -TimeoutSec 3
            $ollamaReady = $true
            break
        } catch {}
    }
}
if (-not $ollamaReady) { Fail "Ollama did not become ready on port 11434." }

$tags = Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/tags"
$modelNames = @($tags.models | ForEach-Object { $_.name })
foreach ($model in @("embeddinggemma", "qwen3.5:4b")) {
    $baseName = $model.Split(":")[0]
    $found = $false
    foreach ($name in $modelNames) {
        if ($name -eq $model -or $name.Split(":")[0] -eq $baseName) { $found = $true }
    }
    if (-not $found) {
        Write-Host "Pulling missing Ollama model: $model" -ForegroundColor Yellow
        & ollama pull $model
        if ($LASTEXITCODE -ne 0) { Fail "Could not pull Ollama model $model." }
    }
}

Write-Host "`n[5/9] Validating the OWASP-only dataset..." -ForegroundColor Yellow
& $Python scripts\validate_dataset.py --input data\processed\chunks_owasp_only.jsonl --output data\processed\dataset_validation_owasp.json --expect-framework owasp-cheatsheets
if ($LASTEXITCODE -ne 0) { Fail "The OWASP-only corpus validation failed. See dataset_validation_owasp.json." }

Write-Host "`n[6/9] Checking the Qdrant index..." -ForegroundColor Yellow
& $Python scripts\build_index.py --verify-only
$verifyCode = $LASTEXITCODE
if ($verifyCode -ne 0) {
    Write-Host "Index missing or out of sync. Building the dedicated OWASP collection..." -ForegroundColor Yellow
    & $Python scripts\build_index.py --prune-stale
    if ($LASTEXITCODE -ne 0) { Fail "Qdrant indexing failed. Review the output above." }
}
& $Python scripts\build_index.py --verify-only
if ($LASTEXITCODE -ne 0) { Fail "The final Qdrant index verification failed." }

Write-Host "`n[7/9] Running automated tests..." -ForegroundColor Yellow
& $Python -m pytest -q
if ($LASTEXITCODE -ne 0) { Fail "Automated tests failed. Review the pytest output above." }

Check-Command "node"
Check-Command "npm"
$nodeMajor = [int]((& node -p "process.versions.node.split('.')[0]").Trim())
if ($nodeMajor -lt 20) { Fail "Node.js 20 or newer is required (Node.js 22 LTS is recommended)." }
if (-not (Test-Path "frontend\node_modules")) {
    Write-Host "`n[8/9] Installing frontend dependencies..." -ForegroundColor Yellow
    Push-Location "frontend"
    & npm install
    $npmCode = $LASTEXITCODE
    Pop-Location
    if ($npmCode -ne 0) { Fail "Frontend dependency installation failed." }
} else {
    Write-Host "`n[8/9] Frontend dependencies already installed." -ForegroundColor Green
}

$apiListener = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
$webListener = Get-NetTCPConnection -LocalPort 3000 -State Listen -ErrorAction SilentlyContinue

# Stop only recognizable GroundProof development servers; never kill an unrelated listener.
$seenProcessIds = @{}
foreach ($listener in (@($apiListener) + @($webListener))) {
    if (-not $listener) { continue }
    $procId = $listener.OwningProcess
    if (-not $procId -or $procId -eq 0) { continue }
    if ($seenProcessIds.ContainsKey([string]$procId)) { continue }
    $seenProcessIds[[string]$procId] = $true
    $processInfo = Get-CimInstance Win32_Process -Filter "ProcessId = $procId" -ErrorAction SilentlyContinue
    $commandLine = [string]$processInfo.CommandLine
    $isGroundProofApi = ($listener.LocalPort -eq 8000 -and $commandLine -match "uvicorn\s+app\.main:app")
    $isGroundProofWeb = ($listener.LocalPort -eq 3000 -and $commandLine -match "next dev|next-server")
    if ($isGroundProofApi -or $isGroundProofWeb) {
        Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue
        Start-Sleep -Seconds 2
    } else {
        Fail "Port $($listener.LocalPort) is occupied by an unrelated process (PID $procId). Close that process and run again."
    }
}

for ($i = 0; $i -lt 10; $i++) {
    $apiStillBusy = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
    $webStillBusy = Get-NetTCPConnection -LocalPort 3000 -State Listen -ErrorAction SilentlyContinue
    if (-not $apiStillBusy -and -not $webStillBusy) { break }
    Start-Sleep -Seconds 1
}
if ($apiStillBusy -or $webStillBusy) {
    Fail "A GroundProof development port did not become free. Close the existing server and retry."
}

Write-Host "`n[9/9] Starting FastAPI and Next.js..." -ForegroundColor Yellow
$apiRunner = Join-Path $Root "scripts\run_api.ps1"
$webRunner = Join-Path $Root "scripts\run_frontend.ps1"
Start-Process -FilePath "powershell.exe" -WorkingDirectory $Root -ArgumentList (
    "-NoExit -ExecutionPolicy Bypass -File `"$apiRunner`""
)
$apiReady = $false
for ($i = 0; $i -lt 45; $i++) {
    Start-Sleep -Seconds 2
    try {
        $health = Invoke-RestMethod -Uri "http://127.0.0.1:8000/health" -TimeoutSec 3
        if ($health.status -eq "ok") { $apiReady = $true; break }
    } catch {}
}
if (-not $apiReady) {
    Write-Host "API did not report healthy within 90 seconds. Inspect the API PowerShell window." -ForegroundColor Red
    Fail "FastAPI startup/health check failed."
}

Start-Process -FilePath "powershell.exe" -WorkingDirectory $Root -ArgumentList (
    "-NoExit -ExecutionPolicy Bypass -File `"$webRunner`""
)
$webReady = $false
for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Seconds 2
    try {
        $null = Invoke-WebRequest -Uri "http://127.0.0.1:3000" -TimeoutSec 3
        $webReady = $true
        break
    } catch {}
}
if (-not $webReady) {
    Write-Warning "The frontend did not respond yet. Inspect the frontend PowerShell window."
}
Start-Process "http://127.0.0.1:3000"

Write-Host ""
Write-Host "==========================================" -ForegroundColor Green
Write-Host " GroundProof is running" -ForegroundColor Green
Write-Host "==========================================" -ForegroundColor Green
Write-Host "Frontend:  http://127.0.0.1:3000"
Write-Host "API docs:  http://127.0.0.1:8000/docs"
Write-Host "Health:    http://127.0.0.1:8000/health"
Write-Host "Collection: groundproof_owasp_hybrid"
Write-Host "Corpus:     OWASP Cheat Sheets only"
Write-Host ""
Write-Host "Keep the API and frontend PowerShell windows open."
Write-Host "Run STOP_GROUNDPROOF.ps1 to stop the API and frontend."

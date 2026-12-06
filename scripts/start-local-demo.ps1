[CmdletBinding()]
param(
    [switch]$EnableSandboxDemo,
    [switch]$EnableKnowledgeDemo,
    [switch]$UseVerifiedGeminiModel,
    [switch]$CheckOnly
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$python = Join-Path $backend '.venv\Scripts\python.exe'
$node = (Get-Command node.exe -ErrorAction SilentlyContinue).Source
$vite = Join-Path $frontend 'node_modules\vite\bin\vite.js'
$stateDirectory = Join-Path $env:LOCALAPPDATA 'AgentX\local-demo'
$statePath = Join-Path $stateDirectory 'processes.json'

function Resolve-Docker {
    $command = Get-Command docker.exe -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
    $candidates = @(
        (Join-Path $env:ProgramFiles 'Docker\Docker\resources\bin\docker.exe'),
        (Join-Path $env:ProgramFiles 'Docker\Docker\resources\docker.exe'),
        (Join-Path $env:ProgramData 'DockerDesktop\version-bin\docker.exe')
    ) | Where-Object { $_ -and (Test-Path -LiteralPath $_ -PathType Leaf) }
    if ($candidates) { return $candidates[0] }
    return $null
}

function Get-ListenerPid {
    param([int]$Port)
    $listeners = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue
    if (-not $listeners) { return $null }
    $ids = @($listeners | Select-Object -ExpandProperty OwningProcess -Unique)
    if ($ids.Count -gt 1) { throw "More than one listener was found on port $Port." }
    return [int]$ids[0]
}

function Get-ProcessRecord {
    param([int]$ProcessId, [string]$Name, [string]$Marker)
    $process = Get-CimInstance Win32_Process -Filter "ProcessId=$ProcessId" -ErrorAction SilentlyContinue
    if (-not $process -or -not $process.ExecutablePath -or -not $process.CommandLine -or
        $process.CommandLine.IndexOf($Marker, [StringComparison]::OrdinalIgnoreCase) -lt 0) {
        return $null
    }
    $started = (Get-Process -Id $ProcessId -ErrorAction Stop).StartTime.ToUniversalTime().ToString('o')
    return [pscustomobject]@{
        name = $Name
        processId = $ProcessId
        startTimeUtc = $started
        executable = $process.ExecutablePath
        marker = $Marker
    }
}

function Test-RecordedProcess {
    param($Record)
    $process = Get-CimInstance Win32_Process -Filter "ProcessId=$($Record.processId)" -ErrorAction SilentlyContinue
    if (-not $process -or -not $process.ExecutablePath -or -not $process.CommandLine) { return $false }
    if (-not [string]::Equals($process.ExecutablePath, [string]$Record.executable, [StringComparison]::OrdinalIgnoreCase)) { return $false }
    if ($process.CommandLine.IndexOf([string]$Record.marker, [StringComparison]::OrdinalIgnoreCase) -lt 0) { return $false }
    $actualStart = (Get-Process -Id ([int]$Record.processId) -ErrorAction Stop).StartTime.ToUniversalTime()
    $expectedStart = [DateTime]::Parse([string]$Record.startTimeUtc).ToUniversalTime()
    return [Math]::Abs(($actualStart - $expectedStart).TotalSeconds) -lt 2
}

function Stop-StartedProcess {
    param($Record)
    if (Test-RecordedProcess $Record) {
        Stop-Process -Id ([int]$Record.processId) -ErrorAction Stop
        Wait-Process -Id ([int]$Record.processId) -Timeout 10 -ErrorAction SilentlyContinue
        if (Test-RecordedProcess $Record) {
            Write-Warning "AgentX $($Record.name) PID $($Record.processId) did not exit; its ownership record was retained."
            return $false
        }
        return $true
    }
    Write-Warning "Preserved PID $($Record.processId): it no longer matches the recorded AgentX process identity."
    return $false
}

function Save-ProcessState {
    param([object[]]$Processes)
    if (-not $Processes.Count) {
        if (Test-Path -LiteralPath $statePath) { Remove-Item -LiteralPath $statePath -ErrorAction Stop }
        return
    }
    New-Item -ItemType Directory -Path $stateDirectory -Force | Out-Null
    $temporary = "$statePath.$PID.tmp"
    @{ processes = @($Processes) } | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $temporary -Encoding UTF8
    Move-Item -LiteralPath $temporary -Destination $statePath -Force
}

function Invoke-ConfigurationPreflight {
    $code = @'
from pathlib import Path
import sys
from dotenv import dotenv_values
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from app.core.config import Settings
from app.core.database import database_connect_args, normalize_database_url

def abort(message):
    print(message)
    raise SystemExit(2)

settings = Settings()
if sys.version_info[:2] != (3, 13):
    abort("ERROR: the backend virtual environment must use Python 3.13.")
if not settings.database_url:
    abort("ERROR: configure AGENTX_LOCAL_TEST_DATABASE_URL through the approved local secret channel.")
try:
    target = make_url(normalize_database_url(settings.database_url))
except Exception:
    abort("ERROR: the isolated local database URL is invalid (value hidden).")
if (target.drivername, target.host, target.port, target.database, target.username, bool(target.query)) != (
    "postgresql+psycopg", "127.0.0.1", 5433, "agentx_test", "agentx_test", False
):
    abort("ERROR: the database URL must target only 127.0.0.1:5433/agentx_test as agentx_test (value hidden).")

if not settings.supabase_url or not settings.supabase_anon_key:
    abort("ERROR: backend/.env needs Supabase URL and publishable/anon key for authenticated use.")
frontend_env = dotenv_values(str(Path("..") / "frontend" / ".env"))
if not frontend_env.get("VITE_SUPABASE_URL") or not frontend_env.get("VITE_SUPABASE_ANON_KEY"):
    abort("ERROR: frontend/.env needs VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY for authenticated use.")
if frontend_env["VITE_SUPABASE_URL"] != settings.supabase_url or frontend_env["VITE_SUPABASE_ANON_KEY"] != settings.supabase_anon_key:
    abort("ERROR: Supabase public configuration in frontend/.env must match backend/.env (values hidden).")

engine = create_engine(
    normalize_database_url(settings.database_url),
    connect_args=database_connect_args(settings.database_url, "test"),
    pool_pre_ping=True,
)
try:
    with engine.connect() as connection:
        database, username = connection.execute(text("SELECT current_database(), current_user")).one()
    if (database, username) != ("agentx_test", "agentx_test"):
        abort("ERROR: Connected PostgreSQL identity did not match the approved isolated database.")
finally:
    engine.dispose()
print("Verified exact isolated PostgreSQL database and user; connection value not displayed.")
print("Verified matching Supabase public configuration; values not displayed.")
print("Gemini generation configuration: " + ("present." if settings.gemini_api_key and settings.gemini_model else "not configured; live AI generation may be unavailable."))
if settings.knowledge_chat_enabled and not (settings.gemini_api_key and settings.gemini_model):
    abort("ERROR: Knowledge demo was requested but Gemini key/model configuration is missing.")
'@
    Push-Location -LiteralPath $backend
    try {
        $code | & $script:python - 2>$null
    } finally {
        Pop-Location
    }
    if ($LASTEXITCODE -ne 0) { throw 'Local configuration preflight failed. See the safe diagnostic above.' }
}

if (-not (Test-Path -LiteralPath (Join-Path $backend '.env') -PathType Leaf)) {
    throw 'Missing backend\.env. Copy backend\.env.example manually and configure the isolated database and matching Supabase public settings; existing files are never overwritten.'
}
if (-not (Test-Path -LiteralPath (Join-Path $frontend '.env') -PathType Leaf)) {
    throw 'Missing frontend\.env. Copy frontend\.env.example manually and configure the matching Supabase public settings; existing files are never overwritten.'
}
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) { throw 'Missing backend\.venv. Run the documented Python setup first.' }
if (-not $node) { throw 'Node.js was not found on PATH. Install the project-supported Node.js runtime and reopen PowerShell.' }
$nodeVersionText = & $node --version
if ($LASTEXITCODE -ne 0 -or $nodeVersionText -notmatch '^v?(\d+)\.(\d+)\.(\d+)') { throw 'Could not verify the installed Node.js version.' }
$nodeMajor = [int]$Matches[1]; $nodeMinor = [int]$Matches[2]
if (-not (($nodeMajor -eq 20 -and $nodeMinor -ge 19) -or ($nodeMajor -ge 22 -and ($nodeMajor -gt 22 -or $nodeMinor -ge 12)))) {
    throw 'Vite requires Node.js 20.19+ or 22.12+; install a supported version and retry.'
}
if (-not (Test-Path -LiteralPath $vite -PathType Leaf)) { throw 'Frontend dependencies are missing. Run npm ci from frontend\.' }

$script:docker = Resolve-Docker
if (-not $script:docker) { throw 'Docker CLI was not found on PATH or in standard Docker Desktop locations. Install/start Docker Desktop; no services were started.' }
& $script:docker info --format '{{.ServerVersion}}' *> $null
if ($LASTEXITCODE -ne 0) { throw 'Docker Engine is unavailable. Start Docker Desktop and retry; no services were started.' }

$containerInfo = & $script:docker inspect --format '{{.State.Running}}|{{.Config.Image}}' agentx-test-db 2>$null
if ($LASTEXITCODE -ne 0 -or -not $containerInfo) {
    throw 'The existing agentx-test-db container was not found. This launcher will not create, replace, or delete a database container.'
}
$containerParts = $containerInfo -split '\|', 2
if ($containerParts.Count -ne 2 -or $containerParts[1] -notlike 'pgvector/pgvector:pg16*') {
    throw 'agentx-test-db does not report the expected PostgreSQL 16 pgvector image; refusing to start services.'
}
$published = & $script:docker port agentx-test-db 5432/tcp 2>$null
$bindings = @($published | Where-Object { $_.Trim() })
if ($LASTEXITCODE -ne 0 -or $bindings.Count -ne 1 -or $bindings[0].Trim() -ne '127.0.0.1:5433') {
    throw 'agentx-test-db must publish only the expected loopback endpoint 127.0.0.1:5433 for this launcher.'
}
if ($containerParts[0] -ne 'true') {
    if ($CheckOnly) { throw 'The existing agentx-test-db container is stopped. CheckOnly will not start it.' }
    Write-Output 'Starting the existing agentx-test-db container (no container or data is created or removed).'
    & $script:docker start agentx-test-db *> $null
    if ($LASTEXITCODE -ne 0) { throw 'Could not start the existing agentx-test-db container.' }
}
$databaseReady = $false
for ($attempt = 0; $attempt -lt 45; $attempt++) {
    if (Test-NetConnection 127.0.0.1 -Port 5433 -InformationLevel Quiet -WarningAction SilentlyContinue) {
        $databaseReady = $true
        break
    }
    Start-Sleep -Seconds 1
}
if (-not $databaseReady) { throw 'The isolated database did not open 127.0.0.1:5433 within 45 seconds.' }

$environmentNames = @(
    'APP_ENV', 'AGENTX_ISOLATED_POSTGRES_TESTS', 'DATABASE_URL', 'SUPABASE_URL',
    'AGENTX_LOCAL_TEST_DATABASE_URL',
    'SUPABASE_ANON_KEY', 'SUPABASE_SERVICE_ROLE_KEY', 'GEMINI_API_KEY', 'GEMINI_MODEL',
    'TAVILY_API_KEY', 'RESEND_API_KEY', 'VITE_SUPABASE_URL', 'VITE_SUPABASE_ANON_KEY',
    'VITE_API_BASE_URL', 'SANDBOX_WORKFLOWS_ENABLED', 'AGENT_REQUIRE_APPROVAL',
    'DOCUMENT_DELETION_ENABLED', 'KNOWLEDGE_CHAT_ENABLED', 'KNOWLEDGE_SEMANTIC_REVIEW_ENABLED',
    'TAVILY_RESEARCH_ENABLED', 'TAVILY_USER_SEARCH_ENABLED', 'RESEND_STATUS_ENABLED',
    'HUBSPOT_LOOKUP_ENABLED', 'CORS_ORIGINS'
)
$savedEnvironment = @{}
foreach ($name in $environmentNames) { $savedEnvironment[$name] = [Environment]::GetEnvironmentVariable($name, 'Process') }

$startedThisRun = [System.Collections.Generic.List[object]]::new()
$records = [System.Collections.Generic.List[object]]::new()
if (Test-Path -LiteralPath $statePath) {
    try {
        $oldState = Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json
        foreach ($record in @($oldState.processes)) {
            if ($record -and (Test-RecordedProcess $record)) { $records.Add($record) }
        }
    } catch {
        throw "The local process ownership file is unreadable: $statePath. Inspect it before retrying; no process was stopped."
    }
}

try {
    if (-not $env:AGENTX_LOCAL_TEST_DATABASE_URL) {
        $secureUrl = Read-Host 'Enter the guarded local agentx_test connection URL (input hidden)' -AsSecureString
        $securePointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureUrl)
        try {
            $localDatabaseUrl = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($securePointer)
            if (-not $localDatabaseUrl) { throw 'No local database URL was provided.' }
            [Environment]::SetEnvironmentVariable('AGENTX_LOCAL_TEST_DATABASE_URL', $localDatabaseUrl, 'Process')
        } finally {
            [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($securePointer)
            $secureUrl.Dispose()
            $localDatabaseUrl = $null
        }
    }
    foreach ($name in @('DATABASE_URL', 'SUPABASE_URL', 'SUPABASE_ANON_KEY', 'SUPABASE_SERVICE_ROLE_KEY', 'GEMINI_API_KEY', 'GEMINI_MODEL', 'TAVILY_API_KEY', 'RESEND_API_KEY', 'VITE_SUPABASE_URL', 'VITE_SUPABASE_ANON_KEY')) {
        [Environment]::SetEnvironmentVariable($name, $null, 'Process')
    }
    $env:DATABASE_URL = $env:AGENTX_LOCAL_TEST_DATABASE_URL
    $env:APP_ENV = 'test'
    $env:AGENTX_ISOLATED_POSTGRES_TESTS = '1'
    $env:CORS_ORIGINS = 'http://127.0.0.1:5173'
    $env:SANDBOX_WORKFLOWS_ENABLED = if ($EnableSandboxDemo) { 'true' } else { 'false' }
    $env:AGENT_REQUIRE_APPROVAL = 'true'
    $env:DOCUMENT_DELETION_ENABLED = 'false'
    $env:KNOWLEDGE_CHAT_ENABLED = if ($EnableKnowledgeDemo) { 'true' } else { 'false' }
    $env:KNOWLEDGE_SEMANTIC_REVIEW_ENABLED = if ($EnableKnowledgeDemo) { 'true' } else { 'false' }
    $env:TAVILY_RESEARCH_ENABLED = 'false'
    $env:TAVILY_USER_SEARCH_ENABLED = 'false'
    $env:RESEND_STATUS_ENABLED = 'false'
    $env:HUBSPOT_LOOKUP_ENABLED = 'false'
    $env:VITE_API_BASE_URL = 'http://localhost:8001/api/v1'
    if ($UseVerifiedGeminiModel) { $env:GEMINI_MODEL = 'gemini-flash-lite-latest' }

    Invoke-ConfigurationPreflight
    if ($EnableKnowledgeDemo -and -not $UseVerifiedGeminiModel) {
        Write-Warning 'Knowledge demo is process-enabled. The configured model from backend\.env will be used; use -UseVerifiedGeminiModel only if that previously verified model is desired.'
    }
    if ($CheckOnly) {
        Write-Output 'Preflight passed. No backend, frontend, or worker process was started.'
        return
    }

    $backendPid = Get-ListenerPid 8001
    if ($backendPid) {
        $owned = @($records | Where-Object { $_.name -eq 'backend' -and [int]$_.processId -eq $backendPid })
        if ($owned.Count -ne 1) {
            throw 'Port 8001 is occupied by a service not owned by this launcher. It was left untouched to avoid reusing unknown process settings or starting a duplicate.'
        }
        foreach ($setting in @('sandboxDemo', 'knowledgeDemo', 'verifiedGeminiModel')) {
            if (-not ($owned[0].PSObject.Properties.Name -contains $setting)) {
                throw 'The launcher-owned backend predates process-setting tracking. Run stop-local-demo.ps1 before restarting with the current launcher.'
            }
        }
        if ([bool]$owned[0].sandboxDemo -ne [bool]$EnableSandboxDemo -or
            [bool]$owned[0].knowledgeDemo -ne [bool]$EnableKnowledgeDemo -or
            [bool]$owned[0].verifiedGeminiModel -ne [bool]$UseVerifiedGeminiModel) {
            throw 'Requested process-only demo settings differ from the running backend. Run stop-local-demo.ps1, then start again with the desired switches.'
        }
        $health = Invoke-RestMethod -Uri 'http://127.0.0.1:8001/api/v1/health' -TimeoutSec 4
        $database = Invoke-RestMethod -Uri 'http://127.0.0.1:8001/api/v1/health/database' -TimeoutSec 6
        if ($health.status -ne 'healthy' -or $health.environment -ne 'test' -or $database.status -ne 'connected') {
            throw 'The launcher-owned backend failed its isolated-test health check. It was left untouched.'
        }
        Write-Output 'Reusing the healthy isolated AgentX backend recorded by this launcher.'
    } else {
        $backendLogDirectory = Join-Path $stateDirectory 'logs'
        New-Item -ItemType Directory -Path $backendLogDirectory -Force | Out-Null
        $backendMarker = '-m uvicorn app.main:app --host 127.0.0.1 --port 8001'
        $process = Start-Process -FilePath $python -ArgumentList @(
            '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8001',
            '--log-level', 'warning', '--no-access-log'
        ) -WorkingDirectory $backend -WindowStyle Hidden -PassThru `
            -RedirectStandardOutput (Join-Path $backendLogDirectory 'backend.out.log') `
            -RedirectStandardError (Join-Path $backendLogDirectory 'backend.err.log')
        $record = $null
        for ($i = 0; $i -lt 10 -and -not $record; $i++) {
            Start-Sleep -Milliseconds 100
            $record = Get-ProcessRecord -ProcessId $process.Id -Name 'backend' -Marker $backendMarker
        }
        if (-not $record) { throw 'Backend process identity could not be verified; refusing to track or stop an unknown process.' }
        $record | Add-Member -NotePropertyName sandboxDemo -NotePropertyValue ([bool]$EnableSandboxDemo)
        $record | Add-Member -NotePropertyName knowledgeDemo -NotePropertyValue ([bool]$EnableKnowledgeDemo)
        $record | Add-Member -NotePropertyName verifiedGeminiModel -NotePropertyValue ([bool]$UseVerifiedGeminiModel)
        $records.Add($record); $startedThisRun.Add($record)
    }

    $backendReady = $false
    for ($attempt = 0; $attempt -lt 60; $attempt++) {
        try {
            $health = Invoke-RestMethod -Uri 'http://127.0.0.1:8001/api/v1/health' -TimeoutSec 3
            $database = Invoke-RestMethod -Uri 'http://127.0.0.1:8001/api/v1/health/database' -TimeoutSec 5
            if ($health.status -eq 'healthy' -and $health.environment -eq 'test' -and $database.status -eq 'connected') {
                $backendReady = $true
                break
            }
        } catch { }
        Start-Sleep -Seconds 1
    }
    if (-not $backendReady) { throw 'Backend liveness/database checks did not pass within 60 seconds. See local logs; no worker was started.' }

    $frontendPid = Get-ListenerPid 5173
    if ($frontendPid) {
        $owned = @($records | Where-Object { $_.name -eq 'frontend' -and [int]$_.processId -eq $frontendPid })
        if ($owned.Count -ne 1) {
            throw 'Port 5173 is occupied by a service not owned by this launcher. It was left untouched to avoid reusing unknown frontend settings or starting a duplicate.'
        }
        $page = Invoke-WebRequest -Uri 'http://127.0.0.1:5173/' -TimeoutSec 5
        if ($page.StatusCode -ne 200 -or $page.Content -notmatch '<title>AgentX</title>' -or $page.Content -notmatch '/src/main\.jsx') {
            throw 'The launcher-owned frontend failed its AgentX response check. It was left untouched.'
        }
        Write-Output 'Reusing the AgentX Vite frontend recorded by this launcher.'
    } else {
        $frontendLogDirectory = Join-Path $stateDirectory 'logs'
        New-Item -ItemType Directory -Path $frontendLogDirectory -Force | Out-Null
        $viteMarker = 'node_modules\vite\bin\vite.js --host 127.0.0.1 --port 5173'
        $viteArguments = '"' + $vite + '" --host 127.0.0.1 --port 5173 --strictPort'
        $process = Start-Process -FilePath $node -ArgumentList $viteArguments -WorkingDirectory $frontend `
            -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $frontendLogDirectory 'frontend.out.log') `
            -RedirectStandardError (Join-Path $frontendLogDirectory 'frontend.err.log')
        $record = $null
        for ($i = 0; $i -lt 10 -and -not $record; $i++) {
            Start-Sleep -Milliseconds 100
            $record = Get-ProcessRecord -ProcessId $process.Id -Name 'frontend' -Marker $viteMarker
        }
        if (-not $record) { throw 'Frontend process identity could not be verified; refusing to track or stop an unknown process.' }
        $records.Add($record); $startedThisRun.Add($record)
    }

    $frontendReady = $false
    for ($attempt = 0; $attempt -lt 60; $attempt++) {
        try {
            $page = Invoke-WebRequest -Uri 'http://127.0.0.1:5173/' -TimeoutSec 4
            if ($page.StatusCode -eq 200 -and $page.Content -match '<title>AgentX</title>') {
                $frontendReady = $true
                break
            }
        } catch { }
        Start-Sleep -Seconds 1
    }
    if (-not $frontendReady) { throw 'Frontend did not serve AgentX within 60 seconds. See local logs; no worker was started.' }

    Save-ProcessState -Processes @($records)
    Write-Output ''
    Write-Output 'AgentX local demo is ready.'
    Write-Output 'Frontend: http://127.0.0.1:5173'
    Write-Output 'Backend API: http://127.0.0.1:8001/api/v1/health'
    Write-Output 'API documentation: http://127.0.0.1:8001/docs'
    Write-Output 'Database: exact guarded agentx-test-db identity verified.'
    Write-Output 'Continuous worker: NOT started. Historical queue work will not be claimed automatically.'
    if ($EnableSandboxDemo) { Write-Output 'Sandbox proposals enabled for this backend process; human approval remains mandatory. Run only a workflow-scoped one-shot worker after reviewing the exact approved item.' }
    else { Write-Output 'Sandbox workflows remain disabled. Use -EnableSandboxDemo only for a controlled isolated demonstration.' }
    if ($EnableKnowledgeDemo) { Write-Output 'Knowledge chat and semantic review are enabled for this backend process only.' }
    else { Write-Output 'Knowledge chat, deletion, and provider-read gates remain disabled for this process.' }
    Write-Output "Local logs: $stateDirectory\logs"
} catch {
    $cleanupRecords = $startedThisRun.ToArray()
    [array]::Reverse($cleanupRecords)
    foreach ($record in $cleanupRecords) {
        $stopped = $false
        try { $stopped = Stop-StartedProcess $record } catch { Write-Warning "Could not stop the process this script started: $($_.Exception.Message)" }
        if ($stopped) { $records.Remove($record) | Out-Null }
    }
    Save-ProcessState -Processes @($records)
    throw
} finally {
    foreach ($name in $environmentNames) {
        [Environment]::SetEnvironmentVariable($name, $savedEnvironment[$name], 'Process')
    }
}

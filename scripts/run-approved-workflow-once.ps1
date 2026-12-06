[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^[0-9a-fA-F]{8}-([0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}$')]
    [string]$WorkflowId
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$backend = Join-Path (Split-Path -Parent $PSScriptRoot) 'backend'
$python = Join-Path $backend '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) { throw 'Missing backend\.venv; no workflow was run.' }

$variables = @(
    'APP_ENV', 'AGENTX_ISOLATED_POSTGRES_TESTS', 'AGENTX_LOCAL_TEST_DATABASE_URL',
    'DATABASE_URL', 'SANDBOX_WORKFLOWS_ENABLED', 'AGENT_REQUIRE_APPROVAL',
    'DOCUMENT_DELETION_ENABLED', 'KNOWLEDGE_CHAT_ENABLED',
    'KNOWLEDGE_SEMANTIC_REVIEW_ENABLED', 'TAVILY_RESEARCH_ENABLED',
    'TAVILY_USER_SEARCH_ENABLED', 'RESEND_STATUS_ENABLED', 'HUBSPOT_LOOKUP_ENABLED'
)
$saved = @{}
foreach ($name in $variables) { $saved[$name] = [Environment]::GetEnvironmentVariable($name, 'Process') }

try {
    if (-not $env:AGENTX_LOCAL_TEST_DATABASE_URL) {
        $secureUrl = Read-Host 'Enter the guarded local agentx_test connection URL (input hidden)' -AsSecureString
        $securePointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureUrl)
        try {
            $localDatabaseUrl = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($securePointer)
            if (-not $localDatabaseUrl) { throw 'No local database URL was provided; no workflow was run.' }
            [Environment]::SetEnvironmentVariable('AGENTX_LOCAL_TEST_DATABASE_URL', $localDatabaseUrl, 'Process')
        } finally {
            [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($securePointer)
            $secureUrl.Dispose()
            $localDatabaseUrl = $null
        }
    }

    $env:APP_ENV = 'test'
    $env:AGENTX_ISOLATED_POSTGRES_TESTS = '1'
    $env:DATABASE_URL = $env:AGENTX_LOCAL_TEST_DATABASE_URL
    $env:SANDBOX_WORKFLOWS_ENABLED = 'true'
    $env:AGENT_REQUIRE_APPROVAL = 'true'
    $env:DOCUMENT_DELETION_ENABLED = 'false'
    $env:KNOWLEDGE_CHAT_ENABLED = 'false'
    $env:KNOWLEDGE_SEMANTIC_REVIEW_ENABLED = 'false'
    $env:TAVILY_RESEARCH_ENABLED = 'false'
    $env:TAVILY_USER_SEARCH_ENABLED = 'false'
    $env:RESEND_STATUS_ENABLED = 'false'
    $env:HUBSPOT_LOOKUP_ENABLED = 'false'

    $preflight = @'
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from app.core.config import Settings
from app.core.database import database_connect_args, normalize_database_url

settings = Settings()
try:
    target = make_url(normalize_database_url(settings.database_url)) if settings.database_url else None
except Exception:
    target = None
if target is None or (target.drivername, target.host, target.port, target.database, target.username, bool(target.query)) != (
    "postgresql+psycopg", "127.0.0.1", 5433, "agentx_test", "agentx_test", False
):
    raise SystemExit("Refusing to run: database target is not the approved isolated local test database (value hidden).")
engine = create_engine(normalize_database_url(settings.database_url), connect_args=database_connect_args(settings.database_url, "test"))
try:
    with engine.connect() as connection:
        identity = connection.execute(text("SELECT current_database(), current_user")).one()
    if identity != ("agentx_test", "agentx_test"):
        raise SystemExit("Refusing to run: PostgreSQL identity differs from the approved test target.")
finally:
    engine.dispose()
print("Verified exact isolated database identity; value not displayed.")
'@
    Push-Location -LiteralPath $backend
    try {
        $preflight | & $python - 2>$null
        if ($LASTEXITCODE -ne 0) { throw 'Database verification failed; no workflow was run.' }

        $canonicalId = ([Guid]::Parse($WorkflowId)).ToString('D')
        $confirmation = Read-Host "Type EXECUTE to run only approved workflow $canonicalId once against agentx_test"
        if ($confirmation -cne 'EXECUTE') { throw 'Confirmation not given; no workflow was run.' }

        & $python -B -m scripts.sandbox_worker --once --workflow-id $canonicalId
        if ($LASTEXITCODE -ne 0) { throw 'Scoped worker run failed. Inspect sanitized backend diagnostics; do not retry an uncertain outcome.' }
        Write-Output 'Scoped one-shot worker command completed. Verify the persisted business outcome in the application; command completion alone is not proof of success.'
    } finally {
        Pop-Location
    }
} finally {
    foreach ($name in $variables) {
        [Environment]::SetEnvironmentVariable($name, $saved[$name], 'Process')
    }
}

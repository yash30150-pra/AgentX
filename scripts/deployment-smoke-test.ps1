# Builds isolated images and uses a fresh project-owned network and data volume.
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$project = 'agentxsmoke' + [guid]::NewGuid().ToString('N')
$savedRun = $env:SMOKE_RUN
$savedPassword = $env:SMOKE_PASSWORD
$env:SMOKE_RUN = $project
$env:SMOKE_PASSWORD = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
$file = Join-Path (Split-Path $PSScriptRoot -Parent) 'compose.smoke.yaml'
$emptyEnv = Join-Path $PSScriptRoot 'smoke.env'
function Invoke-SmokeCompose {
    & docker compose --env-file $emptyEnv --project-name $project --file $file @args
    if ($LASTEXITCODE -ne 0) { throw 'Disposable Compose command failed.' }
}
$started = $false
try {
    Invoke-SmokeCompose config --quiet
    $started = $true
    Invoke-SmokeCompose build backend frontend worker
    Invoke-SmokeCompose up -d --wait smoke-db
    Invoke-SmokeCompose run --rm --no-deps backend python -m scripts.deployment_smoke init
    Invoke-SmokeCompose run --rm --no-deps backend python -m scripts.deployment_smoke status
    Invoke-SmokeCompose up -d backend frontend
    # Exercise nginx and the database-backed route over the private network.
    $probe = @'
import time, urllib.request, urllib.error, re
for attempt in range(30):
    try:
        with urllib.request.urlopen('http://frontend:8080/',timeout=3) as response:
            if response.headers.get('X-Frame-Options') != 'DENY' or response.headers.get('X-Content-Type-Options') != 'nosniff' or response.headers.get('Referrer-Policy') != 'no-referrer':
                raise ValueError('Missing security headers')
            html=response.read(1048576).decode('utf-8')
        assets=re.findall(r'(?:src|href)="(/assets/[^"]+)"',html)
        if not assets: raise ValueError('Missing compiled assets')
        for asset in assets:
            with urllib.request.urlopen('http://frontend:8080'+asset,timeout=4) as response:
                if response.status != 200 or response.headers.get('Content-Type','').startswith('text/html'):
                    raise ValueError('Static asset routing failed')
        import json
        with urllib.request.urlopen('http://frontend:8080/api/v1/health/database',timeout=4) as response:
            if json.load(response)['status'] != 'connected':
                raise ValueError('Database check failed')
        try:
            urllib.request.urlopen('http://frontend:8080/api/v1/agent/tasks',timeout=4)
            raise ValueError('Unauthenticated task access was permitted')
        except urllib.error.HTTPError as error:
            if error.code != 401: raise ValueError('Unexpected authentication status')
        break
    except OSError:
        if attempt == 29: raise
        time.sleep(1)
'@
    $probe | docker compose --env-file $emptyEnv -p $project -f $file exec -T backend python -
    if ($LASTEXITCODE -ne 0) { throw 'Health probe failed.' }
    Invoke-SmokeCompose exec -T backend python -m scripts.deployment_smoke seed
    Invoke-SmokeCompose restart backend
    Invoke-SmokeCompose up -d worker
    Invoke-SmokeCompose exec -T backend python -m scripts.deployment_smoke verify
    # Crash the worker child. Its supervising shell exits with the child's status.
    $worker = Invoke-SmokeCompose ps -q worker
    if ($worker -notmatch '^[a-f0-9]{12,64}$') { throw 'Missing smoke worker.' }
    $before = docker inspect --format '{{.RestartCount}}' $worker
    docker exec $worker python -c "import os,signal; os.kill(int(open('/tmp/agentx-worker.pid').read()),signal.SIGKILL)"
    if ($LASTEXITCODE -ne 0) { throw 'Could not interrupt smoke worker.' }
    $restarted = $false
    for ($i=0; $i -lt 30; $i++) {
        Start-Sleep -Seconds 1
        $state = docker inspect --format '{{.State.Running}} {{.RestartCount}}' $worker
        if ($state -match '^true (\d+)$' -and [int]$Matches[1] -gt [int]$before) { $restarted=$true; break }
    }
    if (-not $restarted) { throw 'Worker supervision check failed.' }
    Invoke-SmokeCompose exec -T backend python -m scripts.deployment_smoke verify
    Invoke-SmokeCompose exec -T backend python -m scripts.deployment_smoke seed-after-restart
    Invoke-SmokeCompose exec -T backend python -m scripts.deployment_smoke verify-after-restart
    $readinessProbe = @'
import json,time,urllib.request,urllib.error
for attempt in range(30):
    try:
        with urllib.request.urlopen('http://frontend:8080/api/v1/health/readiness',timeout=4) as response:
            data=json.load(response)
        if data['status']!='ready' or data['checkpoints']!='compatible' or data['worker_connection']!='connection_observed':
            raise ValueError('Readiness evidence did not match')
        print('PASS: dependency readiness and worker connection presence (not responsiveness).')
        break
    except urllib.error.HTTPError:
        if attempt==29:raise
        time.sleep(1)
'@
    $readinessProbe | docker compose --env-file $emptyEnv -p $project -f $file exec -T backend python -
    if ($LASTEXITCODE -ne 0) { throw 'Readiness verification failed.' }
    Write-Output 'PASS: TLS database, migrations, checkpoints, proxy, approval, worker restart and persisted outcome.'
} finally {
    try { if ($started) { Invoke-SmokeCompose down --volumes --rmi local } }
    finally { $env:SMOKE_RUN=$savedRun; $env:SMOKE_PASSWORD=$savedPassword }
}

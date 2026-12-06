$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$statePath = Join-Path $env:LOCALAPPDATA 'AgentX\local-demo\processes.json'
if (-not (Test-Path -LiteralPath $statePath)) {
    Write-Output 'No AgentX processes owned by the local demo launcher are recorded.'
    Write-Output 'No database container or pre-existing service was stopped.'
    return
}

try {
    $state = Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json
} catch {
    throw "Cannot read launcher ownership state at $statePath. No processes were stopped."
}

$remaining = [System.Collections.Generic.List[object]]::new()
foreach ($record in @($state.processes)) {
    if (-not $record) { continue }
    $process = Get-CimInstance Win32_Process -Filter "ProcessId=$($record.processId)" -ErrorAction SilentlyContinue
    $matches = $false
    if ($process -and $process.ExecutablePath -and $process.CommandLine) {
        $matches = [string]::Equals($process.ExecutablePath, [string]$record.executable, [StringComparison]::OrdinalIgnoreCase) -and
            $process.CommandLine.IndexOf([string]$record.marker, [StringComparison]::OrdinalIgnoreCase) -ge 0
        if ($matches) {
            $actualStart = (Get-Process -Id ([int]$record.processId) -ErrorAction Stop).StartTime.ToUniversalTime()
            $expectedStart = [DateTime]::Parse([string]$record.startTimeUtc).ToUniversalTime()
            $matches = [Math]::Abs(($actualStart - $expectedStart).TotalSeconds) -lt 2
        }
    }
    if ($matches) {
        Stop-Process -Id ([int]$record.processId) -ErrorAction Stop
        Wait-Process -Id ([int]$record.processId) -Timeout 10 -ErrorAction SilentlyContinue
        if (Get-Process -Id ([int]$record.processId) -ErrorAction SilentlyContinue) {
            Write-Warning "PID $($record.processId) still exists after the stop request; its ownership record was retained for safe review."
            $remaining.Add($record)
            continue
        }
        Write-Output "Stopped AgentX $($record.name) PID $($record.processId), started by the launcher."
    } else {
        Write-Warning "Preserved PID $($record.processId): process identity no longer matches the launcher's record."
        $remaining.Add($record)
    }
}

if ($remaining.Count) {
    @{ processes = @($remaining) } | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $statePath -Encoding UTF8
} else {
    Remove-Item -LiteralPath $statePath -ErrorAction Stop
}
Write-Output 'The agentx-test-db container and services not started by the launcher were left untouched.'

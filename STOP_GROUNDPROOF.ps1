#requires -Version 5.1
[CmdletBinding()]
param([switch]$StopQdrant)

$ports = @(8000, 3000)
foreach ($port in $ports) {
    $connections = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    foreach ($connection in $connections) {
        $procId = $connection.OwningProcess
        if ($procId -and $procId -ne 0) {
            try {
                Stop-Process -Id $procId -Force -ErrorAction Stop
                Write-Host "Stopped process $procId listening on port $port."
            } catch {
                Write-Warning "Could not stop process $procId on port $port: $($_.Exception.Message)"
            }
        }
    }
}
if ($StopQdrant) {
    docker compose stop qdrant
    Write-Host "Qdrant stopped. Its Docker volume/data was preserved."
}
Write-Host "GroundProof API/frontend stop command completed."

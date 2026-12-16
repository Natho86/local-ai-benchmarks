[CmdletBinding()]
param(
    [string]$Inventory = "$PSScriptRoot/../private-evaluators/01b/reference/inventory.ps1"
)
$ErrorActionPreference = 'Stop'
$target = (Resolve-Path $Inventory).Path
$temporary = Join-Path ([System.IO.Path]::GetTempPath()) ("ai-bench-" + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory $temporary | Out-Null
try {
    foreach ($engine in 'powershell.exe', 'pwsh.exe') {
        $exe = (Get-Command $engine -ErrorAction Stop).Source
        $file = Join-Path $temporary "$engine.json"
        & $exe -NoProfile -NonInteractive -File $target -Format Json -Output $file
        if ($LASTEXITCODE -ne 0) { throw "$engine failed with exit code $LASTEXITCODE" }
        $inventory = Get-Content -Raw $file | ConvertFrom-Json
        foreach ($field in 'hostname','os','cpu','memory','disks','software','services','ports') {
            if ($field -notin $inventory.PSObject.Properties.Name) { throw "$engine omitted $field" }
        }
        if ($inventory.hostname -ne [Environment]::MachineName -or -not $inventory.os -or -not $inventory.cpu) {
            throw "$engine did not report the local hostname, OS and CPU"
        }
        Write-Output "$engine native inventory passed"
    }
} finally {
    Remove-Item -LiteralPath $temporary -Recurse -Force
}

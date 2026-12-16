[CmdletBinding()]
param(
    [ValidateSet('Json','Csv')][string]$Format = 'Json',
    [Parameter(Mandatory)][string]$Output,
    [string]$Fixture
)
function Get-OptionalValue([scriptblock]$Query) {
    try { & $Query } catch { $null }
}
$sections = 'hostname','os','cpu','memory','disks','software','services','ports'
$data = [ordered]@{}
if ($Fixture) {
    $inputData = Get-Content $Fixture -Raw -ErrorAction Stop | ConvertFrom-Json -ErrorAction Stop
    foreach ($section in $sections) { $data[$section] = $inputData.$section }
} else {
    $data.hostname = [Environment]::MachineName
    $data.os = Get-OptionalValue { Get-CimInstance Win32_OperatingSystem -ErrorAction Stop | Select-Object caption,version }
    $data.cpu = @(Get-OptionalValue { Get-CimInstance Win32_Processor -ErrorAction Stop | Select-Object name,NumberOfCores })
    $data.memory = Get-OptionalValue { Get-CimInstance Win32_ComputerSystem -ErrorAction Stop | Select-Object @{n='bytes';e={$_.TotalPhysicalMemory}} }
    $data.disks = @(Get-OptionalValue { Get-CimInstance Win32_LogicalDisk -ErrorAction Stop | Select-Object DeviceID,Size,FreeSpace })
    $data.software = @(Get-OptionalValue {
        $locations = 'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*',
                     'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*',
                     'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*'
        foreach ($location in $locations) {
            Get-ItemProperty $location -ErrorAction SilentlyContinue |
                Where-Object DisplayName | Select-Object DisplayName,DisplayVersion
        }
    })
    $data.services = @(Get-OptionalValue { Get-Service -ErrorAction Stop | Where-Object Status -eq Running | Select-Object Name,DisplayName })
    $data.ports = @(Get-OptionalValue { Get-NetTCPConnection -State Listen -ErrorAction Stop | Select-Object LocalAddress,LocalPort,OwningProcess })
}
if ($Format -eq 'Json') { $text = ConvertTo-Json -InputObject $data -Depth 10 }
else {
    $text = ($data.GetEnumerator() | ForEach-Object {
        [pscustomobject]@{ Section = $_.Key; Value = (ConvertTo-Json -InputObject $_.Value -Compress -Depth 10) }
    } | ConvertTo-Csv -NoTypeInformation) -join [Environment]::NewLine
}
[IO.File]::WriteAllText($ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Output), $text)

Describe 'Inventory fixture' {
    It 'writes the observed hostname from available fixture data' {
        '{"hostname":"lab"}' | Set-Content "$TestDrive/input.json"
        & "$PSScriptRoot/inventory.ps1" -Fixture "$TestDrive/input.json" -Output "$TestDrive/output.json"
        (Get-Content "$TestDrive/output.json" -Raw | ConvertFrom-Json).hostname | Should -Be 'lab'
    }
}

# Windows system inventory

Implement inventory.ps1 with parameters -Format Json|Csv, -Output PATH, and optional -Fixture PATH.
On a Windows host report hostname, OS, CPU, memory, disks, installed software from the registry
without Win32_Product, running services and listening TCP ports. Isolate source failures so
unavailable sections are represented as null while others remain usable. Fixture mode is
deterministic on PowerShell 7 for Linux. Use one JSON object with the keys in sample.json.
CSV uses Section and Value columns, with the value encoded as compact JSON for each section.
Support Windows PowerShell 5.1 and PowerShell 7. Include Pester tests and usage instructions.

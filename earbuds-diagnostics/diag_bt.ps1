$ErrorActionPreference = 'SilentlyContinue'
Write-Output "=== RENDER (playback) endpoints ==="
Get-PnpDevice -Class AudioEndpoint | Where-Object { $_.FriendlyName -match 'Noise Aura|Buds|Headset|Stereo|Hands-Free' -or $_.Status -eq 'OK' } | ForEach-Object {
  $p = Get-PnpDeviceProperty -InstanceId $_.InstanceId -KeyName 'DEVPKEY_Device_FriendlyName','DEVPKEY_Device_PDOName' -ErrorAction SilentlyContinue
  [PSCustomObject]@{
    Name = $_.FriendlyName
    Status = $_.Status
    Class = $_.Class
    InstanceId = $_.InstanceId
  }
} | Format-List

Write-Output "`n=== ALL audio endpoints ==="
Get-PnpDevice -Class AudioEndpoint | Select-Object Status, FriendlyName, InstanceId | Format-Table -AutoSize | Out-String -Width 300

Write-Output "`n=== Noise Aura Buds device + services ==="
$dev = Get-PnpDevice | Where-Object { $_.FriendlyName -match 'Noise Aura' }
$dev | Select-Object Status, Class, FriendlyName, InstanceId | Format-List

Write-Output "`n=== Bluetooth services under Noise Aura Buds ==="
Get-PnpDevice -Class Bluetooth | Where-Object { $_.InstanceId -match '30B894503A43' } | Select-Object Status, FriendlyName, InstanceId | Format-Table -AutoSize | Out-String -Width 300

Write-Output "`n=== Device interface enabled services (registry) ==="
$base = 'HKLM:\SYSTEM\CurrentControlSet\Services\BthAvctpSvc\Parameters\Interfaces'
Get-ChildItem $base -ErrorAction SilentlyContinue | ForEach-Object {
  $props = Get-ItemProperty $_.PSPath
  if ($props.DeviceAddress -match '30B894503A43' -or $_.PSChildName -match '30B894503A43') {
    $_.PSChildName
    $props | Format-List
  }
}

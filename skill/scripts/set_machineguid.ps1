# set_machineguid.ps1 — 把 Windows 注册表里的 MachineGuid 换成新值（需管理员）
# 用法:
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\set_machineguid.ps1
#   powershell ... -File .\set_machineguid.ps1 -Value 11111111-2222-3333-4444-555555555555
param([string]$Value = '')
$k = 'HKLM:\SOFTWARE\Microsoft\Cryptography'
$old = (Get-ItemProperty $k).MachineGuid
if (-not $Value) { $Value = [guid]::NewGuid().ToString() }
Set-ItemProperty -Path $k -Name MachineGuid -Value $Value
$now = (Get-ItemProperty $k).MachineGuid
Write-Host "MachineGuid: $old -> $now"
# 备注: MachineGuid 是读注册表时即时生效的，不需要重启；但某些程序缓存了旧值，重启最稳。

# verify_hwid.ps1 — 在 Windows guest 里运行，打印"机器码"相关字段（轮换前后对比用）
# 用法: powershell -NoProfile -ExecutionPolicy Bypass -File .\verify_hwid.ps1
$ErrorActionPreference = 'SilentlyContinue'
$out = New-Object System.Collections.Generic.List[string]
$out.Add("HWID verify " + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'))

$csp = Get-CimInstance Win32_ComputerSystemProduct
$out.Add("UUID            = " + $csp.UUID)
$out.Add("SystemName      = " + $csp.Name)
$bios = Get-CimInstance Win32_BIOS
$out.Add("BIOS Serial     = " + $bios.SerialNumber)
$out.Add("BIOS Version    = " + $bios.SMBIOSBIOSVersion)
$bb = Get-CimInstance Win32_BaseBoard
$out.Add("BaseBoard SN    = " + $bb.SerialNumber)
$out.Add("BaseBoard Prod  = " + $bb.Product)
$out.Add("Chassis SN      = " + ((Get-CimInstance Win32_SystemEnclosure).SerialNumber -join ','))
$out.Add("CPU             = " + ((Get-CimInstance Win32_Processor | ForEach-Object { $_.Name + ' | ProcessorId=' + $_.ProcessorId + ' | Serial=' + $_.SerialNumber }) -join ' ; '))
$out.Add("Disk SN         = " + ((Get-CimInstance Win32_DiskDrive | ForEach-Object { $_.Model + ' | ' + $_.SerialNumber }) -join ' ; '))
$out.Add("RAM             = " + ((Get-CimInstance Win32_PhysicalMemory | ForEach-Object { $_.DeviceLocator + ' | ' + $_.PartNumber + ' | ' + $_.SerialNumber }) -join ' ; '))
$out.Add("MAC             = " + ((Get-NetAdapter | ForEach-Object { $_.Name + ' ' + $_.MacAddress }) -join ' ; '))
$out.Add("MachineGuid     = " + (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Cryptography').MachineGuid)
$out.Add("VolumeSerial    = " + ((Get-CimInstance Win32_LogicalDisk | ForEach-Object { $_.DeviceID + ' ' + $_.VolumeSerialNumber }) -join ' ; '))
try { $out.Add("SecureBoot      = " + (Confirm-SecureBootUEFI -ErrorAction Stop)) } catch { $out.Add("SecureBoot      = n/a (" + $_.Exception.Message + ")") }
try { $out.Add("GPU             = " + ((& nvidia-smi -L 2>$null) -join ' ;; ')) } catch { }

$out | ForEach-Object { Write-Host $_ }
$out | Out-File -Encoding UTF8 "$env:SystemDrive\verify_hwid.out"

---
name: kvm-vm-hwid-rotate
description: Use when the user wants to change a KVM/QEMU Windows VM's "machine code" / hardware fingerprint (SMBIOS UUID, BIOS/baseboard/chassis/CPU/RAM serials, NVMe serial, NIC MAC, Windows MachineGuid) without an HWID driver license key — rotates the fields in the QEMU command line (install-win.sh) and vm.env, reboots the VM, then verifies from inside Windows.
version: 1.0.0
author: D (kaso)
license: MIT
metadata:
  hermes:
    tags: [kvm, qemu, hwid, machine-code, smbios, vm, windows, anti-cheat, hardware-fingerprint]
---

# KVM VM 机器码轮换（kvm-vm-hwid-rotate）

## Overview

在 **QEMU 层** 给一台 KVM/OVMF 的 Windows 虚拟机换掉"机器码"字段：
SMBIOS UUID / BIOS / 主板 / 机箱 / CPU / 内存序列号、NVMe 序列号（主盘 + games 盘）、网卡 MAC（e1000e / rtl8168），
外加 guest 里的 `MachineGuid`。不依赖任何 HWID 内核驱动、不需要卡密。

## When to Use

- 用户要给 KVM/QEMU 上的 Windows VM 换"机器码" / 设备指纹（换机、设备封禁后重置）。
- 用户给了一个"内核改机器码"的 exe（如 MyAppService.exe / EAC-boot.sys），但它要卡密
  （c.txt 许可证）或者驱动加载失败（DriverEntry 返回 31 / ERROR_GEN_FAILURE）。
- VM 的 SMBIOS/序列号/MAC 是写在启动脚本（`-smbios ...`、`-device nvme,serial=...`、
  `-device rtl8168,mac=...` / `-device e1000e,mac=...`）里的。

不适用：VM 的硬件身份来自物理直通卡（GPU UUID、CPU ProcessorId、C: 卷序列号）——那些改不了。

## 核心思路（为什么在 QEMU 层做）

1. 内核驱动路线基本走不通：这类工具（MyAppService.exe → 解出 n9nb.exe → 尝试加载
   `C:\Windows\EAC-boot.sys` 服务）的驱动 `DriverEntry` 会读 `C:\Windows\c.txt`，
   没有卡密就返回 `ERROR_GEN_FAILURE` (31)，机器码一个字都不会变；驱动还用 VM 化加壳
   （`!-t` 节 7.9MB 代码）且会连 `9.actact.cn:16555` 做在线校验，静态打补丁不现实。
2. QEMU 层是"真"硬件：Windows 每次开机都从 SMBIOS 重新读这些字段，改完重启即生效，
   还能通过 `Win32_*` / `GetSystemFirmwareTable('RSMB')` 等各种采集面反映出来。

## 操作步骤

### 0. 前提

- 能 SSH 到 KVM 宿主（root/sudo）。
- 知道启动脚本路径（本例 `/opt/gaming-vm/install-win.sh`，systemd unit `gaming-vm.service`）
  和 `vm.env`（跟它同目录）。
- guest 里能跑 PowerShell（远程桌面 / 或 QEMU monitor `sendkey` 注入 Win+R 都行）。

### 1. 轮换字段

```bash
# 在 KVM 宿主上（脚本在 skill 目录里）
python3 <skill_dir>/scripts/rotate_hwid.py --dry-run      # 先看新值
sudo python3 <skill_dir>/scripts/rotate_hwid.py           # 写入 + 备份 *.bak-hwid-<ts>
```

脚本做的事：
- 改 `install-win.sh` 里 `-smbios type=1/2/3/4/17` 的 `serial=`（type1 还有 `uuid=`），
  `-device nvme,...serial=`（disk0 主盘 + disk1 games 盘），`-device e1000e|rtl8168,...mac=`
  （net0 主网卡；旧配置里还有 rpdummy dummy 网卡）；
- 同步 `vm.env` 的 `VM_UUID / BOARD_SER / SSD_SER / RAM_SER / MAIN_MAC / DUMMY_MAC / GAMES_SER`；
- 原文件先备份成 `*.bak-hwid-<YYYYmmdd-HHMMSS>`；
- 值是随机生成的，保持原来的格式（主板 `07D7511_` 前缀 + 10 hex、SSD 前缀 + 6 hex、
  RAM 8 hex 且第二条是第一条前 6 位 + `B2`、MAC 保留 OUI 换后三字节）。

### 2. 重启 VM（必须重启 QEMU 进程，新命令行才生效）

- guest 里 `shutdown /r /t 2` —— 宿主的 `qmp-reboot-watch.py` 看到 guest-reset 会置
  `/run/vm-want-reboot`，脚本 exit 75，systemd 10 秒后以新参数重启（`Restart=on-failure`）；
- 或者宿主上 `sudo systemctl restart gaming-vm.service`（ExecStop 走 graceful-stop，会发 ACPI powerdown）。
- 注意：如果脚本末尾有 `systemctl poweroff`（guest 正常关机后宿主关机），别在 VM 里点关机，
  用 reset 或 systemctl restart。

### 3. 验证（guest 内）

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\verify_hwid.ps1
```

期望：`UUID` / `BIOS Serial` / `BaseBoard SN` / `Chassis SN` / `CPU Serial` / `Disk SN` /
`RAM serial` / `MAC` 全变成新值，`SecureBoot` 仍为 True（如原来开着）。
再对比 `rotate_hwid.py` 打印的 `=== new values ===`。

### 4. （可选）换 MachineGuid

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\set_machineguid.ps1
# 或指定: -Value 11111111-2222-3333-4444-555555555555
```

注册表 `HKLM\SOFTWARE\Microsoft\Cryptography\MachineGuid`，立即生效，重启更稳。
ACE 等反作弊的设备指纹会读它（见 `references/notes.md`）。

## 字段映射

| 改的地方（install-win.sh） | guest 里的字段 |
|---|---|
| `-smbios type=1 uuid=` | `Win32_ComputerSystemProduct.UUID`（Windows 显示为混合字节序） |
| `-smbios type=1 serial=` | `Win32_BIOS.SerialNumber`（"BIOS 序列号"） |
| `-smbios type=0 version=/date=` | `Win32_BIOS.SMBIOSBIOSVersion` / `ReleaseDate`（脚本默认不动，可手改） |
| `-smbios type=2 serial=` | `Win32_BaseBoard.SerialNumber`（主板序列号） |
| `-smbios type=3 serial=` | `Win32_SystemEnclosure.SerialNumber`（机箱） |
| `-smbios type=4 serial=` | `Win32_Processor.SerialNumber`（CPU 的 SMBIOS 串号） |
| `-smbios type=17 serial=` | `Win32_PhysicalMemory.SerialNumber`（内存条 SN） |
| `-device nvme,...,serial=` | `Win32_DiskDrive.SerialNumber`（硬盘 SN；两盘则 disk0→SSD_SER，disk1/games→GAMES_SER） |
| `-device e1000e|rtl8168,...,mac=` | `Get-NetAdapter.MacAddress` / `GetAdaptersInfo` |
| 注册表 MachineGuid | `HKLM\SOFTWARE\Microsoft\Cryptography\MachineGuid` |

改不了的：CPU `ProcessorId`（CPUID 来自宿主 CPU）、GPU UUID（vfio 直通卡）、C: 卷序列号、
Windows 安装 ID、网关/公网 IP、内存料号（`part=` 手改也可以改）。

## 坑与注意事项

- **改 MAC 会换 DHCP IP**（例：192.168.1.121 → .122），远程连 guest 的脚本/服务要跟着换地址。
- QEMU 8.2 的 `-smbios type=0` 只支持 vendor/version/date（没有 serial）；type1 的 serial 才是
  `Win32_BIOS.SerialNumber`。
- 先看 BitLocker：`manage-bde -status`。`Protection=On` 时先 `manage-bde -protectors -disable C:` 再改，
  否则可能弹恢复界面；`Protection=Off`（本例）可以直接改。
- 改的是 `install-win.sh` → 只影响下一次 QEMU 启动；不重启 QEMU 进程的话 guest 里看不到变化。
- USB 透传（`-device usb-host,vendorid=...,productid=...`）是在 VM 启动时扫描 `/sys/bus/usb/devices`
  后写进命令行的：重启 VM 时要把键鼠插着；如果设备中途掉线（host `dmesg` 里
  `usb X-Y: USB disconnect`），`info usb` 里的设备只是残留，不会自己 re-attach。
  设备插回来后热添加：`qemu_monitor.py 'device_add usb-host,id=usbmouse,vendorid=0x046d,productid=0xc539,bus=xhci.0'`
  （先 `qemu_monitor.py 'info qtree'` 确认 xhci 的 bus 名，通常是 `xhci.0`）。
- 别在宿主的 USB 控制器上乱 unbind/rebind（会连键盘一起掉，得重启 VM 才恢复透传）。
- QEMU monitor 的 unix socket 属 root，用 sudo 跑 `qemu_monitor.py`。
- 远程 bash 命令里有 `$`/引号时别塞在 PowerShell 双引号字符串里（`$` 会被 PowerShell 展开），
  写成脚本文件 scp 过去执行最稳。

## 回滚

```bash
cd /opt/gaming-vm
sudo cp install-win.sh.bak-hwid-<ts> install-win.sh
sudo cp vm.env.bak-hwid-<ts> vm.env
# guest 里把 MachineGuid 写回旧值（set_machineguid.ps1 -Value <old>），再重启 VM
```

再换一组：再跑一次 `rotate_hwid.py` 就行（旧值从当前文件里读，不用改脚本）。

## Files

- `scripts/rotate_hwid.py` — 改 install-win.sh + vm.env 的主脚本（支持 `--dry-run`）
- `scripts/verify_hwid.ps1` — guest 内验证/打印全部机器码字段
- `scripts/set_machineguid.ps1` — guest 内换 MachineGuid
- `scripts/qemu_monitor.py` — 向 QEMU HMP monitor socket 发命令（info usb / device_add / sendkey ...）
- `references/notes.md` — 本次实战记录：驱动路线为什么不行、ACE 采集面、实测值

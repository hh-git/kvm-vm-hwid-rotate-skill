# 实战记录与背景（2026-12-27，副机 KVM 虚拟机）

## 环境

- KVM 宿主：Ubuntu 24.04（`chux@192.168.1.120`），Windows 11 VM = GAMING-PC
- VM 系统盘：`/opt/gaming-vm/win11_clean.qcow2`（NVMe），GPU vfio 直通（RTX 2060 SUPER）
- 启动脚本：`/opt/gaming-vm/install-win.sh`（systemd `gaming-vm.service` 调 `install-win.sh noiso`）
- 附带：`/opt/gaming-vm/qmp-reboot-watch.py`（guest reset → exit 75 → systemd restart）
- VM 内管理员用户 `User`，锁屏密码 160199

## 为什么没走 MyAppService.exe（驱动路线）

- `MyAppService.exe`（12.9MB，x64）→ 解出 `n9nb.exe` → 用两个服务加载驱动：
  `C:\Windows\EAC-boot.sys`（服务 EAC-boot）和 `KPRL`（临时中文名文件，起 g_CiOptions 补丁 /
  `\\.\KPRL` read32/write_phys 的作用）。
- `EAC-boot.sys`：8,389,120 字节，SHA256 `449EC4B746148A8507AC671258307DC27DC900F6A211E7AAF847106BE6543E0C`，
  PE x64，14 节，节名混淆（`.w70CW` `.9MFUGL` `.JmQKs` `.!-t` …），入口 RVA 0x337A0。
  `.!-t` 节 0x7A5F1C 字节是 VM 化的代码（约 220 万条指令），无签名，导入 cng/ntoskrnl/HAL/WDFLDR/NETIO。
- 驱动里的明文字符串（`.rdata`）：
  `license file not found`、`License is invalid; driver will not load`、
  `Local validation successful; continue without refreshing credential`、
  `Local validation failed; driver will not load`、`HAP login successful`、`HAP login error: %x`、
  `9.actact.cn`、`C:\Windows\b.txt`（功能配置）、`C:\Windows\a.txt`（seed）、`C:\Windows\c.txt`（卡密）。
- 实测：
  - 未改 SecureBoot 时 `sc start` 报 577（数字签名不行）→ 换非 secboot OVMF + testsigning on →
    自签证书签名后签名过了，但 `DriverEntry` 返回 31 (`ERROR_GEN_FAILURE`)；
  - 写假 `c.txt` 也一样；把 `9.actact.cn` 劫持到局域网监听（:16555）看到 578 字节 POST，但
    本地校验也过不了；**没有真的卡密，驱动就不会加载**。
  - 静态在 strings 上找不到 URL 引用（VM 化，RIP-relative 引用全部没有，字符串由运行时代码拼），
    补丁不现实。
- 结论：放弃驱动路线，在 QEMU 层改（就是本 skill）。

## 实测值（一次完整轮换）

| 字段 | 旧 → 新 |
|---|---|
| type1 UUID | 090054f2-9faa-4c1a-9fef-17147e349514 → ca0c9df3-d4b6-444a-b388-af25e284eb1d（Windows 显示 F39D0CCA-B6D4-4A44-B388-AF25E284EB1D） |
| type1 serial (BIOS SN) | To be filled by O.E.M. → F9C14B3C11S0CDD |
| type2 serial (主板 SN) | 07D7511_CC543D1E65 → 07D7511_AED0E9E160 |
| type3 serial (机箱) | To be filled by O.E.M. → 1EC24C039AC5 |
| type4 serial (CPU) | （无）→ CB798BC859CFECAF |
| type0 version/date | 1.J0 / 07/23/2024 → 1.K0 / 01/16/2025（手改） |
| type17 serial x2 | 8ECE2DF4 / 8ECE2DB2 → A68C9E50 / A68C9EB2 |
| nvme serial | S625NJ0R81D458 → S625NJ0R619B5D |
| e1000e net0 mac | 2C:F0:5D:DA:FF:8A → 2C:F0:5D:E1:E1:C6 |
| e1000e dummy mac | a0:36:9f:cb:a5:4c → a0:36:9f:21:a0:91 |
| MachineGuid | 61d975b0-4fb3-47c2-be04-21bb1536393f → 03153424-1bf7-49d5-8535-943ad2974381 |

没变的：`ProcessorId=078BFBFF00A60F12`、GPU UUID `GPU-d3700d76-...`（RTX 2060 SUPER 直通）、
C: 卷序列号 `BE7F5829`、品牌/型号 `Micro-Star International Co., Ltd.` / `MAG B650 TOMAHAWK WIFI (MS-7D75)`、
内存料号 `KF560C36BBE-16` / `KF560C36BBE-8`、网关、公网 IP。

轮换后：VM 的 DHCP 地址 192.168.1.121 → 192.168.1.122；SecureBoot 开着、testsigning=No。

## ACE（三角洲行动）设备指纹采集面（摘要）

来自本机样本逆向（`MACHINE_CODE_分析.md`）：

- 注册表 `HKLM\SOFTWARE\Microsoft\Cryptography\MachineGuid`（64 位视图）
- `GetSystemFirmwareTable('RSMB')` 整个 SMBIOS 原始表（系统/主板/BIOS 的 UUID、序列号、厂商、型号）
- `GetVolumeInformationA/W` 卷序列号、`\\.\PhysicalDrive` + `DeviceIoControl`
- `GetAdaptersInfo` / `GetAdaptersAddresses` 网卡 MAC
- `SetupDi*` PNP 设备实例 ID、`EnumDisplayDevices` / `D3DKMTQueryAdapterInfo`（GPU）、
  `GetRawInputDeviceInfoW`（键鼠）
- CPUID、`HARDWARE\DESCRIPTION\System\CentralProcessor\0`
- 把上面这些写成 "hardware" JSON → 哈希/签名 → 作为 `DeviceId` / `Gsid` 上报。
  客户端不做判定，设备封禁在服务端按这个指纹记档。

所以 QEMU 层改的这些字段（SMBIOS 全家 + 硬盘/内存/网卡序列号 + MachineGuid）就是 ACE 读数的主要来源。

## 本次遇到的坑

- `-smbios type=0,serial=...` 在 QEMU 8.2 直接报 `Invalid parameter 'serial'`；type1/2/3/4/17 都支持 serial。
- 改完 install-win.sh 要通过 guest 里 `shutdown /r /t 2` 触发 systemd 重启（新命令行才生效）；
  以 submit 前 `ps args` 确认新参数已进 QEMU 命令行。
- 重启后 Windows 要等 50~90s 才拿到网络；`Confirm-SecureBootUEFI` 在 non-secboot OVMF 下会报 0xC0000100。
- 用 QEMU monitor `sendkey` 往 guest 的 Win+R 里打字（在没有远程桌面时当远程 shell 用），
  要先把锁屏密码（160199）打进去解锁；`sendkey` 走的是模拟的 PS/2 键盘，不受 USB 透传影响。
- 某次重启后 Logitech Lightspeed 接收器（046d:c539）在 host 上 `USB disconnect`（物理掉线），
  VM 里鼠标就不动了；用 `qemu_monitor.py 'device_add usb-host,id=usbl...,vendorid=0x046d,productid=0xc539,bus=xhci.0'`
  热透传回去（热插拔设备 QEMU 不会自己重新 attach）。
- 不要随便 unbind/rebind host 的 xhci 控制器：会把同控制器的键盘一起掉线，得重启 VM 才恢复 USB 透传。

## 2026-12-31 第二轮（配置变了之后又跑了一次）

- install-win.sh 结构相比 12-27 有变化：网卡从 `-device e1000e` 换成了 `-device rtl8168,netdev=net0,mac=...`
  （只剩 net0 主网卡，没有 dummy 网卡）；多了 games.qcow2 第二块 NVMe（`-device nvme,drive=disk1,serial=...`，
  对应 vm.env 的 `GAMES_SER`）；type4 的 serial 排在 current-speed 后面；type0 回到 1.J0。
- `rotate_hwid.py` 已更新为通用版：支持 `-device e1000e|rtl8168|virtio-net,...mac=`，
  支持多块 nvme（含 disk1/games → GAMES_SER），vm.env 多了 GAMES_SER 的同步。
- 重启方式：host 上 `sudo systemctl restart gaming-vm.service` 即可（ExecStop=graceful-stop.sh 发
  ACPI powerdown，约 60s 后 systemd 重新拉起，用新命令行）——比 sendkey 在 guest 里 `shutdown /r` 省事。
- 轮换后 guest 自动登录（autologon），用 `/opt/hwid/sendkeys_elevrun.py` 发 Win+R 跑 bat
  （`cmd /c curl.exe ... & call C:\v.bat`，ctrl-shift-ret + alt-y 提权）；HTTP 服务是 `/opt/hwid/srv.py`（8000 端口，chux 用户）。
- 这轮新值：UUID `9cbb54c1-1ce0-4724-9181-de2ee3a6c4e8`（Windows 显示 C154BB9C-E01C-2447-9181-DE2EE3A6C4E8）、
  SYS_SER `6FFEA2AF62S1F08`、BOARD `07D7511_AA8EF57D2F`、CHASSIS `0ACB25AE5FE7`、CPU `6A05064978DFF5CC`、
  RAM `E1B9AE49` / `E1B9AEB2`、SSD `S625NJ0R569808`、GAMES `S625NJ0G8A9825`、MAC `2C:F0:5D:87:09:8B`、
  MachineGuid `e570079a-296c-481f-ad5e-791c6b44254f`；VM IP 192.168.1.108（又换了一次 DHCP）。


## 2026-12-31 第三轮（设备限制仍在 → 补改"不在 QEMU 层"的指纹项）

- 解码 `DeltaForce.log`：`^ 0x5C` 存日志（`前 6 字节不是`）。解出服务端封禁通知（res.reason 6）：
  "检测到您当前的设备登录过的账号存在违规行为，已限制该设备登录365天…" → 设备限制按设备指纹匹配。
- ACE 样本里 `ACE-DFS64.dll` 有 `^GPU [0-9]+: .+\(UUID: GPU-[^)]+\)\s*$`（解析 nvidia-smi -L）+ CreatePipe/CreateProcessA，
  以及 `PoGetDeviceEnvironment`/`TasTenEnvironmentUpLinkPacket`；ACE-SSC64.dll 动态调 nvapi64.dll。
  → GPU UUID 也是设备指纹的一部分（物理显卡固有不随 SMBIOS 轮换变化）。
- 这一轮补改的项：
  1. `swtpm-clean/` 整个搬走（重生成 TPM2 → 新 EK）—— BitLocker 保护关闭时安全；先 `manage-bde -status` 确认。
  2. 卷序列号：BitLocker 卷在 Linux(qemu-nbd) 改不了（BPB 在 FVE 加密区里）。在客机内用
     `CreateFileW("\\.\C:", GENERIC_READ|WRITE, FILE_SHARE_READ|WRITE)` 整扇区 512B 读-改-写（只改 0x48 处 8 字节），
     FVE 层自动加密；重启后 `vol c:` 才显示新值。.**不要用 .NET FileStream.Seek（报参数错误），要用 Win32 API。**
  3. 品牌/型号：SMBIOS type0/1/2/3 改成另一家（ASUS ROG STRIX B650E-F / BIOS 1616），
     同时 `QEMU_SUBSYS_VID=0x1043 QEMU_SUBSYS_DID=0x8877`（定制 QEMU 读这两个 env，让 NIC/xHCI 等模拟设备子系统跟主板品牌一致）。
  4. 网关：宿主 `sysctl ip_forward=1` + `iptables -t nat -A POSTROUTING -s 192.168.1.0/24 -o br0 -j MASQUERADE`
     + FORWARD in/out br0 放行（塞进 install-win.sh 头部）；客机改静态 IP + 网关=宿主 br0 IP（不再是路由器）。
  5. 计算机名 Rename-Computer；QIMEI 缓存（C:\ProgramData\Tencent\qimei、%APPDATA%\Tencent\qimei）删掉。
  6. nvidia-smi shim：客机 csc.exe 编 C# 小程序替换 `C:\Windows\System32\nvidia-smi.exe`（先 `takeown /f` + `icacls /grant *S-1-5-32-544:F`，
     原文件留 `nvidia-smi.real.exe`）；假 UUID 放 `C:\ProgramData\nvshim.uuid`，调用日志 `C:\ProgramData\nvshim.log`。
- 仍不可改：CPU ProcessorId、GPU 物理 PCI 位置/子系统（Colorful 0000:7377）、内存料号、GPU 驱动版本。

### 第三轮结果（已解除）

- 22:15:38 / 22:15:39 / 22:15:51 / 22:15:52 / 22:15:58 / 22:15:59 `C:\ProgramData\nvshim.log` 记录到 6 次 `nvidia-smi -L`
  → 游戏启动时 ACE/启动器确实调 `nvidia-smi -L` 取 GPU UUID，拿到的是 shim 的假 UUID。
- 用户进游戏后**设备限制解除**（2026-12-31 22:2x）。→ 说明这一轮补的项里 GPU UUID 是关键（前两轮只换 SMBIOS/MAC/磁盘/MachineGuid 不够）。
- 已清理 guest 内探测残留（ace_probe*.ps1 / ap*.bat / r3_*.ps1 / probe*.out 等），保留 shim 与备份。

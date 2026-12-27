# kvm-vm-hwid-rotate-skill

在 **QEMU 层** 轮换 KVM Windows 虚拟机"机器码"的 skill（不需要 HWID 驱动 / 卡密）。

- `skill/SKILL.md` — skill 本体（Claude/Hermes 风格 `SKILL.md`，含 frontmatter）
- `skill/scripts/rotate_hwid.py` — 改 `install-win.sh`（SMBIOS/UUID/序列号/MAC）+ `vm.env`，自动备份
- `skill/scripts/verify_hwid.ps1` — guest 内验证（UUID/BIOS/主板/CPU/内存/硬盘/MAC/MachineGuid）
- `skill/scripts/set_machineguid.ps1` — guest 内换 `MachineGuid`
- `skill/scripts/qemu_monitor.py` — 向 QEMU HMP monitor socket 发命令（`info usb` / `device_add` / `sendkey`）
- `skill/references/notes.md` — 实战记录：为什么驱动路线（MyAppService / EAC-boot.sys）无卡密走不通、
  ACE 设备指纹采集面、实测新旧值、坑

## 用法

把 `skill/` 目录拷成 `~/.claude/skills/kvm-vm-hwid-rotate/`（或任何 skill 目录）即可被加载。

快速流程（KVM 宿主上，sudo）：

```bash
python3 skill/scripts/rotate_hwid.py --dry-run   # 看新值
sudo python3 skill/scripts/rotate_hwid.py        # 写入，旧文件备份为 *.bak-hwid-<ts>
# 然后重启 VM（guest 里 shutdown /r /t 2，或 systemctl restart gaming-vm.service）
# guest 内跑 verify_hwid.ps1 验证
```

## 来源

2026-12-27 在副机 KVM（Ubuntu 24.04 + QEMU 8.2 + OVMF + Windows 11）上实测成功的流程。

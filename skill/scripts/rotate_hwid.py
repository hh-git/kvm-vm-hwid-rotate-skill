#!/usr/bin/env python3
"""rotate_hwid.py — 在 QEMU 层轮换 KVM Windows 虚拟机的"机器码"字段。

改 install-win.sh 里 QEMU 命令行中的:
  -smbios type=1 serial + uuid, type=2 serial, type=3 serial, type=4 serial,
  type=17 serial x2 (两条内存)
  -device nvme,...,serial=...            (NVMe 序列号)
  -device e1000e,...,mac=...             (主线网卡 + dummy 网卡)
并同步 vm.env 的 VM_UUID / BOARD_SER / SSD_SER / RAM_SER / MAIN_MAC / DUMMY_MAC。
改动前把两个文件备份成 *.bak-hwid-<时间戳>。

用法（在 KVM 宿主上跑，install-win.sh 一般属 root）:
  sudo python3 rotate_hwid.py
  python3 rotate_hwid.py --dry-run          # 只打印，不写文件
  python3 rotate_hwid.py --file /opt/gaming-vm/install-win.sh --env /opt/gaming-vm/vm.env

改完要在 guest 里重启（shutdown /r /t 2）或者 systemctl restart gaming-vm.service，
新的 QEMU 命令行才会生效。
"""
import argparse
import os
import re
import secrets
import shutil
import sys
import time
import uuid

HEX = '0123456789ABCDEF'


def rh(n):
    return ''.join(secrets.choice(HEX) for _ in range(n))


def rotate_mac(old):
    parts = old.split(':')
    if len(parts) != 6:
        return ':'.join(secrets.token_hex(1).upper() for _ in range(6))
    lower = old == old.lower()
    out = list(parts[:3])
    for _ in range(3):
        h = secrets.token_hex(1)
        out.append(h if lower else h.upper())
    return ':'.join(out)


def rotate_smbios(text, res):
    parts = re.split(r'(?=-smbios )', text)
    out = []
    ram_seen = 0
    for p in parts:
        m = re.match(r'-smbios type=(\d+),', p)
        if m:
            t = int(m.group(1))
            if t == 1:
                mm = re.search(r'serial="([^"]*)"', p)
                if mm:
                    res['SYS_SER'] = rh(10) + 'S' + rh(4)
                    p = p[:mm.start(1)] + res['SYS_SER'] + p[mm.end(1):]
                mu = re.search(
                    r'uuid=([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})', p)
                if mu:
                    res['UUID'] = str(uuid.uuid4())
                    p = p[:mu.start(1)] + res['UUID'] + p[mu.end(1):]
            elif t == 2:
                mm = re.search(r'serial="([^"]*)"', p)
                if mm:
                    old = mm.group(1)
                    if '_' in old:
                        res['BOARD_SER'] = old.split('_')[0] + '_' + rh(10)
                    else:
                        res['BOARD_SER'] = rh(12)
                    p = p[:mm.start(1)] + res['BOARD_SER'] + p[mm.end(1):]
            elif t == 3:
                mm = re.search(r'serial="([^"]*)"', p)
                if mm:
                    res['CHASSIS_SER'] = rh(12)
                    p = p[:mm.start(1)] + res['CHASSIS_SER'] + p[mm.end(1):]
            elif t == 4:
                mm = re.search(r'serial="([^"]*)"', p)
                if mm:
                    res['CPU_SER'] = rh(16)
                    p = p[:mm.start(1)] + res['CPU_SER'] + p[mm.end(1):]
                else:
                    mv = re.search(r'version="[^"]*"', p)
                    if mv:
                        res['CPU_SER'] = rh(16)
                        p = p[:mv.end()] + f',serial="{res["CPU_SER"]}"' + p[mv.end():]
            elif t == 17:
                mm = re.search(r'serial="([^"]*)"', p)
                if mm:
                    ram_seen += 1
                    if ram_seen == 1:
                        res['RAM_SER'] = rh(8)
                        v = res['RAM_SER']
                    else:
                        v = res['RAM_SER'][:6] + 'B2'
                        res['RAM_SER2'] = v
                    p = p[:mm.start(1)] + v + p[mm.end(1):]
        out.append(p)
    return ''.join(out)


def rotate_devices(text, res):
    def nv(m):
        seg = m.group(0)
        mm = re.search(r'serial=([0-9A-Za-z]+)', seg)
        if not mm:
            return seg
        old = mm.group(1)
        v = (old[:-6] + rh(6)) if len(old) > 6 else rh(12)
        if 'disk1' in seg or 'games' in seg.lower():
            res['GAMES_SER'] = v
        else:
            res['SSD_SER'] = v
        return seg[:mm.start(1)] + v + seg[mm.end(1):]

    text = re.sub(r'-device nvme,[^\n]*', nv, text)

    def eth(m):
        seg = m.group(0)
        mm = re.search(r'mac=([0-9A-Fa-f:]{17})', seg)
        if not mm:
            return seg
        v = rotate_mac(mm.group(1))
        if 'rpdummy' in seg or 'netdummy' in seg:
            res['DUMMY_MAC'] = v
        else:
            res['MAIN_MAC'] = v
        return seg[:mm.start(1)] + v + seg[mm.end(1):]

    text = re.sub(r'-device (?:e1000e|rtl8168|virtio-net(?:-pci)?),[^\n]*', eth, text)
    return text


ENV_MAP = [('VM_UUID', 'UUID'), ('BOARD_SER', 'BOARD_SER'), ('SSD_SER', 'SSD_SER'),
           ('RAM_SER', 'RAM_SER'), ('MAIN_MAC', 'MAIN_MAC'), ('DUMMY_MAC', 'DUMMY_MAC'),
           ('GAMES_SER', 'GAMES_SER')]


def update_env(text, res):
    for key, rk in ENV_MAP:
        if rk not in res:
            continue
        line = f'{key}={res[rk]}'
        new, n = re.subn(rf'^{key}=.*$', lambda m, s=line: s, text, flags=re.M)
        if n:
            text = new
        else:
            if text and not text.endswith('\n'):
                text += '\n'
            text += line + '\n'
    return text


def main():
    ap = argparse.ArgumentParser(description='Rotate KVM VM HWID fields in install-win.sh')
    ap.add_argument('--file', default='/opt/gaming-vm/install-win.sh')
    ap.add_argument('--env', default='/opt/gaming-vm/vm.env')
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()

    text = open(args.file, encoding='utf-8').read()
    res = {}
    text = rotate_smbios(text, res)
    text = rotate_devices(text, res)

    print('=== new values ===')
    for k in ('UUID', 'SYS_SER', 'BOARD_SER', 'CHASSIS_SER', 'CPU_SER', 'RAM_SER', 'RAM_SER2',
              'SSD_SER', 'GAMES_SER', 'MAIN_MAC', 'DUMMY_MAC'):
        if k in res:
            print(f'{k}={res[k]}')

    if args.dry_run:
        print('(dry-run: nothing written)')
        return

    ts = time.strftime('%Y%m%d-%H%M%S')
    shutil.copy2(args.file, args.file + f'.bak-hwid-{ts}')
    with open(args.file, 'w', encoding='utf-8') as f:
        f.write(text)
    if os.path.exists(args.env):
        et = open(args.env, encoding='utf-8').read()
        shutil.copy2(args.env, args.env + f'.bak-hwid-{ts}')
        with open(args.env, 'w', encoding='utf-8') as f:
            f.write(update_env(et, res))
    print(f'backup: {args.file}.bak-hwid-{ts}')
    print('now reboot the VM (guest: shutdown /r /t 2  or  systemctl restart gaming-vm.service)')


if __name__ == '__main__':
    main()

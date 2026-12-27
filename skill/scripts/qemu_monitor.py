#!/usr/bin/env python3
"""qemu_monitor.py — 往 QEMU HMP monitor 的 unix socket 发一条命令并打印回复。

socket 一般属 root，所以用 sudo 跑（例: /tmp/qemu-monitor.sock，由 -monitor unix:...,server,nowait 给出）。

例:
  sudo python3 qemu_monitor.py 'info usb'
  sudo python3 qemu_monitor.py 'device_add usb-host,id=usbmouse,vendorid=0x046d,productid=0xc539,bus=xhci.0'
  sudo python3 qemu_monitor.py 'sendkey ret 80'
  sudo QEMU_MON_SOCK=/tmp/qemu-monitor.sock python3 qemu_monitor.py 'info status'
"""
import os
import socket
import sys
import time


def main():
    sock_path = os.environ.get('QEMU_MON_SOCK', '/tmp/qemu-monitor.sock')
    if len(sys.argv) < 2:
        print('usage: qemu_monitor.py <HMP command ...>')
        sys.exit(2)
    cmd = ' '.join(sys.argv[1:])
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(2)
    s.connect(sock_path)
    time.sleep(0.2)
    try:
        s.recv(65536)  # banner / prompt
    except Exception:
        pass
    s.sendall((cmd + '\n').encode())
    time.sleep(0.4)
    out = b''
    try:
        while True:
            d = s.recv(65536)
            if not d:
                break
            out += d
    except Exception:
        pass
    print(out.decode('utf-8', 'replace'))
    s.close()


if __name__ == '__main__':
    main()

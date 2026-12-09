#!/usr/bin/env python3
"""Explicit systemd installation; refuses mutable/untrusted root execution paths."""
import argparse
import os
from pathlib import Path
import re
import stat
import subprocess

ROOT=Path(__file__).resolve().parents[1]
UNIT=Path("/etc/systemd/system/jelly-stack-admin.service")
HEADER="# Managed by Jelly Stack install-dashboard-agent.py\n"


def trusted(root):
    for path in (root,*root.parents):
        info=path.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid!=0 or info.st_mode & 0o022:
            raise ValueError("Root-owned, non-group/world-writable checkout path required")
    for name in ("scripts","dashboard"):
        for path in (root/name).rglob("*"):
            info=path.lstat()
            if stat.S_ISLNK(info.st_mode) or info.st_uid!=0 or info.st_mode & 0o022:
                raise ValueError("Untrusted checkout content")


def unit(root):
    if not re.fullmatch(r"/[A-Za-z0-9_./-]+",str(root)):
        raise ValueError("Unsafe unit path")
    return HEADER+f"""[Unit]
Description=Jelly Stack local administration agent
After=docker.service
Requires=docker.service
[Service]
Type=simple
WorkingDirectory={root}
ExecStart=/usr/bin/python3 {root}/scripts/dashboard-agent.py serve
UMask=0077
Restart=no
TimeoutStopSec=infinity
[Install]
WantedBy=multi-user.target
"""


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("preview","install","remove"))
    a=p.parse_args()
    if a.action=="preview":
        print(unit(ROOT));return
    if os.geteuid()!=0:
        raise SystemExit("Run with sudo.")
    if a.action=="install":
        trusted(ROOT)
        with UNIT.open("x") as out:out.write(unit(ROOT))
        subprocess.run(["systemctl","daemon-reload"],check=True)
        subprocess.run(["systemctl","enable","--now",UNIT.name],check=True)
    else:
        if UNIT.is_symlink() or not UNIT.read_text().startswith(HEADER):
            raise ValueError("Not a managed unit")
        subprocess.run(["systemctl","disable","--now",UNIT.name],check=True)
        UNIT.unlink()
        subprocess.run(["systemctl","daemon-reload"],check=True)


if __name__=="__main__":
    main()

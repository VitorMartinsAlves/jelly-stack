#!/usr/bin/env python3
"""Opt-in systemd timers for local backups, retention, remote backup and health alerts."""
import argparse
import os
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
UNIT_DIR = Path("/etc/systemd/system")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("preview", "install", "remove"))
    p.add_argument("--notify", action="store_true")
    p.add_argument("--diagnostics", action="store_true", help="Include indexer, queue and disk warnings in the health timer")
    p.add_argument("--remote", action="store_true", help="Use root-only /etc/jelly-stack/restic.env")
    p.add_argument("--retention", action="store_true", help="Apply default 3 snapshot/21 day policy")
    args = p.parse_args()
    # Avoid systemd specifiers/escaping in generated unit content.
    if not re.fullmatch(r"/[A-Za-z0-9_./-]+", str(ROOT)):
        raise SystemExit("Installation path must contain only simple ASCII path characters.")
    commands = [f"ExecStart=/usr/bin/bash {ROOT}/scripts/backup.sh"]
    if args.remote:
        commands.append(f"ExecStart=/usr/bin/python3 {ROOT}/scripts/remote-backup.py")
    if args.retention:
        commands.append(f"ExecStart=/usr/bin/python3 {ROOT}/scripts/prune-snapshots.py --apply")
    units = {
        "jelly-stack-backup.service": "[Unit]\nDescription=Jelly Stack configuration backup\n[Service]\nType=oneshot\nUMask=0077\n" + ("EnvironmentFile=/etc/jelly-stack/restic.env\n" if args.remote else "") + "\n".join(commands) + "\n",
        "jelly-stack-backup.timer": "[Unit]\nDescription=Daily Jelly Stack configuration backup\n[Timer]\nOnCalendar=daily\nPersistent=true\n[Install]\nWantedBy=timers.target\n",
        "jelly-stack-health.service": f"[Unit]\nDescription=Jelly Stack health check\n[Service]\nType=oneshot\nUMask=0077\nExecStart=/usr/bin/python3 {ROOT}/scripts/check-health.py" + (" --notify" if args.notify else "") + (" --diagnostics" if args.diagnostics else "") + "\n",
        "jelly-stack-health.timer": "[Unit]\nDescription=Jelly Stack health check every five minutes\n[Timer]\nOnBootSec=5min\nOnUnitActiveSec=5min\n[Install]\nWantedBy=timers.target\n",
    }
    units = {name: "# Managed by Jelly Stack schedule.py\n" + data for name, data in units.items()}
    if args.action == "preview":
        for name, data in units.items():
            print(name + "\n" + data)
        return
    if os.geteuid() != 0:
        raise SystemExit("Run with sudo.")
    timers = [name for name in units if name.endswith(".timer")]
    if args.action == "install":
        if args.remote:
            env = Path("/etc/jelly-stack/restic.env")
            if not env.is_file() or env.stat().st_uid != 0 or env.stat().st_mode & 0o077:
                raise SystemExit("Remote backup requires root-owned mode 600 /etc/jelly-stack/restic.env.")
        for name, data in units.items():
            path = UNIT_DIR / name
            if path.exists() or path.is_symlink():
                raise SystemExit("Existing unit found. Remove the installed timers first.")
        for name, data in units.items():
            with (UNIT_DIR / name).open("x") as stream:
                stream.write(data)
        subprocess.run(["systemctl", "daemon-reload"], check=True)
        subprocess.run(["systemctl", "enable", "--now", *timers], check=True)
    else:
        for name in units:
            path = UNIT_DIR / name
            if path.is_symlink() or (path.exists() and not path.read_text().startswith("# Managed by Jelly Stack schedule.py\n")):
                raise SystemExit("Refusing to remove a unit not managed by Jelly Stack.")
        subprocess.run(["systemctl", "disable", "--now", *timers], check=True)
        for name in units:
            (UNIT_DIR / name).unlink(missing_ok=True)
        subprocess.run(["systemctl", "daemon-reload"], check=True)


if __name__ == "__main__":
    main()

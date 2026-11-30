"""The twin cable's network drop-in (card the-primary-loses-its-own-database-
address-when-the-twin-cable-is-out). The cable between the boxes is direct, so
each box's port has carrier only while the other is up; without
`ignore-carrier` NetworkManager withdraws the box's own address and the
floating one when the other goes down, and every process on the primary loses
the database.

  python -m support.installer network            whether the box carries the drop-in and a static hostname (reads only)
  python -m support.installer network --place    places the drop-in (root, Arthur's hands); reloads nothing

Any file of the folder that already says it counts as carrying it, whatever
its name: the old estate's `querynz-10g.conf` is never changed and no second
file is written beside it (hard limit 23). Ours is `qv4-10g.conf`, and only
that is ever written. The reload is a separate line, printed and not run."""
from __future__ import annotations

import configparser
import os

DEVICE = "enp13s0"
CONF_DIR = "/etc/NetworkManager/conf.d"
HOSTNAME = "/etc/hostname"
NAME = "qv4-10g.conf"
TEXT = f"""# placed by python -m support.installer network --place
# The twin LAN is a direct link: the port has carrier only while the other box is up. A static server address must
# exist link or no link, or the primary loses its own database address when the cable is out.
[device-qv4-10g]
match-device=interface-name:{DEVICE}
ignore-carrier=yes
"""
RELOAD = "sudo nmcli general reload conf"


def says_it(text: str, device: str = DEVICE) -> bool:
    """True where a drop-in's text tells NetworkManager to ignore the device's carrier."""
    p = configparser.ConfigParser(strict=False, interpolation=None)
    try:
        p.read_string(text)
    except configparser.Error:
        return False
    for s in p.sections():
        if s.startswith("device") and p.get(s, "ignore-carrier", fallback="").strip().lower() in ("yes", "true", "1"):
            if f"interface-name:{device}" in [x.strip() for x in p.get(s, "match-device", fallback="").replace(";", ",").split(",")]:
                return True
    return False


def _read(path: str) -> str:
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def plan(conf_dir: str = None, hostname: str = None) -> dict:
    """{'state': present | missing, 'by': the file that says it, 'static_hostname': the name or None}."""
    conf_dir, hostname = conf_dir or CONF_DIR, hostname or HOSTNAME
    by = None
    for n in sorted(os.listdir(conf_dir)) if os.path.isdir(conf_dir) else ():
        if n.endswith(".conf") and says_it(_read(os.path.join(conf_dir, n))):
            by = n
            break
    static = _read(hostname).strip() if os.path.exists(hostname) else ""
    return {"device": DEVICE, "state": "present" if by else "missing", "by": by, "static_hostname": static or None}


def place(conf_dir: str = None, hostname: str = None) -> dict:
    """Place the drop-in where nothing in the folder says it; a file that is not ours is never touched."""
    conf_dir, hostname = conf_dir or CONF_DIR, hostname or HOSTNAME
    got = plan(conf_dir, hostname)
    if got["state"] == "present":
        return {**got, "action": "none"}
    path = os.path.join(conf_dir, NAME)
    tmp = path + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(TEXT)
    os.replace(tmp, path)
    return {**plan(conf_dir, hostname), "action": "placed", "reload_owed": RELOAD}

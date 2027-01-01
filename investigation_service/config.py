"""Operator-controlled private service root. No secrets or paths in job payloads."""
import os
from pathlib import Path
import stat

def private_root(path: Path) -> Path:
    path = path.expanduser().absolute()
    path.mkdir(mode=0o700,parents=True,exist_ok=True)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode)&0o077:
        raise ValueError("Service root must be private, operator-owned, and not a symlink")
    return path

def configured_root():
    return private_root(Path(os.environ.get("PROJECTX_SERVICE_ROOT",".projectx/service")))

def configured_secret():
    secret = os.environ.get("PROJECTX_SERVICE_SECRET","").encode()
    if len(secret)<32: raise ValueError("PROJECTX_SERVICE_SECRET must have at least 32 bytes")
    return secret


def bind_storage(root, postgres):
    marker = root / ".postgres-storage"
    if postgres:
        if (root / "jobs.db").exists():
            raise ValueError("Use a separate PostgreSQL artifact root")
        marker.touch(mode=0o600,exist_ok=True)
    elif marker.exists():
        raise ValueError("PostgreSQL artifact root requires explicit backend selection")

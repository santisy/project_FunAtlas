"""Use fresh Linux namespaces, explicit mounts and no inherited environment. Fail closed."""

import os
import shutil
import stat
import subprocess
from hashlib import sha256
from pathlib import Path

BASE_ENV = {
    "PATH": "/opt/bin:/usr/bin:/bin",
    "HOME": "/home/runner",
    "USER": "runner",
    "LOGNAME": "runner",
    "LANG": "C.UTF-8",
    "LC_ALL": "C.UTF-8",
    "TZ": "UTC",
    "TMPDIR": "/tmp",
    "NO_COLOR": "1",
}
ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "eval/v02/starter"
EPOCH = 1797292800
SYSTEM_DIRS = (
    "/usr/bin",
    "/usr/lib",
    "/usr/lib64",
    "/usr/share/fonts",
    "/usr/share/fontconfig",
    "/usr/share/zoneinfo",
    "/usr/share/locale",
    "/etc/fonts",
    "/etc/ld.so.cache",
)


def binary(name):
    value = shutil.which(name)
    if not value:
        raise RuntimeError(f"Missing {name}. No fallback to an unisolated run.")
    return Path(value).resolve()


def manifest(directory, *, max_files=128, max_bytes=16 * 1024 * 1024):
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("Expected a regular project directory")
    files = []
    size = 0
    for path in sorted(directory.rglob("*")):
        meta = path.lstat()
        if stat.S_ISDIR(meta.st_mode):
            continue
        if not stat.S_ISREG(meta.st_mode) or meta.st_nlink != 1:
            raise ValueError("Symlinks, shared inodes and special files are forbidden")
        size += meta.st_size
        if len(files) >= max_files or size > max_bytes:
            raise ValueError("Project exceeds the shared material limit")
        files.append(
            dict(
                path=path.relative_to(directory).as_posix(),
                size=meta.st_size,
                sha256=sha256(path.read_bytes()).hexdigest(),
                mode=stat.S_IMODE(meta.st_mode),
                mtime=meta.st_mtime_ns,
            )
        )
    if not files:
        raise ValueError("Empty project")
    return files


def materialize(source, dest):
    """Never share a live checkout. Each arm gets fresh, byte-identical, ordinary files."""
    original = manifest(source)
    dest.mkdir(mode=0o700)
    for row in original:
        name = row["path"]
        target = dest / name
        target.parent.mkdir(parents=True, exist_ok=True)
        data = (source / name).read_bytes()
        if sha256(data).hexdigest() != row["sha256"]:
            raise ValueError("Source changed during copy")
        target.write_bytes(data)
        target.chmod(0o644)
        os.utime(target, (EPOCH, EPOCH))
    for d in [dest, *[p for p in dest.rglob("*") if p.is_dir()]]:
        d.chmod(0o755)
        os.utime(d, (EPOCH, EPOCH))
    return manifest(dest)


def isolate(readonly=(), writable=(), env=None, *, cwd="/game"):
    args = [
        str(binary("bwrap")),
        "--die-with-parent",
        "--new-session",
        "--unshare-all",
        "--unshare-user",
        "--unshare-net",
        "--unshare-pid",
        "--cap-drop",
        "ALL",
        "--hostname",
        "lab",
        "--clearenv",
        "--dev",
        "/dev",
        "--proc",
        "/proc",
        "--tmpfs",
        "/tmp",
        "--tmpfs",
        "/run",
        "--tmpfs",
        "/home",
        "--dir",
        "/home/runner",
        "--dir",
        "/opt/bin",
        "--symlink",
        "usr/bin",
        "/bin",
        "--symlink",
        "usr/lib",
        "/lib",
        "--symlink",
        "usr/lib64",
        "/lib64",
    ]
    for name in SYSTEM_DIRS:
        if Path(name).exists():
            args.extend(["--ro-bind", name, name])
    for flag, pairs in [("--ro-bind", readonly), ("--bind", writable)]:
        for path, name in pairs:
            args.extend([flag, str(Path(path).resolve(strict=True)), name])
    for key, value in (BASE_ENV | (env or {})).items():
        args.extend(["--setenv", key, value])
    return [*args, "--chdir", cwd, "--"]


def inside(prefix, *cmd, timeout=70):
    return subprocess.run(
        [*prefix, *cmd],
        check=True,
        capture_output=True,
        text=True,
        timeout=timeout,
        env={},
        cwd="/",
    )

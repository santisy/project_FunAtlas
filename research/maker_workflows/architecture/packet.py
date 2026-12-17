#!/usr/bin/python3 -I
"""Provide a single read-only packet in a fresh mount, PID and network namespace.

No questions, criteria, methods, logs or other work directories are mounted.
Only the trusted outer process can write a response. It checks the whole
submission, then uses exclusive creation. A worker does not get a shell in the
study. This script controls its child process, not the parent Codex host.
"""

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HOME = Path(".cache/work/architecture/packets")
SCRIPT = Path(__file__).resolve().with_name("packet_reader.py")


def signature(b):
    return hashlib.sha256(b).hexdigest()


def root(token):
    if not re.fullmatch("[a-f0-9]{16}", token):
        raise ValueError("Invalid ticket")
    folder = HOME / token
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError("Unknown ticket")
    return folder


def run(token, command, body=b""):
    folder = root(token)
    pack = folder / "input"
    if (
        pack.is_symlink()
        or set(pack.iterdir()) != {pack / "job.json"}
        or (pack / "job.json").is_symlink()
    ):
        raise ValueError("Packet boundary violation")
    job = (pack / "job.json").read_bytes()
    if signature(job) != (folder / "seal").read_text():
        raise ValueError("Unsealed job")
    if len(body) > 500000:
        raise ValueError("Submission too large")
    args = [
        "/usr/bin/bwrap",
        "--unshare-all",
        "--die-with-parent",
        "--new-session",
        "--clearenv",
        "--setenv",
        "HOME",
        "/tmp",
        "--setenv",
        "PATH",
        "/usr/bin",
        "--setenv",
        "LC_ALL",
        "C.UTF-8",
        "--ro-bind",
        "/usr",
        "/usr",
        "--ro-bind",
        "/lib",
        "/lib",
        "--ro-bind",
        "/lib64",
        "/lib64",
        "--tmpfs",
        "/tmp",
        "--dev",
        "/dev",
        "--proc",
        "/proc",
        "--ro-bind",
        str(pack.resolve()),
        "/in",
        "--ro-bind",
        str(SCRIPT),
        "/reader.py",
        "--chdir",
        "/in",
        "--",
        "/usr/bin/python3",
        "-IB",
        "/reader.py",
        *command,
    ]
    proc = subprocess.run(args, env={}, capture_output=True, input=body, timeout=15, check=False)
    if proc.returncode:
        sys.stderr.buffer.write(proc.stderr)
        raise ValueError("No response recorded")
    if command == ["submit"]:
        result = proc.stdout
        json.loads(result)
        dest = folder / "delivery.json"
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
        with os.fdopen(os.open(dest, flags, 0o600), "wb") as f:
            f.write(result)
            f.flush()
            os.fsync(f.fileno())
        receipt = signature(result).encode() + b"\n"
    else:
        receipt = proc.stdout
    event = dict(
        input=signature(job),
        reader=signature(SCRIPT.read_bytes()),
        verb=command,
        result=signature(receipt),
    )
    with os.fdopen(
        os.open(
            folder / "events.log", os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600
        ),
        "a",
    ) as f:
        print(json.dumps(event, sort_keys=True), file=f)
    return receipt


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit("A ticket and action are required")
    args = sys.argv[2:]
    data = sys.stdin.buffer.read(500001) if args == ["submit"] else b""
    try:
        sys.stdout.buffer.write(run(sys.argv[1], args, data))
    except (ValueError, FileExistsError) as exc:
        sys.exit(str(exc))

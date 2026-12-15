"""Local Unix socket for an SSH tunnel. The VM exposes no HTTP TCP listener."""

import os
import socket
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def private_listener(directory: Path) -> Iterator[socket.socket]:
    if os.name != "posix":
        raise ValueError("Private sockets require a Unix host")
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    parent = directory.lstat()
    if not stat.S_ISDIR(parent.st_mode) or parent.st_uid != os.geteuid() or parent.st_mode & 0o077:
        raise ValueError("Use a directory owned by this account with mode 0700")
    path = directory / "web.sock"
    # A crash may leave a socket. Never delete an active one or a regular file.
    if path.is_socket() and not path.is_symlink():
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as probe:
            probe.settimeout(1)
            try:
                probe.connect(str(path))
            except ConnectionRefusedError:
                path.unlink()
            else:
                raise ValueError("A private FunAtlas server is already running")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(str(path))
        identity = path.lstat()
        try:
            path.chmod(0o600)
            listener.listen()
            yield listener
        finally:
            if path.exists() and os.path.samestat(identity, path.lstat()):
                path.unlink()

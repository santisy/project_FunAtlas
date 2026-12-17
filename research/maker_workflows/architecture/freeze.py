"""Keep a byte-for-byte, read-only working copy of the study inputs for later offline replay."""

from pathlib import Path

from .commit import verify
from .common import BASE, check, digest, fingerprint, read, save, save_bytes
from .requests import HOME


def archive():
    key = verify()
    manifest = read(HOME / "lock.json")
    root = BASE / "locked" / key
    paths = list(manifest["material"])
    paths.extend(str(p) for p in (BASE / "dev").glob("*/*/sources.json"))
    paths.extend(
        str(p)
        for p in (
            HOME / "lock.json",
            Path("pyproject.toml"),
            Path("uv.lock"),
            Path(".cache/work/synthesis/published/evidence.json"),
            Path(".cache/work/synthesis/coverage/nominations.json"),
            Path(".cache/work/synthesis/mapping/draw.json"),
            Path(".cache/work/synthesis/mapping/source.json"),
        )
        if p.is_file()
    )
    frozen = {}
    for name in sorted(paths):
        p = Path(name)
        check(not p.is_absolute() and ".." not in p.parts and not p.is_symlink(), "Bad path")
        save_bytes(root / p, p.read_bytes())
        frozen[name] = fingerprint(root / p)
        check(fingerprint(p) == frozen[name], "Source changed during archival")
        (root / p).chmod(0o500 if p.name == "packet.py" else 0o400)
    check(all(frozen[p] == h for p, h in manifest["material"].items()), "Unpinned copy")
    save(root / "manifest.json", frozen)
    print("Archived", key, len(frozen), digest(frozen))


if __name__ == "__main__":
    archive()

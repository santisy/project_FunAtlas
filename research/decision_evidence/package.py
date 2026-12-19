"""Make a deterministic, source-only research bundle from a pinned checkout and public receipts."""

from __future__ import annotations

import argparse
import ast
import hashlib
import io
import re
import subprocess
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[1]
LAB = BASE.relative_to(ROOT).as_posix()
PILOT = "research/design_knowledge"
PILOT_SHA = "70bd4ed2ef9b69cf3a83d99429905a7a037cea8373a6c5de9c511d3918f798f7"
NAME = "FunAtlas-Decision-Lab"
COMMIT = "1cdeca1301c337be0721382be0194eb655cef9a7"
STATIC = {
    ".python-version",
    "pyproject.toml",
    "uv.lock",
    "brand/funatlas.svg",
    "docs/v04/wiki-notice.md",
    "eval/v04/wiki/references.jsonl",
    "eval/v04/wiki/source-cards.jsonl",
    "docs/v05/overview.md",
    "docs/v05/engine-decision.md",
    "research/maker_workflows/change_pairs/method.md",
    "research/data_recovery/news_changes.py",
    "research/maker_questions/briefs.tsv",
    *(
        f"eval/v04/trials/{trial}/slot-{i}/final/chart.json"
        for trial in ("creation", "revision")
        for i in (1, 2)
    ),
}
EXT = {".py", ".md", ".json", ".tsv", ".html", ".css", ".js", ".cjs", ".woff2", ".txt"}
PLAYTESTS = {
    "sky-5.json.gz",
    "sky-6.json.gz",
    "spoon-chromium.json.gz",
    "neighbors-chromium.json.gz",
    "spoon-webkit-sample.json.gz",
    "spoon-webkit-victories.json.gz",
    "neighbors-webkit-victories.json.gz",
    "neighbors-webkit-sample.json.gz",
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def contents(section):
    directory = ROOT / section
    output = {}
    for f in sorted(directory.rglob("*")):
        if f.is_symlink():
            raise ValueError("Symlink in packet")
        if f.is_dir():
            continue
        where = f.relative_to(directory)
        if "__pycache__" in where.parts or str(where) == "SHA256SUMS":
            continue
        if any(not re.fullmatch(r"[\w-][\w.\-]*", p, re.ASCII) for p in where.parts) or not (
            f.suffix in EXT or (where.parent == Path("evidence") and f.name in PLAYTESTS)
        ):
            raise ValueError("Review unexpected research file " + str(where))
        output[where.as_posix()] = f.read_bytes()
    return output


def checksum(records):
    return "".join(f"{sha(body)}  {key}\n" for key, body in sorted(records.items())).encode()


def research():
    files = {}
    for section in (LAB, PILOT):
        package = contents(section)
        if section == LAB:
            package["SHA256SUMS"] = checksum(package)
        elif sha(checksum(package)) != PILOT_SHA:
            raise ValueError("Review pilot changes before packaging")
        files.update({section + "/" + k: v for k, v in package.items()})
    return files


def list_base():
    data = subprocess.check_output(["git", "ls-tree", "-rz", COMMIT], cwd=ROOT)
    result = {}
    for entry in data.rstrip(b"\0").split(b"\0"):
        details, rel = entry.split(b"\t", 1)
        mode, kind, key = details.split()
        if kind == b"blob" and mode in (b"100644", b"100755"):
            result[rel.decode()] = key.decode()
    return result


def dependencies(key, raw):
    def expand(parts):
        if not parts or parts[0] not in ("scripts", "research"):
            return
        for i in range(1, len(parts) + 1):
            yield "/".join([*parts[:i], "__init__.py"])
        yield "/".join(parts) + ".py"

    for node in ast.walk(ast.parse(raw, filename=key)):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield from expand(alias.name.split("."))
        elif isinstance(node, ast.ImportFrom):
            pkg = key.split("/")[: -node.level] if node.level else []
            parts = pkg + (node.module.split(".") if node.module else [])
            yield from expand(parts)
            for member in node.names:
                yield from expand([*parts, member.name])


def snapshot():
    files = research()
    pinned = list_base()

    def include(key):
        f = ROOT / key
        if key not in pinned or f.is_symlink() or f.resolve() != f:
            raise ValueError("Not pinned " + key)
        payload = f.read_bytes()
        object_id = hashlib.sha1(
            b"blob " + str(len(payload)).encode() + b"\0" + payload, usedforsecurity=False
        ).hexdigest()
        if pinned[key] != object_id:
            raise ValueError("Modified base " + key)
        files[key] = payload

    for key in sorted(STATIC | {s for s in pinned if s.startswith("src/funatlas/")}):
        include(key)
    queue = {k for k in files if k.endswith(".py")}
    while queue:
        name = queue.pop()
        for key in dependencies(name, files[name]):
            if key not in files and key in pinned:
                include(key)
                queue.add(key)
    return files


def write(path, body):
    if path.is_symlink():
        raise ValueError("Refuse output symlink")
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_bytes(body)


def pack(files):
    buffer = io.BytesIO()
    with ZipFile(buffer, "w", compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for key, body in sorted(files.items()):
            item = ZipInfo(NAME + "/" + key, (2026, 12, 17, 0, 0, 0))
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            archive.writestr(item, body, compress_type=ZIP_DEFLATED, compresslevel=9)
    return buffer.getvalue()


def refresh(path, payload, additions):
    """Changing bytes and admitting new public paths are distinct operations."""

    def names(raw):
        return {line.split("  ", 1)[1] for line in raw.decode().splitlines()}

    if path.is_symlink():
        raise ValueError("Refuse linked manifest")
    existing = names(path.read_bytes()) if path.is_file() else set()
    extra = names(payload) - existing
    if extra != set(additions):
        raise ValueError("Review and name all new public files with --admit " + repr(sorted(extra)))
    write(path, payload)


def intro(body):
    """Move relative Markdown links in the local introduction to the packet root."""

    def rebase(found):
        ref = found[1]
        if ref.startswith("https://"):
            return found[0]
        target = (BASE / ref).resolve().relative_to(ROOT)
        return "](" + target.as_posix() + ")"

    return re.sub(r"\]\(([^)]+)\)", rebase, body.decode()).encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--manifest", action="store_true", help="Refresh public research file checksums"
    )
    parser.add_argument("--out", type=Path, help="Build a portable zip")
    parser.add_argument(
        "--admit", action="append", default=[], help="One reviewed new relative path for --manifest"
    )
    parser.add_argument("--artifacts", type=Path, help="Include the standalone HTML and PDF")
    options = parser.parse_args()
    if not options.out and not options.manifest:
        parser.error("Choose an output")
    if options.admit and not options.manifest:
        parser.error("Use --admit only with --manifest")
    files = snapshot()
    key = LAB + "/SHA256SUMS"
    if options.manifest:
        refresh(ROOT / key, files[key], options.admit)
    if options.out:
        if options.out.suffix != ".zip":
            parser.error("Use a zip file")
        if (ROOT / key).read_bytes() != files[key]:
            raise ValueError("Stale manifest")
        files["START-HERE.md"] = intro(files[LAB + "/START-HERE.md"])
        if options.artifacts:
            from .viewer.build import assemble

            for ext in (".html", ".pdf"):
                path = options.artifacts / (NAME + ext)
                if path.is_symlink() or not path.is_file():
                    raise ValueError("Missing report")
                body = path.read_bytes()
                if ext == ".html" and body != assemble().encode():
                    raise ValueError("Stale reader")
                if ext == ".pdf" and not body.startswith(b"%PDF-"):
                    raise ValueError("Missing PDF")
                files[path.name] = body
        files["SHA256SUMS"] = checksum(files)
        raw = pack(files)
        write(options.out, raw)
        print("Entries", len(files), "bytes", len(raw), "SHA-256", sha(raw))


if __name__ == "__main__":
    main()

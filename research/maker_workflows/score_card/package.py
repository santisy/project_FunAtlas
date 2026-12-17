"""Build a deterministic scoreboard archive, then replay it without the application installed."""

import io
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from research.maker_workflows.architecture.common import HERE, check, read, save_bytes, sha
from research.maker_workflows.architecture.observations import DEST

from .extract import OUT, ROOT


def build():
    files = {key: (OUT / key).read_bytes() for key in ("results.json", "votes.csv", "verify.py")}
    files["README.md"] = Path(__file__).with_name("guide.md").read_bytes()
    files["protocol.md"] = (HERE / "protocol.md").read_bytes()
    roles = read(DEST / "roles.json")
    evidence = read(DEST / "analysis.json")
    meta = dict(
        protocol=roles["lock"],
        roles=roles["sha256"],
        allocation=roles["checked"],
        source_grades=evidence["raw"],
        result=sha((DEST / "analysis.json").read_bytes()),
        original_score_code=sha((HERE / "outcomes.py").read_bytes()),
        release="FunAtlas frozen player edition",
        recorded="17 December 2026",
    )
    files["study.json"] = (json.dumps(meta, indent=2, sort_keys=True) + "\n").encode()
    files["SHA256SUMS"] = "".join(
        f"{sha(body)}  {key}\n" for key, body in sorted(files.items())
    ).encode()
    buf = io.BytesIO()
    with ZipFile(buf, "w") as z:
        for key, data in sorted(files.items()):
            entry = ZipInfo(key, (2026, 12, 17, 0, 0, 0))
            entry.external_attr = 0o100644 << 16
            z.writestr(entry, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    bundle = buf.getvalue()
    with tempfile.TemporaryDirectory() as tmp:
        with ZipFile(io.BytesIO(bundle)) as z:
            check(sorted(z.namelist()) == sorted(files) and z.testzip() is None, "Archive failure")
            z.extractall(tmp)
        subprocess.run(["sha256sum", "--check", "SHA256SUMS"], cwd=tmp, check=True, env={})
        subprocess.run([sys.executable, "-I", "-S", "verify.py"], cwd=tmp, check=True, env={})
    save_bytes(ROOT / "FunAtlas-Decision-Audit.zip", bundle)
    print("Archive", len(bundle), sha(bundle))


if __name__ == "__main__":
    build()

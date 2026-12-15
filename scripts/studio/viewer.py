"""Check the single-file viewer in a private browser namespace, with no account or network."""

import argparse
import json
import os
from hashlib import sha256
from pathlib import Path

from .isolation import binary, inside, isolate
from .play import MODULES

SUITE = Path(__file__).with_suffix(".cjs")


def run(html, out):
    out.mkdir(parents=True, mode=0o700, exist_ok=False)
    browsers = Path(
        os.environ.get("PLAYWRIGHT_BROWSERS_PATH", str(Path.home() / ".cache/ms-playwright"))
    )
    mounts = [
        (html, "/game/FunAtlas-v0.2.html"),
        (binary("node"), "/opt/bin/node"),
        (SUITE, "/qa/viewer.cjs"),
        (MODULES, "/qa/node_modules"),
        (browsers, "/browsers"),
    ]
    prefix = isolate(mounts, [(out, "/output")], {"PLAYWRIGHT_BROWSERS_PATH": "/browsers"})
    inside(prefix, "node", "/qa/viewer.cjs", timeout=125)
    receipt = out / "viewer.json"
    result = json.loads(receipt.read_bytes())
    result["asset_sha256"] = sha256(html.read_bytes()).hexdigest()
    result["suite_sha256"] = sha256(SUITE.read_bytes()).hexdigest()
    receipt.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: result[k] for k in ["browser", "failures", "passed"]}))
    if not result["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("html", type=Path)
    p.add_argument("--out", required=True, type=Path)
    a = p.parse_args()
    run(a.html, a.out)

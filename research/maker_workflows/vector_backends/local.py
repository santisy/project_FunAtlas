"""Run the embedded benchmark without network, home, project files or credentials."""

import argparse
import json
import subprocess

from research.maker_workflows.architecture.common import check, digest, fingerprint, read, save

from .workload import DATA, HERE, OUT


def run(rep, pilot):
    check(
        read(OUT / "material.json") == {p.name: fingerprint(p) for p in DATA.iterdir()},
        "Bad inputs",
    )
    check(
        (OUT / "dependencies.txt").read_bytes() == (HERE / "lance-requirements.txt").read_bytes(),
        "Environment drift",
    )
    args = [
        "/usr/bin/bwrap",
        "--die-with-parent",
        "--unshare-all",
        "--new-session",
        "--clearenv",
        "--dev",
        "/dev",
        "--proc",
        "/proc",
        "--tmpfs",
        "/tmp",
    ]
    for src, dst in (
        ("/usr", "/usr"),
        ("/lib", "/lib"),
        ("/lib64", "/lib64"),
        ((OUT / "venv").resolve(), "/venv"),
        (DATA.resolve(), "/in"),
        ((HERE / "bench.py").resolve(), "/code/bench.py"),
        ((HERE / "embedded.py").resolve(), "/code/run.py"),
    ):
        args += ["--ro-bind", str(src), dst]
    for key, value in dict(
        HOME="/tmp",
        PATH="/usr/bin:/bin",
        LANG="C.UTF-8",
        OPENBLAS_NUM_THREADS=1,
        TOKIO_WORKER_THREADS=1,
        RAYON_NUM_THREADS=1,
        LANCE_CPU_THREADS=1,
        LANCE_IO_THREADS=1,
    ).items():
        args += ["--setenv", key, str(value)]
    args += [
        "--chdir",
        "/code",
        "--",
        "/venv/bin/python",
        "-B",
        "/code/run.py",
        str(rep),
        "pilot" if pilot else "all",
    ]
    result = subprocess.run(
        args, env={}, stdin=subprocess.DEVNULL, check=True, stdout=subprocess.PIPE, timeout=1500
    )
    payload = json.loads(result.stdout)
    name = "lance-pilot" if pilot else "lance"
    save(OUT / f"{name}-{rep}.json", payload)
    print(name, rep, digest(payload["ranks"]), payload["meta"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("rep", type=int, choices=(0, 1))
    parser.add_argument("--pilot", action="store_true")
    options = parser.parse_args()
    run(options.rep, options.pilot)

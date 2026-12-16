"""Capture a silent offline walkthrough and a spoiler-free still from a verified archive."""

import argparse
import bisect
import os
import shutil
import subprocess
from itertools import pairwise
from pathlib import Path
from tempfile import TemporaryDirectory

from ..arena_run import save
from ..arena_site import read, sha
from ..diner_check import BROWSER_ENV
from ..host import verify
from ..isolation import ROOT
from .domain import GOAL, HERE, artwork, paths
from .release import verify_release
from .site import render, verified_studies

PRIVATE = ROOT / ".cache/v04/trials"
FPS = 25


def demonstration(first, second):
    """Use the same staged sequence on both decks. Scoring ignores the tool assignment."""

    def rank(path):
        totals = [c["skies"]["733"][path]["km"] for c in (first, second)]
        uses = 0
        for chart in (first, second):
            selected = artwork(chart, 733, path[:2])[int(path[2])]
            uses += any(
                artwork(chart, 733, path[:i])[int(path[i])] == selected for i in range(3, 6)
            )
        return (
            min(totals) < GOAL <= max(totals),
            uses,
            len(set(path)),
            sum(a != b for a, b in pairwise(path)),
            -sum(abs(value - GOAL) for value in totals),
        )

    return max((path for path in paths() if len(path) == 6), key=rank)


def encode(ffmpeg, folder, capture, movie):
    # A Chromium screencast emits frames only when something changes. Hold each
    # frame until the next browser timestamp and cap the final runtime at 42 s.
    times = capture["frames"]
    raw = capture["lastStamp"] - times[0]
    seconds = min(42, raw)
    verify(25 <= seconds <= 45 and len(times) > 100, "Incomplete browser recording")
    count = round(seconds * FPS)
    command = [
        str(ffmpeg),
        "-nostdin",
        "-v",
        "error",
        "-threads",
        "1",
        "-filter_threads",
        "1",
        "-f",
        "image2pipe",
        "-framerate",
        str(FPS),
        "-vcodec",
        "mjpeg",
        "-i",
        "pipe:0",
        "-an",
        "-vf",
        "scale=1600:900:in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p",
        "-c:v",
        "libx264",
        "-threads",
        "2",
        "-crf",
        "17",
        "-preset",
        "veryfast",
        "-colorspace",
        "bt709",
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        "-movflags",
        "+faststart",
        "-metadata",
        "title=FunAtlas | Sky Post offline demo",
        str(movie),
    ]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as process:
        previous = -1
        assert process.stdin
        for index in range(count):
            t = times[0] + index * raw / count
            frame = bisect.bisect_right(times, t) - 1
            if frame != previous:
                data = (folder / f"{frame:05}.jpg").read_bytes()
                previous = frame
            process.stdin.write(data)
        process.stdin.close()
        verify(process.wait(timeout=90) == 0, "H.264 encoding failed")
    subprocess.run(
        [
            ffmpeg,
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            "-threads",
            "1",
            "-i",
            movie,
            "-f",
            "null",
            "-",
        ],
        check=True,
        timeout=90,
    )
    return count / FPS, [
        {"time": round((c["at"] - times[0]) * seconds / raw, 2), "caption": c["text"]}
        for c in capture["chapters"]
    ]


def produce(out, ffmpeg):
    os.umask(0o077)
    results = verify_release()
    studies = verified_studies()
    game = studies[0]
    offline, _ = render(studies, False)
    bundle = sha(offline.encode())
    verify(
        all(r["offlineSHA"] == bundle for r in results["browsers"].values()),
        "Recording differs from the browser-tested release",
    )
    chosen = demonstration(*(s["final"]["chart"] for s in game["sides"]))
    out.mkdir(parents=True, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if k in BROWSER_ENV}
    env.setdefault("NODE_PATH", str(ROOT / "eval/v02/node_modules"))
    with TemporaryDirectory(dir=out.parent) as temp:
        folder = Path(temp)
        (folder / "study.html").write_text(offline)
        shutil.copyfile(HERE / "promo.html", folder / "promo.html")
        shutil.copyfile(ROOT / "brand/funatlas-wordmark-dark.svg", folder / "wordmark.svg")
        subprocess.run(
            ["node", str(HERE / "promo.cjs"), str(folder), chosen], env=env, check=True, timeout=100
        )
        capture = read(folder / "frames.json")
        movie = folder / "sky-post.mp4"
        length, chapters = encode(ffmpeg, folder, capture, movie)
        preview = folder / "sky-post.webp"
        subprocess.run(
            [
                ffmpeg,
                "-nostdin",
                "-v",
                "error",
                "-threads",
                "1",
                "-filter_threads",
                "1",
                "-ss",
                str(max(0, chapters[0]["time"] - 0.2)),
                "-i",
                movie,
                "-t",
                "5.8",
                "-an",
                "-vf",
                "fps=12,scale=800:450:flags=lanczos",
                "-c:v",
                "libwebp_anim",
                "-q:v",
                "74",
                "-loop",
                "0",
                preview,
            ],
            check=True,
            timeout=90,
        )
        files = {}
        for asset in (movie, folder / "sky-post.png", preview):
            files[asset.name] = {"bytes": asset.stat().st_size, "sha256": sha(asset.read_bytes())}
            asset.replace(out / asset.name)
        save(
            out / "recording.json",
            {
                "archive": bundle,
                "study": game["id"],
                "demoVote": "Both equally",
                "serverRequests": 0,
                "kind": "Staged offline demonstration. No human feedback.",
                "selection": "Same buttons in the two decks, preferring a different outcome without using the treatment label.",
                "browser": capture["version"],
                "size": [1600, 900],
                "fps": FPS,
                "seconds": length,
                "buttonPositions": [int(i) + 1 for i in chosen],
                "endings": capture["endings"],
                "checkedStep": capture["checkedStep"],
                "chapters": chapters,
                "files": files,
            },
        )
        print(out, length, "seconds", files)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=PRIVATE / "promo")
    parser.add_argument("--ffmpeg", type=Path)
    args = parser.parse_args()
    binary = args.ffmpeg or next((PRIVATE / "codec/imageio_ffmpeg/binaries").glob("ffmpeg-*"), None)
    if binary is None:
        parser.error("Specify a local ffmpeg with libx264 and libwebp_anim")
    produce(args.out.resolve(), binary.resolve())

"""Verify paired build provenance and assemble the self-contained Wispwood playtest."""

import argparse
import json
import re
from hashlib import sha256
from pathlib import Path

from funatlas.studio.mcp import TOOLS

from .host import digest, verify
from .isolation import ROOT
from .portable import b64, hashes

UI = Path(__file__).with_name("arena")
BASE = ROOT / "eval/v03"
RESULTS = ROOT / "docs/v03/results"
SLOTS = ("slot-1", "slot-2")
ART = ("scene.png", "hero.png", "cards.png")
WEB_ART = ROOT / "eval/v02/web"
FILES = ("index.html", "verify.cjs", "paths.json")
NAME = "FunAtlas-Wispwood-replication.html"
DISCOVERY = {"list_mcp_resources", "list_mcp_resource_templates"}
IMAGE = re.compile(r"assets/(?:scene|hero|cards)\.png")
SCRIPT = re.compile(r"<script(?:\s[^>]*)?>(.*?)</script\s*>", flags=re.I | re.S)


def sha(data):
    return sha256(data).hexdigest()


def read(file):
    return json.loads(file.read_bytes())


def web_art(*, diner=False):
    """Check both the exact shared references and each versioned WebP."""
    base = ROOT / "eval/diner" if diner else BASE
    derivatives = base / "web" if diner else WEB_ART
    manifest = read(derivatives / "manifest.json")
    for name in ART:
        stem = Path(name).stem
        record = manifest[stem]
        data = (derivatives / (stem + ".webp")).read_bytes()
        verify(sha((base / "assets" / name).read_bytes()) == record["png"], "Stale web art")
        verify(sha(data) == record["webp"], "Changed web art")
        yield "assets/" + name, f"/art/{stem}-{record['webp'][:16]}.webp", data


def verified_assets(protocol, base=BASE, *, prompts=None):
    material = {}
    frames = [
        {"type": "text", "text": ((prompts or base) / "brief.txt").read_text(), "text_elements": []}
    ]
    verify(digest(frames[0]["text"]) == protocol["instruction_sha256"], "Changed brief")
    files = {r["path"]: r for r in protocol["assets"]}
    verify(len(files) == 3, "Expected three references")
    for file in ART:
        name = "assets/" + file
        data = (base / name).read_bytes()
        verify(files[name]["sha256"] == sha(data), "Changed input artwork")
        material[name] = "data:image/png;base64," + b64(data)
        frames.append({"type": "localImage", "path": "/game/" + name})
    verify(digest(frames) == protocol["input_sha256"], "Changed input sequence")
    return material


def calls(events, enabled):
    successes = []
    for e in events:
        if e["kind"] != "mcpToolCall":
            continue
        if e["server"] == "codex" and e["tool"] in DISCOVERY:
            continue
        verify(enabled and e["server"] == "funatlas" and e["tool"] in TOOLS, "Unexpected tool")
        if e["status"] == "completed" and not e["error"]:
            successes.append(e["tool"])
    verify(bool(successes) == enabled, "Access alone is not usage")
    return successes


def build_record(game, successes):
    """Use the same byte representation in the pilot and the complete trial."""
    data = (game / "index.html").read_bytes()
    return dict(
        html=data.decode(), used=bool(successes), successes=len(successes), sha256=sha(data)
    )


def audit(pair):
    protocol = read(pair / "protocol.json")
    common = protocol["common"]
    limits = common["limits"]
    verify(common["isolated"] and common["prior_threads"] == common["prior_turns"] == 0, "History")
    verify(protocol["order_randomized"] and len(protocol["arms"]) == 2, "Invalid pairing")
    art = verified_assets(protocol)
    builds, ids, inputs = [], set(), set()
    for name, arm in zip(SLOTS, protocol["arms"], strict=True):
        folder = pair / name
        receipt = read(folder / "receipt.json")
        ids.add(receipt["thread_sha256"])
        inputs.add(receipt["reported_input_sha256"])
        verify(receipt["status"] == "completed" and receipt["common"] == common, "Incomplete run")
        verify(receipt["input_sha256"] == protocol["input_sha256"], "Input mismatch")
        verify(all(receipt[k] == arm[k] for k in ("tools", "thread_sha256")), "Changed context")
        verify(receipt["seconds"] <= limits["seconds"], "Time limit exceeded")
        verify(receipt["usage"]["outputTokens"] <= limits["output_tokens"], "Over budget")
        verify(receipt["calls"]["userMessage"] == limits["agent_turns"] == 1, "Extra input")
        verify(receipt["calls"].get("commandExecution", 0) <= limits["command_calls"], "Commands")
        enabled = bool(arm["tools"])
        verify(not enabled or arm["tools"] == {"funatlas": sorted(TOOLS)}, "Unexpected services")
        events = [json.loads(line) for line in (folder / "events.jsonl").read_text().splitlines()]
        verify(
            sum(e["kind"] == "mcpToolCall" for e in events)
            == receipt["calls"].get("mcpToolCall", 0),
            "Call count mismatch",
        )
        verify(
            [e["content_sha256"] for e in events if e["kind"] == "userMessage"]
            == [receipt["reported_input_sha256"]],
            "Message mismatch",
        )
        successes = calls(events, enabled)
        output = {f["path"]: f for f in read(folder / "output.json")}
        verify(all(output[f["path"]] == f for f in protocol["assets"]), "Changed output artwork")
        game = folder / "game" if (folder / "game").is_dir() else BASE / "builds" / name
        for filename in FILES:
            verify(
                sha((game / filename).read_bytes()) == output[filename]["sha256"], "Changed game"
            )
        builds.append(build_record(game, successes))
    verify(sum(b["used"] for b in builds) == 1, "Exactly one treatment required")
    verify(len(ids) == 2 and len(inputs) == 1, "Requires independent contexts with identical input")
    verify(builds[0]["sha256"] != builds[1]["sha256"], "Duplicate game")
    return art, builds


# Automatic focus belongs to the player. A read-only replay must leave it on the seek controls.
END_FOCUS = "$('#replay').focus({preventScroll:true});"


def short_viewer(shell):
    """Compile the one-round wording without changing the archived viewer digests."""
    changes = [
        (
            "  function select(letter, focus = false) {",
            "  const guide = roundTools({payload, build, byId, current: () => current});\n"
            "  function select(letter, focus = false) {",
        ),
        (
            "    frame.srcdoc = build(letter).html.replace(",
            "    frame.srcdoc = guide(letter, build(letter).html).replace(",
        ),
        ("advice(card,run.critique);", (UI / "quick-report.js").read_text()),
        (
            "const scope=report.diner?",
            "const check=linked&&side(linked).decisionCheck;\n      const scope=report.diner?",
        ),
        ('(recovery?"A later search', '(check?.summary || "") + (recovery?"A later search'),
        (
            "const review=run?.reviewQuestion?",
            "const review=run?.reviewQuestion && !check?.conflict?",
        ),
        (
            "const html=build.html.replace(",
            "const html=build.html.replace(" + json.dumps(END_FOCUS) + ', "").replace(',
        ),
        (
            'const title = report.diner ? "Midnight Noodle Club"',
            'const title = report.diner ? "Midnight Noodle Club · One Round"',
        ),
        (
            'brand.querySelector("small").replaceWith(alternate);',
            'brand.querySelector("small").className = "round-info";',
        ),
        ("${stage} ${run.stage} · ", "Single round · "),
        ("${stage} ${s.stage} · ", ""),
        (
            "Only the original route continued to the end.",
            "Compare the immediate results of the two choices.",
        ),
        (
            '"Both games use the same display fixes for narrow screens. The game scripts are unchanged."',
            '`All ${data.tree.won + data.tree.lost} legal sequences on seed 733 ended in ${Object.keys(data.tree.lengths).join(" or ")} plays. ${data.tree.won} won and ${data.tree.lost} lost. These counts do not estimate a human win rate.`',
        ),
        (
            'fold("Counter and control checks",raw(data.controls),code(report.displayCSS))',
            'fold("Round length and control checks",raw(data.tree),raw(data.controls))',
        ),
    ]
    for old, new in changes:
        verify(shell.count(old) == 1, "Unmatched one-round viewer template")
        shell = shell.replace(old, new)
    return shell


def render(art, builds, *, review=None):
    # The archived shell is part of the signed-off experimental inputs.
    shell = (UI / ("playtest.js" if review else "shell.js")).read_text()
    if review:
        shell = (
            (UI / "replay.js").read_text() + "\n" + (UI / "timeline.js").read_text() + "\n" + shell
        )
    single = bool(review and review.get("single"))
    if single:
        shell = (UI / "quick-tools.js").read_text() + "\n" + short_viewer(shell)
    style = (UI / "shell.css").read_text()
    connect = "'self'" if review and review["online"] else "'none'"
    scripts = [shell]
    guide_script = (UI / "quick-guide.js").read_text() if single else None
    if guide_script:
        scripts.append(guide_script)
    replay = None
    if review and any(s.get("playthrough") for s in review["sides"]):
        replay = (UI / "replay-frame.js").read_text()
        scripts.append(replay)
    for build in builds:
        for html in (build["html"], build.get("draft")):
            if not html:
                continue
            verify(set(IMAGE.findall(html)) == set(art), "Use literal artwork paths in each game")
            for script in SCRIPT.findall(html):
                original = IMAGE.sub(lambda m: art[m[0]], script)
                scripts.append(original)
                if single and "draft" in build and END_FOCUS in original:
                    scripts.append(original.replace(END_FOCUS, "", 1))
    # The parent and its two sandboxed srcdoc children share this allowlist.
    policy = (
        f"default-src 'none'; script-src {hashes(scripts)}; style-src 'unsafe-inline'; "
        "img-src data:; media-src data:; frame-src 'self' about:; base-uri 'none'; "
        f"form-action 'none'; connect-src {connect}; object-src 'none'; worker-src 'none'"
    )
    diner = bool(review and review.get("diner"))
    if review and review.get("studio") and review["online"]:
        art = {name: url for name, url, _ in web_art(diner=diner)}
    payload = {"art": art, "games": builds, "id": digest([b["sha256"] for b in builds])}
    if review:
        style += (UI / "playtest.css").read_text()
        payload["review"] = review
        if replay:
            payload["replay"] = replay
    if single:
        payload.update(guideScript=guide_script, guideCSS=(UI / "quick-guide.css").read_text())
    encoded = json.dumps(payload, separators=(",", ":")).replace("<", r"\u003c")
    html = (UI / "index.html").read_text()
    if single:
        durations = sorted({k for r in review["sides"] for k in r["tree"]["lengths"]})
        duration = " or ".join(durations)
        html = html.replace("</header>", (UI / "quick-tools.html").read_text() + "</header>")
        html = html.replace(
            "Switch anytime. Both games keep your place.", f"One round · {duration} plays each"
        ).replace("Wispwood · FunAtlas Playtest", "Wispwood · One Round · FunAtlas Playtest")
    if diner:
        html = html.replace("Wispwood", "Midnight Noodle Club").replace(
            "Lighting the lanterns", "Heating the broth"
        )
        style += (UI / "diner.css").read_text()
    if single:
        style += (UI / "quick-tools.css").read_text()
    return (
        html.replace("@CSP@", policy)
        .replace("@STYLE@", style)
        .replace("@SHELL@", shell)
        .replace("@PAYLOAD@", encoded)
    )


def page(pair=RESULTS):
    return render(*audit(pair))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--pair", type=Path, default=RESULTS)
    cli.add_argument("--out", type=Path, default=ROOT / "dist")
    args = cli.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / NAME
    target.write_text(page(args.pair))
    print(target.name, sha(target.read_bytes()))

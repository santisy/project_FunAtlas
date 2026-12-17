"""Run a local draft review with the same anonymous evidence contract as the earlier study."""

from time import perf_counter

from mcp import Client

from funatlas.studio import design_challenge, gateway, statement_index
from funatlas.studio.evidence_search import Finder
from research.maker_workflows.engine.agent_cases import call

from .challenge_plan import BASE, collect, originals
from .cohort import ROOT, immutable, read, require
from .pilot import opened
from .transfer_mcp import SOURCES, checked, exposures, fields
from .transfer_plan import tasks
from .transport import inspection


def service(lib):
    server = gateway.server(lib, None)
    server.remove_tool("consult_design")
    design_challenge.register(
        server, Finder(lib, statement_index.load(ROOT / "notes.f32", lib.pack))
    )
    return server


async def run():
    prior = read(SOURCES)
    draft = originals()
    focus = collect()
    data = {}
    timers = {}
    with opened() as lib:
        async with Client(service(lib)) as client:
            for q, t in exposures(tasks()).items():
                req = dict(genre=t["genre"], query=t["question"], draft=draft[q], critique=focus[q])
                old = prior[q]["A"]
                require(
                    fields(await checked(client, old["keys"], t["genre"])) == old["records"],
                    "Reference drift",
                )
                start = perf_counter()
                reply = await client.call_tool("challenge_design", {"request": req})
                timers[q] = round(1000 * (perf_counter() - start), 3)
                if reply.is_error:
                    record = dict(keys=[], records=[], identity=None, failed=True)
                else:
                    panel = reply.structured_content
                    page = panel["evidence"]
                    keys = await inspection(client, page, t)
                    require(
                        set(panel["behavior"] + panel["risk"]) == set(keys)
                        and len({r["document"] for r in page["observations"]}) == len(keys),
                        "Invalid challenge",
                    )
                    record = dict(
                        keys=keys,
                        records=fields(page["observations"]),
                        identity=panel["identity"],
                        behavior=panel["behavior"],
                        risk=panel["risk"],
                        failed=False,
                    )
                data[q] = dict(
                    request=req,
                    U=dict(records=[], keys=[]),
                    C=dict(records=[], keys=[]),
                    A=old,
                    D=record,
                )
    immutable(BASE / "source.json", data)
    if not (BASE / "ms.json").exists():
        immutable(BASE / "ms.json", timers)
    for a in "AD":
        print(
            a,
            "candidate reports",
            sum(len(r[a]["keys"]) for r in data.values()),
            "failures",
            sum(bool(r[a].get("failed")) for r in data.values()),
            flush=True,
        )
    return data


async def confirm(out):
    data = read(BASE / "source.json")
    log = {}
    with opened() as lib:
        async with Client(service(lib)) as client:
            for q, t in exposures(tasks()).items():
                log[q] = {}
                for arm in "AD":
                    src = data[q][arm]
                    edit = out[arm][q]
                    ids = edit["cite"]
                    keys = [src["keys"][i - 1] for i in ids]
                    require(len(set(keys)) == len(keys) <= 2, "Bad selection")
                    originals = await checked(client, keys, t["genre"])
                    require(
                        fields(originals) == [src["records"][i - 1] for i in ids],
                        "Citation text changed",
                    )
                    signature = None
                    if arm == "D" and not src["failed"]:
                        rev = dict(
                            identity=src["identity"],
                            action=edit["action"],
                            rationale=edit["rationale"],
                            final={k: edit[k] for k in ("proposal", "test")},
                            evidence=keys,
                            connection=edit["link"],
                        )
                        item = await call(
                            client,
                            "resolve_design_review",
                            request=data[q]["request"],
                            revision=rev,
                        )
                        require(
                            item["result"] == rev
                            and item["before"] == data[q]["request"]["draft"]
                            and await inspection(client, item["references"], t) == keys,
                            "Revision drift",
                        )
                        signature = item["identity"]
                    log[q][arm] = dict(keys=keys, receipt=signature)
    immutable(BASE / "verified.json", log)
    print("Verified", len(log), "reviews")

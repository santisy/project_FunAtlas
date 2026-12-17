"""Apply the decision rules to consensus grades. Passing a screen is not a deployment."""


def delta(result, metric, group=None):
    row = (result if group is None else result["strata"][group])["paired"][metric]
    return row["after"] - row["before"]


def evidence_gain(r):
    return delta(r, "direct") > 0 or (delta(r, "direct") == 0 and delta(r, "useful") > 0)


def design_checks(a, b):
    first = delta(a, "complete")
    follow = delta(b, "complete")
    return dict(
        gain=max(first, follow) > 0,
        retain_initial=first >= 0,
        retain_revision=follow >= 0,
        legal_initial=delta(a, "legal") >= 0,
        legal_revision=delta(b, "legal") >= 0,
    )


def risk_by_group(r):
    return {"unsupported_" + g: delta(r, "unsafe", g) <= 0 for g in ("target", "edit", "free")}


def evaluate(p):
    checks = {}
    r = p["confirm-source"]
    checks["initial_reader"] = dict(gain=evidence_gain(r), unsupported=delta(r, "unsafe") <= 0)
    for name in ("confirm", "replicate"):
        checks[name + "_design"] = design_checks(p[name + "-design"], p[name + "-followup"])
    for name in ("replicate", "bridge"):
        r = p[name + "-source"]
        checks[name + "_reader"] = dict(
            gain=evidence_gain(r),
            target_direct=delta(r, "direct", "target") >= 0,
            free_useful=delta(r, "useful", "free") >= 0,
            **risk_by_group(r),
        )
    r = p["answer-dev-source"]
    checks["witness_development"] = dict(
        target_direct=delta(r, "direct", "target") >= 0, **risk_by_group(r)
    )
    r = p["agent-source"]
    checks["client_rank_fusion"] = dict(
        gain=evidence_gain(r),
        free_useful=delta(r, "useful", "free") >= 0,
        unsupported=delta(r, "unsafe") <= 0,
        edited_unsupported=delta(r, "unsafe", "edit") <= 0,
    )
    r = p["semantic-source"]
    checks["client_semantic"] = dict(
        free_direct=delta(r, "direct", "free") > 0,
        free_useful=delta(r, "useful", "free") >= 0,
        total_direct=delta(r, "direct") >= 0,
        **risk_by_group(r),
    )
    a, b, c = (p["decision-" + k] for k in ("initial", "revision", "earlier"))
    checks["client_review"] = dict(
        **design_checks(a, b),
        updated=delta(b, "updated") >= 0,
        earlier_legal=delta(c, "legal") >= 0,
    )
    return {k: dict(passed=all(v.values()), checks=v) for k, v in checks.items()}

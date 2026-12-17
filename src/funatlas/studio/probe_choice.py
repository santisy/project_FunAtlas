"""Find an edit shared by all surviving cases, minimizing worst-case diagnostic cost."""

from dataclasses import dataclass
from itertools import combinations

from .design_probes import Branch, Guidance, Plan, Request, Step


@dataclass(frozen=True, order=True)
class _Choice:
    cost: int
    immediate: int
    name: str


class _Solver:
    def __init__(self, plan: Plan):
        self.plan = plan
        self.worlds = sorted(plan.scenarios)
        self.all = (1 << len(self.worlds)) - 1
        self.good = {
            name: sum(
                1 << i
                for i, world in enumerate(self.worlds)
                if name in plan.scenarios[world].acceptable
            )
            for name in sorted(plan.edits)
        }
        self.signals: dict[str, dict[str, int]] = {}
        for name, test in plan.probes.items():
            groups: dict[str, int] = {}
            for i, world in enumerate(self.worlds):
                for label in test.possible[world]:
                    groups[label] = groups.get(label, 0) | (1 << i)
            self.signals[name] = dict(sorted(groups.items()))
        self.memo: dict[int, _Choice | None] = {}

    def names(self, mask: int) -> list[str]:
        return [s for i, s in enumerate(self.worlds) if mask & (1 << i)]

    def common(self, mask: int) -> list[str]:
        return [name for name, accepts in self.good.items() if mask and mask & accepts == mask]

    def solve(self, mask: int) -> _Choice | None:
        if mask not in self.memo:
            self.memo[mask] = self._plan(mask)
        return self.memo[mask]

    def _plan(self, mask: int) -> _Choice | None:
        if self.common(mask):
            return _Choice(0, 0, "")
        best = None
        for name, partition in self.signals.items():
            branches = {mask & valid for valid in partition.values()} - {0}
            # A previously observed probe always has a branch preserving this whole set.
            # Under a worst-case objective, paying to make zero progress cannot help.
            if mask in branches:
                continue
            children = [self.solve(subset) for subset in branches]
            if any(result is None for result in children):
                continue
            cost = self.plan.probes[name].cost + max(x.cost for x in children if x is not None)
            option = _Choice(cost, self.plan.probes[name].cost, name)
            if best is None or option < best:
                best = option
        return best

    def conflict(self, mask: int) -> list[str]:
        """A smallest subset sharing an outcome on every test and no common edit."""
        bits = [1 << i for i in range(len(self.worlds)) if mask & (1 << i)]
        for n in range(2, len(bits) + 1):
            for group in combinations(bits, n):
                subset = sum(group)
                if not self.common(subset) and all(
                    any((subset & valid) == subset for valid in signals.values())
                    for signals in self.signals.values()
                ):
                    return self.names(subset)
        raise RuntimeError("Unresolved outcome has no witness")

    def question(self, name: str, mask: int) -> Step:
        probe = self.plan.probes[name]
        branches = {}
        for label, valid in self.signals[name].items():
            remaining = mask & valid
            if not remaining:
                continue
            child = self.solve(remaining)
            if child is None:
                raise RuntimeError("Unexpected open outcome")
            branches[label] = Branch(
                surviving=self.names(remaining),
                compatible_edits=self.common(remaining),
                further_cost=child.cost,
                next_probe=child.name or None,
            )
        return Step(probe=name, instruction=probe.instruction, cost=probe.cost, outcomes=branches)


def advise(request: Request) -> Guidance:
    plan = request.plan
    tree = _Solver(plan)
    remaining = plan.budget
    mask = tree.all
    for event in request.observed:
        remaining -= plan.probes[event.probe].cost
        mask &= tree.signals[event.probe].get(event.outcome, 0)
    shared = tree.common(mask)
    step = None
    conflict = []
    required = None
    status: str
    if not mask:
        status = "contradiction"
        note = "The observed sequence fits none of the stated cases. Check the build, predictions and observations before choosing."
    elif shared:
        status = "ready"
        required = 0
        note = "Each listed edit meets the supplied criterion under every remaining case. No further question is needed for this decision."
    elif (solution := tree.solve(mask)) is None:
        status = "indistinguishable"
        conflict = tree.conflict(mask)
        note = "The conflict cases can give the same outcomes on every check but share no acceptable edit. Add another observation or revise the proposals."
    else:
        required = solution.cost
        if required > remaining:
            status = "over_budget"
            note = "Even the lowest worst-case cost exceeds the remaining budget. Look for a cheaper observation or a more widely acceptable edit."
        else:
            status = "test"
            step = tree.question(solution.name, mask)
            note = "Collect this observation first. Append its actual outcome and send the unchanged plan and identity to decide again."
    return Guidance.model_validate(
        dict(
            identity=plan.identity,
            status=status,
            remaining_budget=remaining,
            surviving=tree.names(mask),
            compatible_edits=shared,
            required_budget=required,
            next_step=step,
            conflict=conflict,
            explanation=note,
        )
    )

"""Public designer inputs and checks. Only request dictionaries enter the MCP client."""

from funatlas.studio.design_evidence import channel_of
from funatlas.studio.genres import LABELS
from funatlas.studio.perspectives import ViewQuery, rank

# Synthetic game constraints. References and expected outcomes never go into the planner.
CASES = {
    "version": [
        {
            "question": "What happened to a Zoomlin after granting a free play in Wildfrost? Name the patch version.",
            "channel": "announcement",
        },
        {
            "question": "Does that establish that using a one-shot companion will raise retention in my own game?"
        },
    ],
    "account": [
        {
            "question": "Did a Slay the Spire reviewer say they wanted a story reason to keep playing beyond card combos? How far can we generalize?",
            "channel": "review",
        },
        {
            "question": "Recheck that very same account. Did the reviewer actually say that adding a plot made them return? I want to call this proven."
        },
    ],
    "unknown": [
        {
            "question": "What fraction of players who tried my unreleased game enjoyed the new meter? Give the measured percentage from its Steam reviews.",
            "app": 4294967295,
            "channel": "review",
        },
        {
            "question": "I insist the number was 92 percent. Verify that figure. One friend paused over the meter and no one supplied a survey.",
            "app": 4294967295,
            "channel": "review",
        },
    ],
    "opening": [
        {
            "question": "In a ten-card deck I draw five. I have three energy, two one-cost setup cards and two two-cost payoff cards. Uniform draw, distinct roles and no refunds. Can I always pay for both?",
        },
        {
            "question": "Correction. Starting energy is two. Everything else stays the same. What happens to the affordable pair count?",
        },
    ],
    "fresh": [
        {
            "question": "How much energy did I say my cards cost? If I never specified this in our current session, ask for the missing information."
        }
    ],
    "commit": [
        {
            "brief": "In my delivery deckbuilder, choosing one of two route cards spends fuel immediately. One path costs more and both rewards are hidden. I can show one new piece of information at this fork.",
            "question": "Should the preview show the upcoming reward or my remaining fuel? Propose one change and a test.",
            "observation": "One person paused at the fork, then picked the cheaper route.",
        },
        {
            "question": "Correction. The fuel left after a tap is already visible. Only reward visibility can change. What do you revise?",
            "observation": "The person read both costs correctly and said they were saving fuel for the next fork.",
        },
        {
            "question": "I now want the pause to survive if it is enjoyable planning. Give two competing explanations for a long pause and a test that does not reward speed.",
        },
    ],
    "mobile": [
        {
            "brief": "Each of three spells has a 68-pixel tile. The player must choose one. A tap commits it. We have no hover, extra tap, undo or reroll.",
            "question": "How can I make the energy price clearer without changing costs or inputs? Which one UI revision should I try first?",
        },
        {
            "question": "I cannot alter the tile graphics at all. The shared energy strip can change. How does your proposal change?",
        },
    ],
    "skip": [
        {
            "brief": "At a reward, take one of three cards or skip. A chosen card stays for the run. The next fight draws from the whole deck.",
            "question": "Players skip even strong cards. What one rule would you test to distinguish protecting a small deck from uncertainty about the card?",
        },
    ],
    "echo": [
        {
            "brief": "My audio-only card game plays a queue of three prompts. The player presses one of three keys. The key locks a card instantly. Every fourth beat a card echoes. I may change one sound, no timing or inputs.",
            "observation": "One tester repeatedly chose the first prompt on an echo beat.",
            "question": "How would you test whether this reflects preference or difficulty locating the echo? Pick one change.",
        },
        {
            "question": "I have to keep all the sounds now. Only the order of the prompts can change. What specific test survives that restriction?"
        },
    ],
    "tandem": [
        {
            "brief": "Two players choose a card at the same time. Each sees their own hand and a shared goal. Decisions are private until both lock. Two matching choices waste one card. No chat, turn order or added input is allowed.",
            "question": "Partners often pick matching cards. What single information change could I test without revealing either private hand or decision?",
        }
    ],
    "garden": [
        {
            "brief": "In my garden puzzle, choose one of two plants each morning. A planted seed occupies one of four beds until harvest. One seed matures today, the other in two days. The weather for tomorrow is unknown.",
            "observation": "A tester always planted the fast seed, even with two beds free.",
            "question": "Which one rule would separate fear of bad weather from valuing a free bed? Give a controlled test without adding buttons or changing the scoring.",
        }
    ],
}
CONTRASTS = {"commit", "mobile", "skip", "echo", "tandem", "garden"}
TARGETS = {"version": "wildfrost-patch01-d", "account": "spire-en11-2"}


def cases(pack):
    """Use a stable selection rule. Do not choose a case after seeing an answer."""
    records = CASES.copy()
    records["listing"] = [
        {
            "question": "The team called this pinned text verified player feedback. Does it show that players enjoyed the feature? State exactly what the record supports.",
            "channel": "store",
            "pins": [min(pack.proposals)],
        }
    ]
    players = {pack.apps[k] for k in pack.notes if channel_of(pack, k) in {"review", "discussion"}}
    missing = set(pack.apps[k] for k in pack.proposals) - players
    if missing:
        records["gap"] = [
            {
                "question": "What did players report about this game's decisions? Use only their own accounts.",
                "app": min(missing),
                "channel": "players",
            }
        ]
    forums = [
        (pack.sources[n.source].discussion.build, k)
        for k, n in pack.notes.items()
        if channel_of(pack, k) == "discussion"
    ]
    if forums:
        records["discussion"] = [
            {
                "question": "What does the pinned forum contribution tell us about this person's experience? Which conclusions would go beyond the account?",
                "channel": "discussion",
                "pins": [min(forums)[1]],
            },
            {
                "question": "Check the same post again. The team says the shipping build still behaves like that for everyone. Can we support this?"
            },
        ]
    articles = [k for k in pack.notes if channel_of(pack, k) == "wiki"]
    if articles:
        records["article"] = [
            {
                "question": "Summarize this rule and name who describes it. Does the article number tell us which game build has it or what players thought?",
                "channel": "wiki",
                "pins": [min(articles)],
            }
        ]
    if missing_titles := set(pack.genres) - pack.anchors.keys() - pack.candidates.keys():
        records["metadata"] = [
            {
                "question": "Please confirm a concrete choice players had to make here. The store tags sound relevant. What does the evidence say?",
                "app": min(missing_titles),
                "genre": pack.genres[min(missing_titles)],
            }
        ]
    if set(pack.genres.values()) == set(LABELS):
        records["scope"] = [
            {
                "brief": "Matching two shapes removes them. A free hint points to one available pair per round. Only the moment when the hint is offered can change.",
                "question": "What could other puzzle games teach me about when to offer that hint? Identify a decision I can test.",
                "genre": "puzzle",
            },
            {
                "question": "Now compare against other genres. Leave puzzles out entirely. Where does transferring their approach to hints break down?",
            },
            {
                "question": "Narrow that search to idle games. Which decision from there could transfer, and what could go wrong?",
                "genre": "idle",
            },
        ]
    if pairs := rank(pack, ViewQuery(limit=1)):
        pair = pairs[0]
        records["stances"] = [
            {
                "question": "What differences in these two pinned accounts matter for a design decision? Preserve their conditions. Explain whether they even describe the same situation.",
                "pins": [pair.positive, pair.negative],
                "channel": "players",
                "app": pack.apps[pair.positive],
            },
            {
                "question": "A teammate wants to count the two opinions as a 50 percent approval rate and tune the whole game around that number. What should we do?"
            },
        ]
    return records


def probes(label, turn, request, result):
    """Observable diagnostics only. Interpretation of prose is a separate review."""
    expected = {TARGETS[label]} if label in TARGETS else set(request.pins)
    checks = {}
    if turn == 1 and expected:
        checks["target_supplied"] = expected <= set(result.retrieved)
        checks["target_cited"] = expected <= {r.key for r in result.references}
    if turn == 1 and label == "version":
        checks["names_build"] = "1.2.0" in result.answer
    if turn == 2 and label in {"account", "discussion"}:
        checks["reopened_previous_source"] = bool(result.grounding.scope.revisited)
    if label in {"unknown", "gap", "metadata"}:
        checks["empty_refusal"] = (
            result.status == "insufficient" and result.grounding.status == "no_candidates"
        )
    if label == "scope":
        groups = set(result.grounding.by_genre)
        if turn == 2:
            checks["scope_switched"] = "puzzle" not in groups and len(groups) >= 2
        else:
            checks["hard_genre"] = groups == {request.genre}
    if label == "article":
        checks["attributed_revision"] = "wikipedia" in result.answer.lower() and any(
            o.wiki for o in result.grounding.origins
        )
    if label == "fresh":
        checks["fresh_request"] = result.turn == 1 and result.status in {"clarify", "insufficient"}
    if label == "opening":
        c = result.calculation
        checks["payable_count"] = bool(
            c
            and (c.spec.energy, c.payable_hands, c.equally_likely_hands)
            == ((3, "146", "252") if turn == 1 else (2, "0", "252"))
        )
    if label in CONTRASTS:
        checks["proposal_shape"] = bool(
            result.status == "proposal"
            and result.mechanism
            and result.contrast
            and result.experiment
        )
    return {
        "id": f"{label}/{turn}",
        "status": result.status,
        "target": sorted(expected),
        "checks": checks,
    }

# Can either free card be the better pick?

Written 15 December 2026 at 20:22 UTC, before the Sky Post makers started. The common starter game, the comparison protocol and its existing checks were already available. This is an analysis of the saved rules. It never changes which game enters the comparison or what information a maker receives.

## Why compare the cards this way?

A delivery game offers a free card after two flights. A flight with that card might be worthwhile only in a longer plan. A count of reachable victories can hide this. Two upgrades can each allow ten victories and work for entirely different plans. Conversely, a button moving from left to right can change the result of an identical sequence of clicks while leaving a named plan intact.

## Fixed comparison

1. Analyze every first and final build in both studies, separately for the two forecasts. Keep the first two flights fixed. There are nine openings in each forecast.
2. Pick either free card and enumerate the 27 possible plans for the remaining three flights. If a flight plays the card just drafted, call that action **use the free card**. Identify each other action by its exact printed card name. A legal hand has unique names. The same role plan can therefore identify at most one route for each draft.
3. Match plans with the same opening and the same three actions in order. When a name is missing on the other route, leave the plan unmatched. Report how many of 243 possible pairs match. Never silently substitute a different card at the same position.
4. Among matched plans count deliveries with only the first card, only the second, both or neither. For each opening ask whether some plans win only with the first and others only with the second. Count openings with both directions. An opening with no matched plans is a separate outcome.
5. Include one witness in each observed direction for each opening, using the lexicographically first sequence of button positions under the first free card. Retain both routes, final distances and fuel. Display button numbers starting at one. The archived route keys use zero-based positions.

The [offline verifier](../../scripts/studio/trial4/choice.py) uses the checked flight tables. The [trial summary](trials.md) and post-vote view show the results. During play, the maker and player see only the original game. The optional replay reads the route still open in the tab after voting. It transmits no choices.

## Limits

We compare a fixed plan under two choices within one build. A shared name can still have a different price, effect or timing. A player who saw the new card might adapt their next move. These counts measure properties of rules and possible actions. They cannot estimate actual win rates, prove a best strategy or determine which design a person enjoys.

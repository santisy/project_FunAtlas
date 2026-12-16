**The choice is when to refuel.** Glide now restores 2 fuel, Lift teaches a +1 km bonus to the next Glide, and Tailwind strengthens that bonus to +3 km. Storm Run keeps its 7 km burst for 3 fuel, preserving a competing strategy.

The recorded Step 3 draft made winning impossible after two Glides and Tailwind. I fixed that interaction and rejected displaying winning-route counts, which would reveal the solution.

**Reproduce on seed 733**

`pick1, pick1, pick1, pick3, pick1, pick2`

| Version | Result |
|---|---|
| Original | 21 km — lost |
| Revised | 22 km — delivered |

Both draft cards now have winning routes after every opening pair on both seeds. All 972 endings passed `node check.cjs`. Desktop and phone previews passed.

**Still worth testing with people:** whether players discover the Lift-to-Glide interaction early enough to recognize Tailwind's value.

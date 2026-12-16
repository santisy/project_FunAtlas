**I revised Balloon to reward a full tank.** It now spends all 9 fuel to fly 9 km. Previously, filling the tank left Balloon with a weak 2 km flight. This gives Fuel Stop a reason to compete with Express.

I kept the light-tank bonus and Bolt’s burst because both support distinct winning routes.

**Reproduce on seed 733**  
`pick1, pick3, pick1, pick3, pick2, pick3`

- First version — 20 km, delivery failed.
- Final version — 27 km, delivery succeeded.

No playtest report was available. Exhaustive testing found 63 additional winning routes per seed while preserving every previous win. Both seeds passed `node check.cjs`, and I checked the draft and a later flight in the browser.

**Worth testing with people:** Do players discover the full-tank opportunity naturally, or does Balloon’s third fuel condition make the draft harder to understand?

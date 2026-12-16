Implemented Sky Post in `route.js`.

**Hook:** An empty tank can be an advantage. Balloon rewards a light ship, while Bolt turns stored fuel into an 8 km burst.

**First decision:** Express spends all four starting fuel for immediate distance. Fuel Stop sacrifices distance to prepare for Bolt.

**Testing:** All 972 endings passed `node check.cjs`. Changing only the draft pick reversed 119 outcomes on the first seed and 74 on replay. Both requested screen sizes were inspected.

**Limitation:** FunAtlas was unavailable. Exhaustive testing establishes that both strategies can win, but cannot establish how readily first-time players discover them.

**Lift now creates a choice.** Fly 2 km without spending fuel, then give the next winged card a 2 km bonus. Spend it on Sprint immediately or save it for Tailwind. The illustrations help identify both cards.

I kept Glide’s refueling and the changing breeze because they reward planning. Tailwind now strengthens the next Glide by 3 km. Storm Run offers a 9 km burst for 4 fuel and recharges when fuel is low.

**Reproduce on seed 733**

`pick3, pick1, pick1, pick3, pick1, pick3`

| Version | Distance | Fuel | Result |
|---|---:|---:|---|
| Original | 21 km | 5 | Missed |
| Revised | 22 km | 6 | Delivered |

Every opening pair now has a winning route with either draft card on both seeds. `node check.cjs` passed, and desktop and phone previews confirmed the revised instructions. All original artwork, names and positions remain unchanged.

**Still worth testing with people:** Do first-time players recognize that they can save Lift’s bonus through the draft? Automated checks cannot establish that.

function route(seed, picks) {
  // The wind comes before the sun on the return run.
  const replay = seed === 1991;
  const cost = replay ? 6 : 5;
  const weather = replay ? [1, 0] : [0, 1];
  const names = ["Sun Ride", "Tailwind", "Balloon", "Fuel Stop", "Express", "Bolt"];
  const offers = [2, 5];
  const draft = picks.length === 2;
  const kept = offers[picks[2]];
  const flight = picks.length - Number(picks.length > 2);

  function hand(turn) {
    return [4, 3, turn < 2 ? weather[turn] : kept];
  }

  // Each pair gives the distance flown and the fuel left on landing.
  function fly(art, fuel) {
    switch (art) {
      case 0: return [4, Math.min(9, fuel + 1)];
      case 1: return fuel ? [5, fuel - 1] : [4, 0];
      case 2:
        // A full burn leaves the balloon light for the next flight.
        if (fuel === 9) return [9, 0];
        return [fuel <= 1 ? 5 : 2, Math.min(9, fuel + 4)];
      case 3: return [3, Math.min(9, fuel + 5)];
      case 4: return [fuel >= 4 ? 6 : 3, Math.max(0, fuel - 4)];
      case 5: return fuel >= cost ? [8, fuel - cost] : [2, fuel];
    }
  }

  let km = 0;
  let fuel = 4;
  for (let turn = 0; turn < flight; turn++) {
    const choice = picks[turn < 2 ? turn : turn + 1];
    const [distance, left] = fly(hand(turn)[choice], fuel);
    km += distance;
    fuel = left;
  }

  const balloon = "Burn 9 if full. Else gain up to 4.";
  const bolt = "8 km for " + cost + " fuel, else 2 for free.";
  const rules = {
    2: balloon,
    3: "Adds up to 5 fuel. Tank holds 9.",
    4: "6 km with 4+ fuel, else 3 km.",
    5: bolt
  };

  function prompt() {
    if (flight === 0) {
      return "After two flights, aim for 0–1 or 9 fuel for Balloon, " + cost + "+ for Bolt.";
    }
    if (flight === 1) {
      return "Balloon and Bolt come next. Watch how much fuel you leave.";
    }
    if (draft) {
      return "Balloon flies 5 km at 0–1 fuel, 2 km at 2–8, or 9 km at 9 (full).";
    }
    if (flight === 5) {
      return km >= 22 ? "The letter made it to the lighthouse!" :
        kept === 2 ? "Try Balloon on a full tank, then again on empty." :
          "Try filling up before a Bolt flight.";
    }
    if (flight === 4) {
      const best = Math.max(...hand(flight).map(art => fly(art, fuel)[0]));
      if (km + best < 22) {
        return kept === 2 ? "Get as close as you can. Next run, try Balloon at 9 fuel." :
          "Get as close as you can. Next run, save " + cost + " fuel for Bolt.";
      }
      return "You need " + (22 - km) + " km. Spare fuel adds no distance.";
    }
    if (kept === 2) {
      if (fuel === 9) return "Balloon burns the full tank for 9 km. On empty it flies 5 km.";
      return "Balloon flies 5 km at 0–1 fuel. A full tank buys 9 km.";
    }
    return "Express spends 4 fuel for 6 km. Bolt spends " + cost + " for 8 km.";
  }

  function note(art) {
    if (draft || flight === 4) return rules[art];
    const left = fly(art, fuel)[1];
    if (flight === 0) {
      if (art === 4) {
        return replay ? "Then Sun Ride adds 1 fuel." : "Then ride 4 km on empty.";
      }
      if (art === 1) return "Next Fuel Stop gets you to 8 fuel.";
      return "Then Express leaves " + fly(4, left)[1] + " fuel.";
    }

    // Preview a follow-up using the tank after this card, not the current one.
    let next;
    if (flight === 1) {
      next = left <= 1 || left === 9 ? 2 : left >= cost ? 5 : 4;
    } else if (art !== kept || (kept === 2 && (left === 9 || left === 0))) {
      next = kept;
    } else {
      next = 4;
    }
    return "Then " + names[next] + " flies " + fly(next, left)[0] + " km at " + left + " fuel.";
  }

  const arts = flight === 5 ? [] : draft ? offers : hand(flight);
  const cards = arts.map(art => ({name: names[art], art, note: note(art)}));
  return {km, fuel, tip: prompt(), cards};
}

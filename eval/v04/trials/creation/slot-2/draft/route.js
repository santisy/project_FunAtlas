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
      case 2: return [fuel <= 1 ? 5 : 2, Math.min(9, fuel + 4)];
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

  const balloon = "5 km at 0–1 fuel, else 2. +4 fuel.";
  const bolt = "8 km for " + cost + " fuel, else 2 for free.";
  const rules = {
    2: balloon,
    3: "Adds up to 5 fuel. Tank holds 9.",
    4: "6 km with 4+ fuel, else 3 km.",
    5: bolt
  };

  function prompt() {
    if (flight === 0) {
      return "In two flights, go light for Balloon (0–1 fuel) or save " + cost + " for Bolt.";
    }
    if (flight === 1) {
      return "Balloon and Bolt come next. Watch how much fuel you leave.";
    }
    if (draft) {
      return "At " + fuel + " fuel, Balloon flies " + fly(2, fuel)[0] +
        " km and Bolt " + fly(5, fuel)[0] + " km. Tank holds 9.";
    }
    if (flight === 5) {
      return km >= 22 ? "The letter made it to the lighthouse!" :
        kept === 2 ? "Try a Balloon ride right after Express." :
          "Try filling up before a Bolt flight.";
    }
    if (flight === 4) {
      const best = Math.max(...hand(flight).map(art => fly(art, fuel)[0]));
      if (km + best < 22) {
        return kept === 2 ? "Get as close as you can. Next run, try Balloon at 0–1 fuel." :
          "Get as close as you can. Next run, save " + cost + " fuel for Bolt.";
      }
      return "You need " + (22 - km) + " km. Spare fuel adds no distance.";
    }
    if (kept === 2) {
      return "Balloon flies 5 km at 0–1 fuel. Express burns up to 4 fuel.";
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
      next = left <= 1 ? 2 : left >= cost ? 5 : 4;
    } else if (art !== kept) {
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

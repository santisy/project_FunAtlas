function route(seed, picks) {
  // Card IDs are the panels on the illustrated sheet.
  const SUN = 0, WIND = 1, BALLOON = 2, STOP = 3, EXPRESS = 4, BOLT = 5;
  const names = ["Sun Sail", "Tailwind", "Balloon", "Fuel Stop", "Express", "Bolt"];
  const replay = seed === 1991;
  const burn = replay ? 3 : 4;
  const fill = replay ? 4 : 5;
  const towCost = 8;

  // On the second route the fuel stop comes early. Express can spend
  // the refill on flight four, but its lighter burn leaves more weight.
  const draft = [BALLOON, BOLT];
  const kept = draft[picks[2]];
  const hands = [
    [EXPRESS, SUN, STOP],
    [EXPRESS, WIND, SUN],
    draft,
    [EXPRESS, replay ? STOP : SUN, kept],
    [replay ? EXPRESS : SUN, replay ? SUN : STOP, kept],
    [EXPRESS, WIND, kept],
    []
  ];

  // Both the flight and its forecast use the tank at takeoff.
  function fly(art, tank, step) {
    const light = tank <= 2;
    let distance, change;
    switch (art) {
      case EXPRESS:
        distance = tank >= 7 ? 7 : tank >= 4 ? 5 : 3;
        change = -burn;
        break;
      case SUN:
        distance = 4;
        change = 1;
        break;
      case STOP:
        // Trade a load of fuel for a tow. The 9-fuel tank guarantees
        // a light takeoff afterward, even from a completely full tank.
        if (tank >= towCost) {
          distance = 7;
          change = -towCost;
        } else {
          distance = 2;
          change = fill;
        }
        break;
      case WIND:
        distance = (light ? 5 : 3) + (step === 5 ? 1 : 0);
        change = 2;
        break;
      case BALLOON:
        distance = light ? 7 : 3;
        change = 3;
        break;
      case BOLT:
        distance = tank >= 5 ? 8 : 2;
        change = tank >= 5 ? -5 : 0;
        break;
    }
    return { distance, left: Math.min(9, Math.max(0, tank + change)) };
  }

  let km = 0, fuel = 4;
  const step = picks.length;
  const takeoffs = [];
  for (let i = 0; i < step; i++) {
    if (i === 2) continue;
    takeoffs[i] = { km, fuel };
    const leg = fly(hands[i][picks[i]], fuel, i);
    km += leg.distance;
    fuel = leg.left;
  }

  // The last two hands can be forecast exactly. On a missed delivery,
  // trace back only as far as the last choice that could have saved it.
  function bestFinish(from, tank) {
    let best;
    for (const art of hands[from]) {
      const leg = fly(art, tank, from);
      const distance = leg.distance + (from === 5 ? 0 : bestFinish(from + 1, leg.left).distance);
      if (!best || distance > best.distance) best = { art, distance };
    }
    return best;
  }

  function tipForHand() {
    if (fuel >= towCost && hands[step].includes(STOP)) {
      return "Trade 8 fuel for a 7 km tow at Fuel Stop. Fly light next.";
    }
    switch (step) {
      case 0:
        return "Fuel adds weight. Fly light for Tailwind or load up for Express.";
      case 1:
        return "Next, Balloon flies best at 0–2 fuel and Bolt at 5 or more.";
      case 2:
        // Sun Sail can top up the tank before the stop on the first route.
        if ((replay ? fuel : fly(SUN, fuel, 3).left) >= towCost) {
          return "Bolt flies 8 km now. At 8+ fuel, Fuel Stop lets Balloon fly 7 km.";
        }
        return `With ${fuel} fuel, Balloon can fly ${fly(BALLOON, fuel, 3).distance} km and Bolt can fly ${fly(BOLT, fuel, 3).distance} km.`;
      case 3:
        if (!replay && hands[3].some(art => fly(art, fuel, 3).left >= towCost)) {
          return "Next, Fuel Stop adds up to 5 fuel. At 8+, trade 8 for a 7 km tow.";
        }
        return replay
          ? "Next come Express and Sun Sail. Tailwind returns on flight 5."
          : "Next come Sun Sail and Fuel Stop. Tailwind returns on flight 5.";
      case 4:
        return "Each note shows how far you could fly on your last flight.";
      case 5: {
        const need = 22 - km;
        const range = hands[5].map(art => fly(art, fuel, 5).distance);
        if (need > Math.max(...range)) {
          for (const i of [4, 3]) {
            const start = takeoffs[i];
            const best = bestFinish(i, start.fuel);
            if (start.km + best.distance >= 22) {
              return `${names[best.art]} on flight ${i} could have put ${start.km + best.distance} km in reach.`;
            }
          }
        }
        if (need <= Math.min(...range)) return "All three can deliver the mail. How far can you fly?";
        return `You need ${need} km. It's fine to land with an empty tank.`;
      }
      case 6:
        return km >= 22 ? "The mail is in!" : `The mail fell ${22 - km} km short.`;
    }
  }

  function noteForCard(art) {
    if (step === 2) {
      return art === BALLOON
        ? "7 km at 0–2 fuel, else 3. +3 fuel."
        : "8 km for 5 fuel, else 2 km free.";
    }
    if (step === 5) {
      switch (art) {
        case EXPRESS:
          return fuel >= 7 ? "7 or more fuel powers full speed." :
            fuel >= 4 ? "4–6 fuel gives a 5 km flight." : "Under 4 fuel, Express flies 3 km.";
        case WIND:
          return fuel <= 2 ? "Light enough for the 6 km wind." : "Over 2 fuel slows you in the wind.";
        case BALLOON:
          return fuel <= 2 ? "A light tank lifts you 7 km." : "Over 2 fuel weighs Balloon down.";
        case BOLT:
          return fuel >= 5 ? "Burn 5 fuel for the full burst." : "Below 5 fuel, coast for free.";
      }
    }

    // Show the next opportunity created by each landing, including
    // through the free draft. Never assume fuel beyond the tank cap.
    const tank = fly(art, fuel, step).left;
    let next;
    if (step === 0) {
      next = tank <= 2 ? WIND : EXPRESS;
    } else if (step === 1) {
      next = tank < 5 ? BALLOON : BOLT;
    } else if (step === 3) {
      next = kept;
    } else {
      next = bestFinish(5, tank).art;
    }
    const nextStep = step === 1 ? 3 : step + 1;
    const reach = fly(next, tank, nextStep).distance;
    // Keep the unit with its number on narrow cards.
    return `Next, ${tank} fuel. ${names[next]} ${reach}\u00a0km.`;
  }

  const cards = hands[step].map(art => ({ name: names[art], art, note: noteForCard(art) }));
  return { km, fuel, tip: tipForHand(), cards };
}

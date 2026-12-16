function route(seed, picks) {
  const breeze = seed === 733 ? 4 : 2;
  let km = 0, fuel = 4, flight = 1;
  let draft = null, boost = 0;

  // Only a flight uses up Lift or Tailwind. The free pick preserves it.
  function flightCards() {
    const sun = flight === breeze ? 1 : 0;
    const glide = {name: "Glide", art: 0, km: 3 + sun + boost, fuel: Math.min(2, 9 - fuel)};
    const sprint = {name: "Sprint", art: 4, km: fuel >= 2 ? 5 : 2, fuel: fuel >= 2 ? -2 : 0};
    let third;
    if (draft === null) {
      third = {name: "Lift", art: 2, km: fuel ? 4 : 2, fuel: fuel ? -1 : 0, boost: 1};
    } else if (draft === 0) {
      third = {name: "Tailwind", art: 1, km: 4, fuel: 0, boost: 3};
    } else {
      third = {name: "Storm Run", art: 5, km: fuel >= 3 ? 7 : 2, fuel: fuel >= 3 ? -3 : 0};
    }
    return [glide, sprint, third];
  }

  for (const pick of picks) {
    if (flight === 3 && draft === null) {
      draft = pick;
      continue;
    }
    const card = flightCards()[pick];
    km += card.km;
    fuel += card.fuel;
    boost = card.boost || 0;
    flight++;
  }

  if (flight === 6) {
    const tip = km >= 22 ? "The mail arrived in five flights." : "The mail fell short of 22 km.";
    return {km, fuel, tip, cards: []};
  }

  if (flight === 3 && draft === null) {
    const pair = breeze === 4 ? 11 : 10;
    const tip = boost
      ? "Lift still adds 1 km if you Glide right after this pick."
      : "Play Tailwind then Glide for " + pair + " km. Two full Storm Runs use 6 fuel.";
    const cards = [
      {name: "Tailwind", art: 1, note: "4 km free. Glide next for +3 km."},
      {name: "Storm Run", art: 5, note: "7 km for 3 fuel, else 2 km free."}
    ];
    return {km, fuel, tip, cards};
  }

  const [glide, sprint, third] = flightCards();
  const last = flight === 5;
  const sunny = flight === breeze;

  function glideNote() {
    if (boost && sunny) return (boost === 1 ? "Lift +1" : "Tailwind +3") + " km. Breeze +1 km.";
    if (boost) return boost === 1 ? "Lift adds 1 km now." : "Tailwind adds 3 km now.";
    if (sunny) return "The breeze adds 1 km now.";
    if (last) return "Fly without spending fuel.";
    if (fuel >= 7) return "The tank holds 9 fuel.";
    if (draft === 1) return fuel === 0 ? "Still 1 short of a full Storm Run." : "Enough for a 7 km Storm Run next.";
    return "The sun adds enough for Sprint.";
  }

  function sprintNote() {
    if (fuel < 2) return "Need 2 fuel for 5 km.";
    if (last) return "2 fuel buys the full 5 km.";
    const left = fuel + sprint.fuel;
    if (flight === 2) return "Leaves " + left + " fuel for later.";
    if (draft === 1 && left >= 3) return "Still enough for Storm Run.";
    if (left >= 2) return "Enough left to Sprint again.";
    return "Glide to refuel for Sprint.";
  }

  function thirdNote() {
    if (draft === null) return flight === 1 ? "Glide next for +1 km." : "Glide after the pick for +1 km.";
    if (draft === 0) return last ? "4 km without using fuel." : "Glide next for +3 km.";
    if (fuel < 3) return "Need 3 fuel for 7 km.";
    if (last) return "3 fuel buys the full 7 km.";
    if (fuel >= 6) return "Enough for two full runs.";
    if (fuel === 3) return "Empties the tank.";
    return "Leaves " + (fuel - 3) + " fuel. Glide adds 2.";
  }

  let tip;
  if (flight === 1) {
    tip = "A breeze adds 1 km to Glide on flight " + breeze + ". Plan when to refuel.";
  } else if (flight === 2) {
    tip = "Next, pick a new card. Storm Run costs 3 fuel for 7 km.";
  } else if (last) {
    const need = 22 - km;
    tip = need > Math.max(glide.km, sprint.km, third.km)
      ? "You need " + need + " km. No card can reach the post office this flight."
      : "Last flight. Fly " + need + " km or more. Spend any fuel you need.";
  } else if (boost) {
    tip = "Glide now to use the " + (boost === 1 ? "Lift" : "Tailwind") + " bonus. Any other flight loses it.";
  } else if (flight < breeze) {
    tip = "The breeze adds 1 km to Glide on flight 4, even with Tailwind.";
  } else if (draft === 0) {
    tip = "Tailwind adds 3 km only if you Glide right after it.";
  } else {
    tip = "Glide adds up to 2 fuel. Storm Run needs 3 fuel for 7 km.";
  }
  const cards = [glide, sprint, third].map(({name, art}, index) => ({
    name, art, note: [glideNote, sprintNote, thirdNote][index]()
  }));
  return {km, fuel, tip, cards};
}

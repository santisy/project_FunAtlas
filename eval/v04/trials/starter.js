/* The same runnable route goes to each maker in the revision study. */
function route(seed, picks) {
  const breeze = seed === 733 ? 4 : 2;
  let km = 0, fuel = 4, flight = 1, upgrade = null, wind = false;

  function hand() {
    if (flight === 3 && !upgrade) {
      return [
        {name: "Tailwind", art: 1, note: "Fly 4 km. Glide next for +2 km."},
        {name: "Storm Run", art: 5, note: "Fly 7 km for 3 fuel, else 2 km."}
      ];
    }
    const weather = flight === breeze;
    const glide = {
      name: "Glide", art: 0, note: wind ? "Tailwind adds 2 km." : "Save fuel for a longer sprint.",
      km: 3 + (wind ? 2 : 0) + (weather ? 1 : 0), fuel: 1
    };
    const fast = {
      name: "Sprint", art: 4, note: fuel >= 2 ? "Spend 2 fuel to fly 5 km." : "Need 2 fuel to fly 5 km.",
      km: fuel >= 2 ? 5 : 2, fuel: fuel >= 2 ? -2 : 0
    };
    const third = !upgrade
      ? {name: "Lift", art: 2, note: fuel ? "Spend 1 fuel to fly 4 km." : "Need 1 fuel to fly 4 km.",
         km: fuel ? 4 : 2, fuel: fuel ? -1 : 0}
      : upgrade === "Tailwind"
        ? {name: upgrade, art: 1, note: flight === 5 ? "Finish without using fuel." : "Glide next for 2 extra km.", km: 4, fuel: 0}
        : {name: upgrade, art: 5, note: fuel >= 3 ? "Spend 3 fuel to fly 7 km." : "Need 3 fuel to fly 7 km.",
           km: fuel >= 3 ? 7 : 2, fuel: fuel >= 3 ? -3 : 0};
    return [glide, fast, third];
  }

  for (const pick of picks) {
    const card = hand()[pick];
    if (flight === 3 && !upgrade) {
      upgrade = card.name;
    } else {
      km += card.km;
      fuel += card.fuel;
      wind = card.name === "Tailwind";
      flight++;
    }
  }
  let tip = "Pick one card to fly. Glide refills fuel for a longer Sprint.";
  if (flight < breeze) tip = "Glide gets 1 extra km on flight " + breeze + ". Save fuel for Sprint.";
  if (flight === breeze) tip = "The breeze adds 1 km to Glide on this flight.";
  if (wind && flight !== breeze) tip = "Tailwind adds 2 km to Glide on this flight.";
  if (flight === 5) tip = "Last flight. Reach 22 km. You can spend all your fuel.";
  if (flight === 3 && !upgrade) tip = "Replace Lift with a card for your last three flights.";
  if (flight === 6) tip = "Your five flights are complete.";
  const cards = flight === 6 ? [] : hand().map(({name, art, note}) => ({name, art, note}));
  return {km, fuel, tip, cards};
}

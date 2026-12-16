function route(seed, picks) {
  const breeze = seed === 733 ? 4 : 2;
  let km = 0, fuel = 4, flight = 1;
  let draft = null, lift = 0, wind = false;

  function offers() {
    return [
      {name: "Tailwind", art: 1, note: "4 km free. Glide next for +3 km."},
      {name: "Storm Run", art: 5, note: "9 km for 4 fuel, else 2 km +2 fuel"}
    ];
  }

  function glideNote() {
    if (wind && flight === breeze) return "Tailwind +3 and breeze +1.";
    if (wind) return "Tailwind adds 3 km.";
    if (flight === breeze) return "Breeze adds 1 km.";
    if (flight < breeze) return "Breeze adds 1 km on flight " + breeze + ".";
    if (flight === 5) return "Flies without fuel.";
    if (lift) return "Keeps the Lift bonus.";
    if (draft === "Tailwind") return "Fly after Tailwind for +3 km.";
    if (fuel === 3) return "Fills up for a 9 km Storm Run.";
    return "Gain fuel for Sprint or Storm Run.";
  }

  function sprintNote() {
    if (lift) return "Uses Lift for +" + lift + " km.";
    if (fuel < 2) return "Need 2 fuel for 5 km.";
    if (flight === 5) return "Full speed for 2 fuel.";
    if (fuel >= 4) return "Leaves fuel for another Sprint.";
    if (fuel === 3) return flight < 4 ? "Glide once to Sprint again." : "Leaves 1 fuel for the last leg.";
    return "Leaves the tank empty.";
  }

  function hand() {
    const glide = {
      name: "Glide", art: 0, note: glideNote(),
      km: 3 + (wind ? 3 : 0) + (flight === breeze ? 1 : 0), fuel: 1
    };
    const sprint = {
      name: "Sprint", art: 4, note: sprintNote(),
      km: (fuel >= 2 ? 5 : 2) + lift, fuel: fuel >= 2 ? -2 : 0
    };
    let third;
    if (!draft) {
      third = {
        name: "Lift", art: 2, km: 2, fuel: 0,
        note: lift ? "Raise the wing bonus to 4 km." : "Next card with wings gets +2 km."
      };
    } else if (draft === "Tailwind") {
      third = {
        name: draft, art: 1, km: 4 + lift, fuel: 0,
        note: flight < 5 ? "Glide next for 3 extra km." :
          lift ? "Uses Lift for +" + lift + " km." : "Flies without fuel."
      };
    } else {
      const charged = fuel >= 4;
      third = {
        name: draft, art: 5, km: charged ? 9 : 2, fuel: charged ? -4 : 2,
        note: charged ? "Spends 4 fuel for 9 km." :
          flight < 5 && fuel >= 2 ? "Powers a 9 km Storm Run next." : "Below 4 fuel, gain 2 instead."
      };
    }
    return [glide, sprint, third];
  }

  function tip() {
    if (flight === 6) return km >= 22 ? "Mail delivered!" : "The mail fell " + (22 - km) + " km short.";
    if (flight === 1) return "Lift adds 2 km to your next Sprint or Tailwind.";
    if (flight === 2) return lift
      ? "Sprint uses Lift now. Glide saves it and adds fuel for Storm Run."
      : "Up next, Tailwind flies free or Storm Run spends 4 fuel for 9 km.";
    if (!draft) return lift
      ? "Lift adds " + lift + " km to your next Sprint or Tailwind. Storm Run saves it."
      : fuel >= 4 ? "You have fuel for a 9 km Storm Run. Tailwind sets up Glide."
      : "Tailwind flies free. Storm Run can build up fuel for a 9 km flight.";
    if (flight === 5) return (22 - km) + " km left. You can spend all your fuel.";
    if (lift) return draft === "Tailwind"
      ? "Lift adds " + lift + " km to Sprint or Tailwind, whichever you fly first."
      : "Lift adds " + lift + " km to your next Sprint. Storm Run keeps the bonus.";
    if (wind) return flight === breeze
      ? "Tailwind and the breeze add 4 km to Glide this flight."
      : "Tailwind adds 3 km to Glide this flight.";
    if (draft === "Tailwind") return "Fly Tailwind, then Glide for 3 extra km.";
    return fuel >= 4 ? "Storm Run spends 4 fuel. Sprint spends 2."
      : "Below 4 fuel, Storm Run flies 2 km and adds 2 fuel.";
  }

  for (const pick of picks) {
    if (flight === 3 && !draft) {
      draft = offers()[pick].name;
      continue;
    }
    const card = hand()[pick];
    km += card.km;
    fuel += card.fuel;
    if (card.name === "Lift") lift += 2;
    if (card.name === "Sprint" || card.name === "Tailwind") lift = 0;
    wind = card.name === "Tailwind";
    flight++;
  }
  const cards = flight === 6 ? [] : flight === 3 && !draft ? offers() :
    hand().map(({name, art, note}) => ({name, art, note}));
  return {km, fuel, tip: tip(), cards};
}

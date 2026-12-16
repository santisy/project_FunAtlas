const seed = new URL(location.href).searchParams.get("seed");
const readFlight = typeof route === "function" ?
  (seed, path) => route(seed, [...path].map(Number)) :
  SkyPost.table(JSON.parse(document.getElementById("data").textContent));
SkyPost.set(SkyPost.game(readFlight, seed === "1991" ? 1991 : 733, true));

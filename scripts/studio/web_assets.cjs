/* Re-encode the three shared references for delivery through a private SSH tunnel.
   The authoring materials and the downloadable offline page retain their PNGs. */
const { chromium } = require("playwright");
const fs = require("node:fs/promises");
const path = require("node:path");
const { createHash } = require("node:crypto");
const sha = buffer => createHash("sha256").update(buffer).digest("hex");
const diner = process.argv.includes("--diner");
const base = path.resolve(__dirname, "../../eval", diner ? "diner" : "v03", "assets");
const out = path.resolve(__dirname, "../../eval", diner ? "diner" : "v02", "web");
(async () => {
  await fs.mkdir(out, {recursive: true});
  const browser = await chromium.launch({args:["--disable-gpu"]});
  try {
    const page = await browser.newPage();
    const manifest = {};
    for (const name of ["scene", "hero", "cards"]) {
      const input = await fs.readFile(path.join(base, name + ".png"));
      const url = await page.evaluate(async png => {
        const img = new Image();
        img.src = "data:image/png;base64," + png;
        await img.decode();
        const canvas = document.createElement("canvas");
        canvas.width = img.naturalWidth;
        canvas.height = img.naturalHeight;
        canvas.getContext("2d").drawImage(img, 0, 0);
        return canvas.toDataURL("image/webp", 0.78);
      }, input.toString("base64"));
      if (!url.startsWith("data:image/webp;base64,")) throw Error("Missing WebP encoder");
      const bytes = Buffer.from(url.split(",")[1], "base64");
      manifest[name] = {png:sha(input), webp:sha(bytes)};
      await fs.writeFile(path.join(out, name + ".webp"), bytes);
      console.log(name, input.length, bytes.length);
    }
    await fs.writeFile(path.join(out,"manifest.json"), JSON.stringify(manifest,null,2)+"\n");
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode=1; });

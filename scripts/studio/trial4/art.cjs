/* Encode each unmodified illustration once for both games and both trials. */
"use strict";
const {chromium} = require("playwright");
const {createHash} = require("node:crypto");
const fs = require("node:fs/promises");
const path = require("node:path");
const root = path.resolve(__dirname, "../../../eval/v04/trials");
const hash = bytes => createHash("sha256").update(bytes).digest("hex");
(async () => {
  const target = path.join(root, "web");
  await fs.mkdir(target, {recursive: true});
  const manifest = {};
  const browser = await chromium.launch({args: ["--disable-gpu"]});
  try {
    const page = await browser.newPage({offline: true});
    for (const name of ["sky", "ship", "cards"]) {
      const png = await fs.readFile(path.join(root, "assets", name + ".png"));
      const data = await page.evaluate(async bytes => {
        const image = new Image();
        image.src = "data:image/png;base64," + bytes;
        await image.decode();
        const canvas = document.createElement("canvas");
        canvas.width = image.width;
        canvas.height = image.height;
        canvas.getContext("2d").drawImage(image, 0, 0);
        return canvas.toDataURL("image/webp", 0.89);
      }, png.toString("base64"));
      if (!data.startsWith("data:image/webp;base64,")) throw Error("Missing WebP encoder");
      const webp = Buffer.from(data.split(",")[1], "base64");
      manifest[name] = {png: hash(png), webp: hash(webp)};
      await fs.writeFile(path.join(target, name + ".webp"), webp);
      console.log(name, png.length, webp.length);
    }
  } finally {
    await browser.close();
  }
  await fs.writeFile(path.join(target, "manifest.json"), JSON.stringify(manifest, null, 2) + "\n");
})().catch(err => { console.error(err); process.exitCode = 1; });

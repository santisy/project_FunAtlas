# FunAtlas logo

<img src="funatlas.svg" alt="A laughing wireframe Utah teapot tips forward with water held behind a cork" width="280">

**Watertight.** In the logo, the pot tilts while the water stays level. In the 3D model, the cork seals the spout and forms part of the mesh.

[Rotate the 3D model](funatlas.stl) · [SVG](funatlas.svg) · [Transparent PNG](funatlas.png) · [Light wordmark](funatlas-wordmark.svg) · [Dark wordmark](funatlas-wordmark-dark.svg) · [Tab icon](favicon.svg) · [ICO](favicon.ico)

The silhouette follows a Modified Utah Teapot, based on Martin Newell’s historic [Utah Teapot at the University of Utah](https://graphics.cs.utah.edu/teapot/). The model uses Blinn proportions, a round bottom, a sealed lid and a tapered cork joined to the 20 edges around the spout.

The STL contains one closed surface with 6,770 triangles. After export, Trimesh found zero boundary or non-manifold edges and libigl's CGAL check found no self-intersections. The face, water and simplified grid are graphic details in the logo.

The [concept prompts](illustration-prompt.txt) were used with OpenAI’s built-in image generator. The final logo uses custom SVG paths and the PNG is rendered from that SVG.

## Dataset artwork

The [three illustrations](data-illustrations.png) were generated with OpenAI's image generator using the FunAtlas teapot as a reference. The handheld represents player reviews, the magnifying glass marks screening, and the cards represent searchable evidence. The [poster template](../scripts/studio/posters.html) keeps the artwork separate from the type. Every count comes from the [data overview](../docs/v05/overview.md#verify-the-numbers).

## Project cover

The [two dice](turn.svg) illustrate the [design question about controlling both sides of a fight](../docs/demo/decisions.md#enemy-turns). We drew the scene for FunAtlas. The [cover layout](cover.html) uses the FunAtlas wordmark and the [Fredoka typeface](../research/companion/maker/game/assets/OFL.txt) bundled with Honey Hop.

To refresh the two PNGs, open `cover.html` locally in Chromium. Capture the header with a transparent background at a device scale factor of 2, using a viewport width of 1,060 CSS pixels for [desktop](cover.png) and 500 for [mobile](cover-small.png).

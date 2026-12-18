# Style catalogue (trimmed)

Curated styles retained from [aykutucesai/motionforge](https://github.com/aykutucesai/motionforge) (MIT). Every style is a 9-section `STYLE.md` (`_template/STYLE.md`) with an animated preview and a matching HyperFrames example scene under [`../examples/styles/`](../examples/styles/).

<table>
  <tr>
    <td align="center" valign="top" width="25%"><a href="swiss-poster/STYLE.md"><img src="swiss-poster/preview.gif" width="160" alt="swiss-poster preview"></a><br><code>swiss-poster</code><br><sub>Strict columns, huge grotesque type, flat red blocks</sub></td>
    <td align="center" valign="top" width="25%"><a href="blueprint-schematic/STYLE.md"><img src="blueprint-schematic/preview.gif" width="160" alt="blueprint-schematic preview"></a><br><code>blueprint-schematic</code><br><sub>White line work on cyanotype blue, exploded views, callouts (no grid)</sub></td>
    <td align="center" valign="top" width="25%"><a href="marker-whiteboard/STYLE.md"><img src="marker-whiteboard/preview.gif" width="160" alt="marker-whiteboard preview"></a><br><code>marker-whiteboard</code><br><sub>Marker sketches drawn live on a clean board, arrows and circles</sub></td>
    <td align="center" valign="top" width="25%"><a href="pixel-quest/STYLE.md"><img src="pixel-quest/preview.gif" width="160" alt="pixel-quest preview"></a><br><code>pixel-quest</code><br><sub>16-bit sprites, tile levels, dialogue boxes, level-up chimes</sub></td>
  </tr>
  <tr>
    <td align="center" valign="top" width="25%"><a href="storybook-isometric/STYLE.md"><img src="storybook-isometric/preview.gif" width="160" alt="storybook-isometric preview"></a><br><code>storybook-isometric</code><br><sub>Pastel isometric miniatures that assemble block by block</sub></td>
    <td align="center" valign="top" width="25%"><a href="keynote-dark/STYLE.md"><img src="keynote-dark/preview.gif" width="160" alt="keynote-dark preview"></a><br><code>keynote-dark</code><br><sub>Near-black stage, one lit hero object, gradient word, big numbers</sub></td>
    <td align="center" valign="top" width="25%"><a href="paper-cutout/STYLE.md"><img src="paper-cutout/preview.gif" width="160" alt="paper-cutout preview"></a><br><code>paper-cutout</code><br><sub>Layered coloured card with real shadows, stop-motion jitter</sub></td>
    <td align="center" valign="top" width="25%"><a href="screencast-zoom/STYLE.md"><img src="screencast-zoom/preview.gif" width="160" alt="screencast-zoom preview"></a><br><code>screencast-zoom</code><br><sub>Real screens in a floating window, guided zooms and highlights</sub></td>
  </tr>
</table>

| Style | Look | Best for | Engine |
|---|---|---|---|
| [swiss-poster](swiss-poster/STYLE.md) | International-style typography in motion: strict alignment, huge grotesque type, flat primary blocks and asymmetric balance | announcements, manifestos, data points, design and architecture topics | hyperframes |
| [blueprint-schematic](blueprint-schematic/STYLE.md) | White technical line work on deep cyanotype blue: parts drawn stroke by stroke, dimension lines, callouts and exploded views | how-it-works, engineering, architecture, product anatomy | hyperframes (SVG stroke drawing) or canvas |
| [marker-whiteboard](marker-whiteboard/STYLE.md) | Hand-drawn marker sketches appearing on a clean board: simple icons, arrows and boxed words that build an idea step by step | concepts, frameworks, processes, education | hyperframes (SVG stroke draw) or canvas |
| [pixel-quest](pixel-quest/STYLE.md) | A 16-bit adventure: chunky pixel sprites, tile-built levels, dialogue boxes and level-up chimes — explaining a journey as a game | step-by-step journeys, "level up your skills", gaming and dev culture | canvas (pixel-exact) |
| [storybook-isometric](storybook-isometric/STYLE.md) | Small, tidy isometric worlds in soft pastel paint — tiny houses, roads and machines that assemble themselves while a calm voice explains how things connect | systems, processes, cities, supply chains, "how things work" | canvas or hyperframes (CSS 3D / three.js orthographic) |
| [keynote-dark](keynote-dark/STYLE.md) | A product-launch stage: near-black space, one luminous object, a gradient-lit headline word and big confident numbers revealed one at a time | launches, feature reveals, before/after numbers, annual recaps | hyperframes (CSS 3D / three.js) |
| [paper-cutout](paper-cutout/STYLE.md) | Layers of coloured card cut with scissors, stacked with real drop shadows, pop-up flips, and nudged frame by frame like a tabletop stop-motion set | friendly explainers, education, stories, processes for beginners | canvas or hyperframes (layered SVG/PNG) |
| [screencast-zoom](screencast-zoom/STYLE.md) | Real screens, framed and directed: a browser or app window floats on a soft backdrop, the camera glides and zooms to each click | product demos, tutorials, repo/site walkthroughs, "how I did X" | hyperframes (or remotion) |

---
name: motionforge
description: >-
  Code-driven motion design video workflow and curated style library (trimmed from
  aykutucesai/motionforge) for building 9:16, 1:1, and 16:9 animated explainers,
  shorts, and reels in HTML/GSAP (HyperFrames), HTML5 Canvas, or Remotion. Use when
  the user asks to apply a MotionForge visual style (Swiss Motion / swiss-poster,
  Blueprint / blueprint-schematic, Whiteboard / marker-whiteboard, Pixel RPG /
  pixel-quest, Isometric Infographic / storybook-isometric, Dark Keynote /
  keynote-dark, Paper Popup / paper-cutout, Live Screencast / screencast-zoom) or
  render deterministic code-based motion scenes.
license: MIT
---

# MotionForge (Trimmed Skill)

Adapted from **[motionforge](https://github.com/aykutucesai/motionforge)** by **Aykut Üçeş (`aykutucesai`)**, released under the [MIT License](LICENSE) (see [NOTICE](NOTICE) and [THIRD_PARTY.md](THIRD_PARTY.md)).

MotionForge turns a video brief or script into deterministic, frame-accurate motion-design scenes written in code (HTML + CSS + SVG + GSAP via **HyperFrames**, pure `<canvas>` via the **Canvas engine**, or optional **Remotion**), with structured style contracts (`STYLE.md`) and automated QA checks.

## Curated Style Library

This installation is trimmed to the curated styles below. Every style lives in `styles/<slug>/STYLE.md` (9-section spec: Essence, Use/Avoid, Palette, Type, Surfaces, Framing, Motion, Sound, Build Recipe & QA) with a matching working example scene in `examples/styles/<slug>/index.html`. Full visual catalogue: [styles/README.md](styles/README.md).

| Style Slug | Alias / Look | Primary Engine | Shared Templates |
|---|---|---|---|
| [`swiss-poster`](styles/swiss-poster/STYLE.md) | **Swiss Motion** — strict columns, huge grotesque type, flat red blocks, expo mask reveals | `engines/hyperframes` | `kinetic-title`, `stat-counter` |
| [`blueprint-schematic`](styles/blueprint-schematic/STYLE.md) | **Blueprint** — white technical line work on cyanotype blue, stroke-draw, exploded views, callouts | `engines/hyperframes` (SVG) or `engines/canvas` | `kinetic-title` |
| [`marker-whiteboard`](styles/marker-whiteboard/STYLE.md) | **Whiteboard** — hand-drawn marker sketches drawn live on a clean board, arrows and circles | `engines/hyperframes` (SVG) or `engines/canvas` | `checklist-reveal` |
| [`pixel-quest`](styles/pixel-quest/STYLE.md) | **Pixel RPG** — 16-bit sprites, tile levels, dialogue boxes, XP bars, hard pixel scaling | `engines/canvas` (pixel-exact) | *(custom canvas)* |
| [`storybook-isometric`](styles/storybook-isometric/STYLE.md) | **Isometric Infographic** — pastel 2:1 isometric worlds & blocks assembling step by step | `engines/canvas` or `engines/hyperframes` (+ three.js) | *(custom iso/SVG)* |
| [`keynote-dark`](styles/keynote-dark/STYLE.md) | **Dark Keynote** — near-black stage, one lit hero object, gradient accent word, big numbers | `engines/hyperframes` (CSS 3D / three.js) | `stat-counter`, `kinetic-title` |
| [`paper-cutout`](styles/paper-cutout/STYLE.md) | **Paper Popup** — layered coloured card with drop shadows, stop-motion twos jitter, pop-up flips | `engines/canvas` or `engines/hyperframes` (SVG) | *(custom layered SVG/canvas)* |
| [`screencast-zoom`](styles/screencast-zoom/STYLE.md) | **Live Screencast** — floating browser/phone frame, guided camera zooms, spotlight & click ripple | `engines/hyperframes` (or `engines/remotion`) | `browser-window`, `phone-ui` |

To author a brand-new style in the same 9-section format, copy [`styles/_template/STYLE.md`](styles/_template/STYLE.md).

## Style Customisation Rules

Never edit a library `STYLE.md` for a single video — copy it into the video's folder and list changes under `## Overrides`:

1. Keep the palette structure (background, text, **one** accent, at most two supports).
2. Use only commercially free fonts (SIL OFL / Apache-2.0) covering the target script (e.g. Arabic + French Latin for `electrician_shorts`, or `latin` + `latin-ext`).
3. Static grain only; deterministic motion only (`MF.rng(seed)` / `rng(...)` — never `Math.random()`, `Date.now()`, CSS `animation`, or SMIL `<animate>`).
4. Keep text inside platform safe bands (`y 240–1680` at `1080×1920`, or `y 380–1280` when embedding inside `electrician_shorts`'s title/caption layout).

## Rendering Engines & Requirements

MotionForge ships three deterministic rendering paths under `engines/`:

1. **HyperFrames (`engines/hyperframes/`) — default**
   - HTML + CSS + inline SVG + a paused GSAP timeline registered on `window.__timelines["main"]` (plus optional `three.js` WebGL layer in `engines/hyperframes/three/`).
   - Scaffold a scene from the starter or a template in `templates/`:
     ```bash
     .agents/skills/motionforge/engines/hyperframes/scripts/new-scene.sh <scene-name> \
       [--dest <dir>] [--template <slug>] [--params values.json] [--three]
     ```
   - Render with HyperFrames CLI (`npm i -D hyperframes gsap`, then `npx hyperframes lint && npx hyperframes render -o out.mp4`) **or** via `engines/canvas/render.mjs` (Playwright + headless Chromium + ffmpeg, which seeks both `window.render(t)` and `window.__timelines`).
2. **Canvas engine (`engines/canvas/`) — hand-drawn / pixel / procedural**
   - A single HTML `<canvas>` page exposing `window.render(t)`, `window.READY = true`, `window.DUR`, and `window.TEXTS(t)` using helpers from `engines/canvas/lib.js` (`ease`, `keys`, `spring`, `rng`, `span`).
   - Render stills or MP4 via Playwright + ffmpeg:
     ```bash
     node .agents/skills/motionforge/engines/canvas/render.mjs still <scene-dir> 0 1.5 3
     node .agents/skills/motionforge/engines/canvas/render.mjs video <scene-dir> --fps 30 --workers 2 --out out.mp4
     ```
3. **Remotion (`engines/remotion/`) — optional React compositor**
   - Useful for footage-heavy edits or screencast compositions. Check Remotion's licence terms (free for individuals and companies with ≤ 3 employees).

### Runtime Dependencies (installed separately, not bundled)
- **Required for HTML/Canvas rendering:** Node.js 18+ (22 recommended), `ffmpeg`, and either `hyperframes` + `gsap` (`npm i -D hyperframes gsap`) or `playwright` (`npm i -D playwright && npx playwright install chromium`).
- **Optional:** `@fontsource/inter`, `@fontsource/instrument-serif`, `@fontsource/jetbrains-mono` (or local Arabic/Latin `.woff2` fonts), `three@0.170.0` (for 3D scenes), Python 3.10+ with Pillow (`tools/contact_sheet.py`, `tools/cover_safe_area.py`).

## Workflow & References

For full end-to-end production and QA checklists, read only what you need:

- [references/story-formats.md](references/story-formats.md) — 8 short-form narrative structures
- [references/direction-json.md](references/direction-json.md) — scene-by-scene `direction.json` contract
- [references/building-scenes.md](references/building-scenes.md) — engine choice, voiceover cue sync, ffmpeg assembly, font subset rules
- [references/motion-craft.md](references/motion-craft.md) — timing, easing, transitions, and visual pacing rules
- [references/qa-checklist.md](references/qa-checklist.md) — contact sheets, `textcheck.mjs`, `readcheck.mjs`, loudness, safe areas
- [references/critic.md](references/critic.md) — fresh-context critic prompt for final review
- [references/delivery.md](references/delivery.md) — delivery package and timestamped revision loop

## Shared Tools (`tools/`)

- `tools/textcheck.mjs` — checks text clipping, overlap, and platform UI safe areas (Playwright)
- `tools/readcheck.mjs` — verifies every settled text block stays on screen long enough to read (Playwright)
- `tools/review.mjs` — renders review stills across a scene
- `tools/contact_sheet.py` — builds timestamped contact sheets with safe-area guides (Python + ffmpeg/Pillow)
- `tools/cover_safe_area.py` — checks 3:4 / 9:16 cover safe zones
- `tools/export.mjs` — exports 1:1, 4:5, 16:9 aspect-ratio variants from a master MP4 (ffmpeg)
- `tools/loudness.sh` — measures and normalises LUFS loudness to −14 LUFS (ffmpeg)
- `tools/word_timings.py` — extracts word-level timestamps (`faster-whisper`)

## Credits & Licensing

Original MotionForge project by **Aykut Üçeş (`aykutucesai`)** — <https://github.com/aykutucesai/motionforge>.
Released under the MIT License ([LICENSE](LICENSE)). Third-party runtime tools keep their own licences ([THIRD_PARTY.md](THIRD_PARTY.md)).

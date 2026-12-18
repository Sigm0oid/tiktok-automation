# Agent guide: electrician shorts

Read this whole file before working in this repo. It explains what the repo does,
the rules for content, and the exact daily routine.

## What this repo does
It makes short 9:16 videos (30–45 s) for a Tunisian electrician's Facebook page. Each video:
- opens with a short **pattern-interrupt hook scene** (about 2–3 s: hard glitch/RGB split/freeze-frame in the first 0.5 s + big Arabic text + `scratch`/`glitch` sound effect) with a varied opener (never repeat the same opener like `"وقّف!"` across same-day videos),
- explains one practical home-electricity topic in authentic Tunisian Derja (or MSA, see "Language"),
- uses 3Blue1Brown or MotionForge-style animations (dark or light themes, glowing/clean lines, French Latin technical labels),
- has an ElevenLabs voice over (`"tts": {"order": ["elevenlabs"]}`, voice `rLV8Kl2ZMHc6XGR1u7PE`), Arabic titles and captions, and a fixed outro (`assets/outro_bg.jpg` with Mohamed's contact overlay across all styles).

Main pieces:
- `shorts.py`: the pipeline. `make` = check → animate → voice → plan → build → cover → optional TikTok draft push (or check → `frames` → optional TikTok photo draft push when `--format frames` or `config.json` `"output_format": "frames"`). `batch` = several videos/carousels.
  `frames` = builds a swipeable 9:16 photo carousel (`tools/carousel.py`, default 4 sRGB JPEGs `1080×1920`, zero TTS credits) where Slide 1 is an attractive scroll-stopping hook cover with swipe-right CTA (`"اسحب لليمين ›››"`), Slides 2–4 tell the story (preferring per-scene `"screen"` over `"voice"`) + Mohamed CTA, plus `frames_preview.png` and `manifest.json`.
  `check` = permanent 2-step Tunisian Derja gate (`tools/derja_check.py` + `tools/derja_lexicon.json`, supports `--fix`, `--strict`, `--report`; runs automatically before ANY voice generation in `voice`, `make`, `batch`, `frames`, `hooks --pick`, `run_all.sh`, and `inspire_flow.sh`, writes `derja_report.md`, and refuses to voice on lint errors unless `--skip-derja` is passed).
  `voice` / `animate` also accept `--scenes <indices>` (e.g. `--scenes 0`) for surgical partial regeneration without touching existing scenes.
  `preview` = PNG frames of the animations to check the layout before spending voice credits.
  `trends` = what's trending today (→ `trends/DATE.json`). `hooks` = propose/apply the opening hook (`--pick` defaults to `pattern_interrupt`).
  `cover` = `cover.png` (1080x1920) + `cover_square.png` (1080x1080) for TikTok/Facebook.
- `tools/carousel.py` & `tools/cover_styles.py`: render swipeable 9:16 photo carousels (`slide_01.jpg`..`slide_0N.jpg`, TikTok Photo Mode compliant JPEG, `frames_preview.png`, `manifest.json`), defaulting to the user's **4 permanent preferred non-technical carousel styles** (`bold-meme` preferred default, `chalk-cafe`, `soft-pastel-card`, `photo-overlay` with real photos from `scene["photo"]` or `<vdir>/photos/slide_01..0N.jpg`), plus legacy `3b1b` / MotionForge styles, burning Arabic text via `ffmpeg` + `libass` (`Noto Sans Arabic`, RTL embedding).
- `tools/trends.py`: trending electrical shorts on YouTube/TikTok: hashtags, hook patterns, topic ideas.
- `tools/hooks.py`: hook proposals (`pattern_interrupt` default #1 with varied Tunisian openers, plus `stop_doing`, `danger_warning`, `myth_vs_fact`, `spot_the_mistake`, `did_you_know`, `price_shock`, `question`, `countdown_3`), ranked by today's trends.
- `tools/derja_lexicon.json` & `tools/derja_check.py`: permanent Tunisian Derja linter + deterministic auto-fixer that checks `voice`, `title`, `hook_text`, `caption`, and `config.json` `outro` (when `language == "derja"`), catches MSA/Fusha phrasing, Moroccan/Algerian/Egyptian/Levantine/Gulf dialectisms, `STEG` spelling violations (must be `الستاغ`), digits in `voice`, hook length limits, and repeated same-day hook openers, and writes `derja_report.md`.
- `tools/anim_dsl.py`: renders a scene from a JSON list of elements (no drawing code needed), including pattern-interrupt primitives (`glitch`, `rgb_split`, `freeze_frame`).
  Read its docstring for every element type and its options.
- `tools/anim_styles.py`: visual style registry (`3b1b` default + 10 MotionForge styles, pure Python `pycairo` + `numpy`, zero Node dependency) with light/dark ASS caption adaptation.
- `tools/anim_3b1b.py`, `tools/anim_topics.py`: older hand-coded scenes (used by the first 6 videos).
- `run_all.sh`: builds every video (or photo carousel via `--frames` / `--format frames` / `config.json` `output_format`) and copies the results to `output/<date>/` (accepts `--format video|frames`, `--frames`, `--skip-derja`, `--tiktok`, `--no-tiktok`, `--force`).
- `TOPICS.md`: every topic already done (tagged `[UPLOADED]` or `[NEEDS REDO]`). Never repeat one.
- `UPLOAD_LOG.md`: tracks uploaded videos vs. pending-redo queue (with exact per-video audio defects) and the mandatory 4-Point Audio QA Checklist.
- `IDEAS.md`: backlog of ideas, plus reference videos.
- `config.json` (not in git):
  - `"output_format"`: `"video"` (default) or `"frames"` (4-photo swipeable carousel, zero TTS credits).
  - `"frames"`: `{"count": 4, "include_outro": false, "quality": 92, "swipe_cta": "اسحب لليمين", "default_style": "bold-meme", "preferred_styles": ["bold-meme", "chalk-cafe", "soft-pastel-card", "photo-overlay"]}`.
  - `"tts"`: `{"order": ["elevenlabs"]}` (ElevenLabs-only by default, using `voice.voice_id`: `rLV8Kl2ZMHc6XGR1u7PE`, `model_id`, `language_code`, `stability`, `similarity_boost`, `style`), plus preserved `google_tts` config (`endpoint: "gemini"`, `voice_name: "Koda"`, `model_name`/`gemini_model: "gemini-3.8-flash-tts"`). While `"google"` is not in `tts.order` (and not forced via `--tts google`), nothing calls Google TTS. To re-enable Google TTS later, set `"tts": {"order": ["google", "elevenlabs"]}` (Google primary with automatic ElevenLabs fallback on quota exhaustion) or `"tts": {"order": ["google"]}` in `config.json`, or pass `--tts google` for a single run. `voice_is_ready()` reuses any existing real (non-`"fake"`) WAV whose stamped text matches the current scene (including `assets/outro_voice.wav`), unless `--force` is passed.
  - `"outro"`: fixed `assets/outro_bg.jpg` frame via `"image": "assets/outro_bg.jpg"` + Mohamed's contact overlay + `assets/outro_voice.wav`.
  - `"tiktok"`: full TikTok draft-push & permission config (`auto_push`, `mode: "inbox"`, `media_type: "auto"`, `privacy`, `client_key`, `client_secret`, `refresh_token`, `access_token`, `redirect_uri`, `scopes`, `photo_base_url`, `photo_upload_cmd`, `photo_cover_index`, `auto_add_music`) — env vars in `~/.config/electrician_shorts/secrets.env` override non-empty fields.
  - Caption style and `language`. API keys come from `~/.config/electrician_shorts/secrets.env` (`ELEVENLABS_API_KEY`; optional `GOOGLE_TTS_API_KEY` / `GEMINI_API_KEY`; TikTok credentials if not stored in local git-ignored `config.json`).

## Content rules (always)
If config.json `"language"` is `"msa"`: also rewrite config.json `outro.voice` / `outro.card` and the caption
sign-off in MSA (they are Derja by default), then redo the outro voice (`rm assets/outro_voice.*`).

1. Format: "N حاجات لازم تعرفهم قبل/على ..." (usually 3 points). Practical, for people who build or renovate.
   Structure: hook scene (`"hook": true`, see below) → intro scene → one scene per point (title "الأولى: ..." "الثانية: ..." "الثالثة: ...") → optional closing scene.
   5 to 7 scenes. Total voice ≈ 25–40 s.
2. Language & **permanent 2-step Tunisian Derja check**: `config.json` `"language"` is `"derja"` (default) or `"msa"` (Modern Standard Arabic). Write every `voice`, `screen`, `title`, `hook_text`, and `caption` in authentic spoken **Tunisian Derja** (never MSA/Fusha and never Moroccan/Algerian/Egyptian/Levantine/Gulf):
   - **On-screen vs. `voice` technical words rule (STRICT):**
     - **ON SCREEN** (`topic`, `title`, `hook_text`, `caption`, and per-scene `"screen"` takeaway used by `tools/carousel.py`): ALWAYS write technical words in **French Latin letters** (`disjoncteur`, `différentiel`, `prise`, `tableau`, `faux plafond`, `chauffage`, `multiprise`, `rallonge`, `thermostat`, `boîte`, `spots LED`, `plomberie`, `électricien`, `fibre`, `HDMI`, `Wi-Fi` — attach the Arabic article with tatweel + space like `الـ prise`, `الـ différentiel`). **NEVER** show Arabic-letter French technical words on screen!
     - **IN `voice` (TTS only):** write Tunisian-spoken French electrical terms in **Arabic letters** (`ديجونكتور، ديفرنسيال، بريز، طابلو، كليماتيزور، السخّان، الفريجيدار، الليد، البانوات، الفاز، النوتر، الأرض، إلكتريسيان، الستاغ`) so ElevenLabs TTS pronounces them naturally. **Never** use stiff MSA translations (`القاطع التفاضلي`, `القاطع الكهربائي`, `المقبس`, `الثلاجة`, `لوحة الكهرباء`, `المكيّف`, `الكهربائي`, `مانع الصواعق`, `العدّاد الكهربائي`, `الألواح الشمسية`).
     - Always add a per-scene **`"screen"`** field on body scenes so `tools/carousel.py` renders crisp French-Latin on-screen takeaways instead of TTS `voice`.
   - **Forbidden / replaced Tunisian vocabulary (STRICT):**
     - **Never use `الغين` / `غين` / `gaine`** anywhere — rephrase naturally (`الخيوط في الحيط`, `تعدية الخيوط في السقف`, `مجرى مخبّي للخيوط`, `خيوط الضو`).
     - **Power cuts = `قصّ` / `يقصّ`** (e.g. `قصّ الضو`, `الـ différentiel يقصّ`) — NEVER use `طاح` / `يطيح` / `يطيّح` for power cutting!
     - **Never use `مدلّية` / `مدلية`** (unclear in Tunisian) — use `مشربكة` or `باينين` (e.g. `خيوط التلفزة مشربكة؟`).
     - **Plastering / wall closing = `تسكير الحيوط` / `قبل ما تسكّر الحيط` / `قبل ما يتسكّر الحيط`** — NEVER use `البغلي` / `بغلي` OR `التلبيس` / `تلبيس` / `يتلبّس` (neither is authentic Tunisian here; always use `تسكير الحيوط` / `قبل ما تسكّر الحيط`, or `السيمان` when referring to cement/mortar).
   - **No full Tashkeel clutter required:** do NOT put full diacritics on every letter in `voice` (plain natural Arabic with light shadda where helpful is cleaner for ElevenLabs). Zero digits (`0-9`) in `voice`: write numbers in Arabic words ("ثلاثين ملّي أمبير", not "30mA").
   - **Permanent STEG rule:** ALWAYS write **`الستاغ`** in `voice`, `screen`, `title`, `hook_text`, and `caption` (with `ال` when grammatical: `"الستاغ قصّت الضو"`, `"فاتورة الستاغ"`, `"ضو الستاغ"`). NEVER write `STEG`, `S.T.E.G`, `الـ STEG`, `ستيغ`, `الستيغ`, `إس تي إي جي`, or `س ت ا غ` in Arabic text! Keep `"STEG"` in Latin letters **only inside `anim` elements**.
   - **Mandatory 2-step Derja gate before ANY voice/carousel generation:**
     1. *Deterministic lint + auto-fix:* `tools/derja_check.py` (backed by `tools/derja_lexicon.json`) runs automatically before ANY voice/carousel call in `voice`, `make`, `batch`, `frames`, `hooks --pick`, `run_all.sh`, and `inspire_flow.sh` (checking `voice`, `screen`, `title`, `hook_text`, `caption`, `topic`, and `config.json` `outro` when `language == "derja"`), writes `derja_report.md` in the video folder, and **refuses to voice** (exits non-zero) on lint errors unless `--skip-derja` is passed. Run `python3 shorts.py check videos/DATE/<slug>/script.json --fix --strict --report` during drafting.
     2. *Native-Tunisian agent review:* read every line aloud in Tunisian Derja — check natural Tunisian word order, use authentic Tunisian particles (`باش، توّا، برشا، فمّا، موش، تي، يزّي، هكّا، قدّاش، كيفاش، علاش`), replace any stiff MSA phrasing (`راقب`→`ثبّت`/`شوف`, standalone `اسأل`→`اسألو`/`إسأل`, `خطر كبير`→`خطير برشا`/`مش لعب`, `أجهزتك`→`الماكينات متاعك`, `تكون خطيرة`→`تولّي خطيرة`) or non-Tunisian dialectisms (`ماشي`, `ديال`, `كاين`, `بزاف`, `دابا`, `مزيان`, `فين`, `شحال`, `خاصك`, `هادي`), and **vary hook openers across same-day videos** (never repeat `"وقّف!"` on every video of the same day).
   - Keep sentences short (one idea each, ≤ 20 words, ≤ 9 s of speech, since an animation clip is 10 s). `shorts.py` automatically wraps any mixed Arabic+Latin subtitle/title lines in Unicode RTL embedding.
3. Titles (scene "title"): short Arabic, no emoji, no arrows, no leading "1." (RTL breaks them).
   Use "الأولى: ...", "الثانية: ...".
4. Facts: only well-established safety rules (NF C 15-100 style, used in Tunisia). If unsure about a number,
   leave the number out. Never advise anything illegal or dangerous (no meter tampering, no bypassing the RCD,
   no "do it yourself while live"). When in doubt: "عيّط لإلكتريسيان".
5. Do not reuse anyone's footage. Other creators' videos are only for ideas.
6. The fixed outro is added automatically from `config.json` (`"outro": {"image": "assets/outro_bg.jpg", ...}` — `shorts.py` renders `assets/outro_bg.jpg` scaled/center-cropped to `1080×1920` with Mohamed's high-contrast contact overlay in the lower scrim across ALL visual styles, both `3b1b` and MotionForge). Do not add the outro to scripts.
   Each script's "caption" ends with:
   "تحب استشارة محترفة؟ كلّم محمد على 55 39 03 51 ولا ابعثلنا في الإنبوكس."

## Audio QA gate (mandatory before upload)
Before marking any video ready to upload in `UPLOAD_LOG.md` / `TOPICS.md`, verify ALL 4 audio checks:
1. **Zero `fake` or silent scenes:** every `work/voice_*.stamp.json` and `assets/outro_voice.stamp.json` must be real speech (zero `"fake"` stamps, `volumedetect` non-silent on every scene WAV), voiced in **one consistent voice** (ElevenLabs `rLV8Kl2ZMHc6XGR1u7PE`; never mix providers inside one video).
2. **Re-voice after any text/STEG fix:** whenever a scene's `voice` is updated (for `الستاغ`, Arabic-letter French technical words, or removing full Tashkeel clutter), re-voice that scene so no stale cached WAV still pronounces Latin `S-T-E-G` or mismatched text.
3. **Zero dead-air / empty silent gaps:** trim dead air (`python3 shorts.py trim <script> [--style <slug>] --replace`) and check `ffmpeg silencedetect` + `volumedetect` (`max_volume <= -1.0 dB`) so no scene has awkward empty silence without speech.
4. **Track upload status:** keep `UPLOAD_LOG.md` and `TOPICS.md` (`[UPLOADED]` vs `[NEEDS REDO]`) up to date after every upload or redo batch.

## Animation rules (anim JSON)
- Canvas 1080 x 1920. Draw only inside **y 380 to 1280** and **x 80 to 1000**. The title sits above,
  the captions below. `shorts.py preview` shades the title zone in red and the caption zone in yellow:
  nothing may overlap them.
- One focus at a time: stagger the "at" times (0.2, 0.8, 1.4, …). Everything should be on screen by ~3 s;
  after that only loops (flow, pulse) move.
- Colors carry meaning: red = danger/wrong/phase, blue = neutral/water/structure, green = safe/correct/earth,
  yellow = current/attention, white = objects, copper = conductor.
- Use check/cross to show right vs wrong. Use "wire" with "flow": true for current, "earth": true for the
  green-yellow earth wire.
- **French Latin labels only inside animations — never English** (e.g. `FRIGO`, `FOUR`, `PLAQUE`, `INSTALLATION`,
  `GAINE`, `BOÎTE`, `DÉTECTEUR`, `MINUTERIE`, `VA-ET-VIENT`, `STEG`, `1 LIGNE`, `3 LIGNES`, `30 mA`, `2.5 mm²`, `1.80 m`).
  No Arabic in anim elements (`"STEG"` in Latin is ONLY for animations — always write `الستاغ` in Arabic text). `tools/anim_dsl.py` also auto-normalizes common English technical words to French
  at render time. Avoid the characters ≥ ≤ ₁ ₂ (the font lacks them); use the "formula" element for subscripts.

## Visual styles (`--style <slug>`)
### Permanent preferred carousel styles (`frames` mode, default: `bold-meme`)
For swipeable 4-photo carousels (`shorts.py frames` / `--format frames`), ALWAYS use these **4 permanent user-preferred non-technical styles** (configured in `config.json` `frames.preferred_styles`, with **`bold-meme`** as the #1 preferred default — use `bold-meme` on 2 out of 5 daily carousels):
- **`bold-meme`** *(preferred default)*: saturated yellow/red sunburst Slide 1 cover + bold color-block Slides 2–4 with step badges (`1`/`2`/`3`) and friendly everyday-home vector icons
- **`chalk-cafe`**: textured slate chalkboard + walnut wood café frame + hand-drawn chalk doodles across all 4 slides
- **`soft-pastel-card`**: warm cream-peach-mint bokeh gradient + elevated rounded white card + clean flat home illustrations across all 4 slides
- **`photo-overlay`**: full-bleed real 9:16 photographs (`scene["photo"]` or `<vdir>/photos/slide_01..04.jpg`, fallback `assets/outro_bg.jpg`) with unobstructed center subject + frosted dark glass top/bottom overlays

### Video animation styles (`3b1b` + 10 MotionForge styles)
Every JSON `anim` scene can be rendered in the default `"3b1b"` style or any of **10 MotionForge visual styles** via `--style <slug>` on `shorts.py` (`animate`, `preview`, `plan`, `build`, `cover`, `make`, `batch`, `trim`, `timeline`) and `./inspire_flow.sh --style <slug>`, or by setting `"style": "<slug>"` in `script.json` or `config.json` (precedence: CLI `--style` > `script.json` > `config.json` > `"3b1b"`):
- `swiss-poster` (alias `swiss-motion`, light): `#F2F0EB` warm Swiss grid paper, bold `#E2231A` red blocks, crisp geometric ink
- `blueprint-schematic` (alias `blueprint`, dark): `#10345C` cyanotype blueprint, millimeter grid, white/cyan CAD lines, `NF C 15-100` title cartouche
- `marker-whiteboard` (alias `whiteboard`, light): `#FAFAF7` matte whiteboard with aluminum frame, dry-erase marker strokes with organic wobble
- `pixel-quest` (alias `pixel-rpg`, dark): `#141024` 16-bit RPG screen rendered at `270×480` and nearest-neighbor upscaled 4× with pixel HUD & dialogue frame
- `storybook-isometric` (alias `isometric-infographic`, light): `#F4EFE6` pastel backdrop, faint 2:1 isometric grid, 3D extruded card/shape depth
- `keynote-dark` (alias `dark-keynote`, dark): `#050506` obsidian stage, radial hero spotlight, frosted glass stage card, cyan/amber lines
- `transit-map` (alias `transit`, `metro`, light): `#F6F5F0` metro-map canvas, route-badge header bar, bold metro lines with white-ringed station dots
- `halftone-dossier` (alias `dossier`, `halftone`, light): `#EAE2CE` manila paper with Ben-Day halftone screen, black redaction bars, tilted red `DOSSIER • NF C 15-100` stamp
- `paper-cutout` (alias `paper-popup`, light): `#F1E9DA` craft-paper diorama, 15 fps stepped stop-motion feel, layered paper drop-shadows
- `screencast-zoom` (alias `live-screencast`, dark): `#111318` dark desktop with floating browser chrome (`electricien.tn/guide`), animated cursor & click ripple

Per-style isolation:
- Non-default clips are stored under `clips/<style>/` (`clips/` for `3b1b`), previews under `preview/<style>/` + `preview_<style>.png`, and final outputs are named `<name>_<style>.mp4`, `<name>_<style>_cover.png`, `<name>_<style>_cover_square.png` so multiple styles of the same video coexist cleanly without overwriting each other.
- ASS `Title`, `Cap`, `Hook`, and `Card` colors/outlines automatically adapt for light-background styles (`swiss-poster`, `marker-whiteboard`, `storybook-isometric`, `transit-map`, `halftone-dossier`, `paper-cutout`) so Arabic text remains sharp and high-contrast.

## Hook scene (mandatory `pattern_interrupt` first scene of every video)
The first 0.5 seconds decide if people keep watching. **`pattern_interrupt` is the mandatory default first scene of every video** (hard glitch/RGB split/freeze-frame visual snap + `scratch`/`glitch` SFX). Never write it by hand: run
`python3 shorts.py hooks videos/DATE/<slug>/script.json --pick` (omitting a number automatically applies `pattern_interrupt`; use `--pick N` to pick any of the other 8 styles if specifically desired). This inserts (or replaces) scene 1:
```json
{"hook": true, "hook_style": "pattern_interrupt", "hook_text": "<≤ 5 words, varied Tunisian opener>",
 "voice": "<≤ 7 spoken words in natural Tunisian Derja, or \"\" for a silent hook>",
 "anim": [ {"type": "glitch", ...}, {"type": "rgb_split", ...}, {"type": "freeze_frame", ...} ],
 "anim_seconds": 4, "duration": 2.0, "sfx": "scratch"}
```
- **Vary hook openers across same-day videos:** do NOT repeat the same opener (e.g. `"وقّف!"`) on every video in a day (`tools/derja_check.py` checks same-day sibling scripts and flags repeated openers). Use natural Tunisian variety (`استنّى!`, `ردّ بالك!`, `تي يزّي!`, `لحظة خويا!`, `أوّل حاجة…`, `موش هكّا!`, `شوف هذا…`, etc.).
- `hook_text` is shown big and centered in the caption band (y ≈ 1330–1610) with a pop-in. No title, no word
  captions on this scene. Its length = max(voice length, `duration`), so keep the voice short (≤ 7 words ≈ 2.5–3 s).
  A silent hook (`"voice": ""`) should have an `sfx`, otherwise the video opens in silence.
- `preview` shows the hook text in the yellow band: that is where it belongs on the hook scene only.
- `sfx`: `scratch` (vinyl record scratch chirp/sweep, default for `pattern_interrupt`), `glitch` (digital stutter/glitch burst), `cinematic_hit` (layered rising whoosh → heavy thud at 0:00, default `-14.5 dB` below voice), `zap`, `whoosh`, `pop`, `alarm` or null. Synthesized by ffmpeg, mixed cleanly below voice.
- `hooks` reads the script: the "3 things" countdown is only offered when the video really has 3 point scenes,
  and myth_vs_fact only when script.json has `"myth": true` (the video must then actually bust a myth).
- The hook must be true: no fake facts or fake prices, no fear beyond the real risk. Edit `hook_text`/`voice`
  if the proposal doesn't fit the video's actual content. Then the next scene repeats the topic normally.
- Use `shorts.py hooks --pick` (not `tools/hooks.py apply`) on a script that already has voices: it shifts
  the existing voice/clip files one slot so nothing is regenerated or mismatched.

## script.json template
```json
{
  "name": "<slug, latin, unique>",
  "topic": "<Arabic topic>",
  "caption": "<Arabic hook line> ⚡\n\nتحب استشارة محترفة؟ كلّم محمد على 55 39 03 51 ولا ابعثلنا في الإنبوكس.",
  "hashtags": ["#كهرباء", "#تونس", "#electricite", "#tunisie"],
  "scenes": [
    {"voice": "<Derja sentence>", "title": "<short Arabic title>", "anim": [ {"type": "...", "...": "..."} ]}
  ]
}
```
A complete working example: `videos/2026-12-02/bit_banou/script.json`.

## Daily routine (what the scheduled agent does)
Let DATE = today's date (YYYY-MM-DD).
1. `git pull`. Read `TOPICS.md`, `IDEAS.md`, and this file.
2. Trends: `python3 shorts.py trends` (writes `trends/DATE.json`, prints top hashtags, hook patterns and topic
   suggestions). If it fails (offline, a source blocked), note it for SUMMARY.md and go on without it.
3. Pick **5 new topics** by default (only produce 10 videos when explicitly requested by the user) that are not in TOPICS.md, using the trends: prefer topic suggestions and themes that
   are trending today, then the IDEAS.md backlog, then common questions/mistakes in Tunisian homes (STEG meter,
   power cuts, water heater, lighting, outdoor sockets, surge protection, lightning, solar, EV charging, choosing
   materials, renovation of old wiring…). Skip anything unsafe or illegal even if it trends. Add 1–3 trending
   hashtags that really fit the topic to the script's `hashtags`.
4. For each topic create `videos/DATE/<slug>/script.json` following the rules above (without the hook scene).
5. For each video apply the default **`pattern_interrupt` hook**: `python3 shorts.py hooks videos/DATE/<slug>/script.json --pick`
   (uses today's trends, saves `hooks.json`, and inserts `pattern_interrupt` as scene 1; pass `--pick N` only if another
   style is specifically warranted). Verify the hook is true for the video's content and **do not repeat the same opener** (like `"وقّف!"`) across same-day videos.
6. Run the permanent 2-step Tunisian Derja check: first `python3 shorts.py check videos/DATE/<slug>/script.json --fix --strict --report`
   (writes `derja_report.md`; catches MSA/Fusha, Moroccan/Egyptian/Levantine/Gulf dialectisms, `STEG` instead of `الستاغ`, digits in `voice`, hook length limits, and repeated same-day hook openers), then do a native-Tunisian read-through (natural word order, Tunisian particles, French technical words in Arabic letters in `voice`, no full Tashkeel clutter). Next run `python3 shorts.py preview videos/DATE/<slug>/script.json` and LOOK at `videos/DATE/<slug>/preview.png` (the hook scene is shown at t = 1 s). Fix any overlap with the red/yellow zones, clutter, empty scenes, or elements off canvas. Repeat until clean.
7. Build everything with the voice: `./run_all.sh DATE` (ElevenLabs-only via `"tts": {"order": ["elevenlabs"]}`, voice `rLV8Kl2ZMHc6XGR1u7PE`; the Derja gate runs automatically before any voice call and refuses to voice on lint errors unless `--skip-derja` is passed). The final videos land in `output/DATE/`, with
   `<slug>_cover.png` (9:16) and `<slug>_cover_square.png` (1:1) next to each one (`make` runs `cover`;
   `python3 shorts.py cover <script>` redoes just the cover). LOOK at each cover: the Arabic must be readable.
   If a video fails, read the error, fix the script, and rerun `./run_all.sh DATE` (finished videos and existing real WAVs whose text didn't change are skipped automatically).
8. Append the 5 topics to `TOPICS.md` (`DATE | videos/DATE/<slug> | topic`), remove them from IDEAS.md if
   they were there, then `git add videos/DATE TOPICS.md IDEAS.md && git commit -m "Daily videos DATE" && git push`.
   (mp4 files are git-ignored; they stay in output/DATE/.)
9. Write `output/DATE/SUMMARY.md`: the 5 topics (and which trend inspired each), each video's file name,
   cover files, chosen hook style + hook text, duration, the Facebook/TikTok caption
   (from script.json "caption" + hashtags), and anything that needs a human check (technical facts you
   weren't 100% sure about, words the voice might mispronounce).

Never: publish to Facebook, commit config.json or API keys, spend credits on `--force` without a reason.
Secrets: API keys (`ELEVENLABS_API_KEY`, plus optional `GOOGLE_TTS_API_KEY` / `GEMINI_API_KEY` if Google TTS is re-enabled) are loaded by run_all.sh from ~/.config/electrician_shorts/secrets.env.
Never open, print, copy, or move that file, never echo $ELEVENLABS_API_KEY / $GOOGLE_TTS_API_KEY / $GEMINI_API_KEY, and never write a key into the repo,
a prompt, a log, or SUMMARY.md. If a key is missing or rejected, say so in SUMMARY.md and stop.

## Swipeable Photo Carousels (`frames` mode — 4-photo stories)
Instead of a video, any `script.json` can be rendered as a swipe-right 9:16 photo story (TikTok Photo Mode compliant `1080×1920` sRGB JPEGs, zero TTS credits):
- **CLI:**
  - `python3 shorts.py frames <script> [--style <slug>] [--slides 4] [--include-outro] [--out DIR] [--skip-derja]`
  - `python3 shorts.py make <script> --format frames [--style <slug>] [--slides 4] [--include-outro] [--tiktok | --no-tiktok]` (runs Derja check → `frames` → optional TikTok photo draft push; skips `animate`/`voice`/`plan`/`build`/`cover`)
  - `./run_all.sh DATE --frames` (or `--format frames`) / `./inspire_flow.sh --script <script> --format frames`
- **Config (`config.json`):** set `"output_format": "frames"` to make photo carousels the default, and customize `"frames": {"count": 4, "include_outro": false, "quality": 92, "swipe_cta": "اسحب لليمين"}`.
- **Slide structure (default 4 slides, `1080×1920` JPEG):**
  - **Slide 1 (always attractive & scroll-stopping):** hook animation frame (`t=1.0s`) with editorial category badge, hero accent frame/glow, huge crisp bold Arabic `hook_text`, swipe-right CTA pill (`"اسحب لليمين ›››"`), and pagination dots (`1/4`).
  - **Slides 2–3:** settled point diagrams (`t=3.2s`) with bold Arabic titles, concise Derja takeaway cards (preferring per-scene `"screen"` with French-Latin tech words over `"voice"`), swipe-right cue, and pagination (`2/4`, `3/4`).
  - **Slide 4:** final point diagram + Mohamed contact CTA bar (`كلّم محمد: 55 39 03 51`, `4/4`), or `assets/outro_bg.jpg` with the glass contact overlay when `--include-outro` / `"include_outro": true` is enabled.
- Outputs land under `frames/` (for `3b1b`) or `frames/<style>/` (for non-default styles) (`slide_01.jpg`..`slide_0N.jpg`, `manifest.json`, `frames_preview.png`) and copy into `output/<date>/<stem>_frames/` when `--out` / `run_all.sh` is used. Visually inspect `frames_preview.png` before pushing.

## TikTok publishing (Draft Mode & Auto-Push)
- **End-of-pipeline auto-push in draft mode:**
  - Configure the `"tiktok"` block in git-ignored `config.json` (or override via `~/.config/electrician_shorts/secrets.env`; never commit `config.json` or secrets!):
    ```json
    "tiktok": {
      "auto_push": false,
      "mode": "inbox",
      "media_type": "auto",
      "privacy": "PUBLIC_TO_EVERYONE",
      "client_key": "",
      "client_secret": "",
      "refresh_token": "",
      "access_token": "",
      "redirect_uri": "",
      "scopes": ["user.info.basic", "video.upload", "video.publish"],
      "photo_base_url": "",
      "photo_upload_cmd": "",
      "photo_cover_index": 0,
      "auto_add_music": true
    }
    ```
  - When `"auto_push": true` in `config.json` OR `--tiktok` is passed to `shorts.py make`, `shorts.py batch`, `run_all.sh`, or `inspire_flow.sh` (and neither `--no-tiktok` nor `--fake` is set), the pipeline automatically pushes the built video or photo carousel to TikTok in **draft mode** (`"mode": "inbox"` → video inbox draft / photo `MEDIA_UPLOAD` draft in the TikTok app).
- **Permissions & OAuth (`shorts.py tiktok-auth`):**
  - Draft uploads require `user.info.basic` + `video.upload` scopes; `video.publish` is only required for direct publishing (`--mode direct`, audited apps only). `python3 shorts.py tiktok-auth` reads `config.json` `tiktok.scopes` and caches tokens in `~/.config/electrician_shorts/tiktok_token.json`.
- **Photo Mode requirements (`PULL_FROM_URL`):**
  - TikTok Content Posting API v2 Photo Posts (`POST /v2/post/publish/content/init/`, `"media_type": "PHOTO"`, `"post_mode": "MEDIA_UPLOAD"` for drafts) require `source: "PULL_FROM_URL"` hosting 2–35 JPEG/WEBP slides on a **TikTok-verified domain**. Set `tiktok.photo_base_url` (and optional `tiktok.photo_upload_cmd` with `{dir}`, `{slug}`, `{style}` placeholders to upload the `slide_*.jpg` folder automatically before calling TikTok).
- **Commands & safety:**
  - `python3 shorts.py tiktok <script> [--media auto|video|photos] [--style <slug>] [--mode inbox|direct] [--privacy ...] [--dry-run] [--force]`
  - Always test payloads safely with `--dry-run` first (prints endpoint + JSON payload without network calls or writing state).
  - Push state is stored in `tiktok.json` (video) and `tiktok_photos.json` (photo carousel) to prevent duplicate uploads; never use `--force` without user approval.
- Caption = script `"tiktok_caption"` (or `"caption"`) + `"tiktok_hashtags"` (or `"hashtags"`). Keep 4–5 hashtags: `#تونس #كهرباء` + 1–2 topic tags + `#fyp`.
- Full manual and scheduled prompts: `MANUAL.md` and `PROMPTS.md`.

## Inspired-shorts flow (when the user gives reference videos)
`./inspire_flow.sh URLs | --list file.txt` → read inspire/<date>/brief.md and the contact sheets → write an ORIGINAL
script (ideas, structure, pacing and hook type only; never their footage, voice or sentences) →
`./inspire_flow.sh --script <script>` (hook, build, ffmpeg dead-air trim, timeline.json) → it asks to save the flow as a
skill (tools/skillify.py). See MANUAL.md section 4.

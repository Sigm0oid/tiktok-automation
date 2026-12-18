# ⚡ Electrician Shorts & Carousels (`tiktok-automation`)

Code-driven **9:16 TikTok & Facebook content pipeline** for a Tunisian home-electricity page — generating **swipeable 4-photo carousels (zero TTS credits)** and **30–45 s animated explainer shorts (ElevenLabs voice + fixed outro)** in authentic spoken **Tunisian Derja**.

- **Zero paid credits needed for carousels:** pure Python (`pycairo` + `Pillow` + `numpy`) + `ffmpeg`/`libass` (`Noto Sans Arabic`, RTL shaping).
- **Permanent 2-step Tunisian Derja gate:** deterministic linter + auto-fixer (`tools/derja_check.py` + `tools/derja_lexicon.json`) blocks non-Tunisian dialectisms, enforces French-Latin technical terms on screen, and protects `الستاغ` pronunciation.
- **Portable & secret-free:** generated media (`output/`, MP4s, rendered slides, audio WAVs) and API keys (`config.json`, `secrets.env`) are strictly git-ignored so you can clone this repo onto any new laptop and start generating in 5 minutes.

---

## 🎨 4 Permanent Preferred Carousel Styles

![Carousel Styles](docs/images/carousel_styles_showcase.jpg)

| Style Slug | Look & Feel | Best For |
|---|---|---|
| **`bold-meme`** *(Default)* | Saturated yellow/red sunburst Slide 1 cover + bold color-block Slides 2–4 with step badges (`1`/`2`/`3`) & friendly home icons | Everyday electrical mistakes, safety hooks, high scroll-stop rate |
| **`chalk-cafe`** | Textured slate chalkboard + walnut wood café frame + hand-drawn chalk doodles & underlines | Comparisons, construction tips, calm educational lists |
| **`soft-pastel-card`** | Warm cream-peach-mint bokeh gradient + elevated white rounded cards + clean flat home illustrations | Appliance safety, seasonal tips, family-friendly guides |
| **`photo-overlay`** | Full-bleed real 9:16 photographs (`<video_dir>/photos/slide_01..04.jpg` or `scene["photo"]`) with unobstructed center subject + frosted dark glass overlays | Visually recognizable setups (TV wall cables, washing machine, sockets) |

> **Video animation styles (`--format video`):** Supports `3b1b` (default) plus **10 pure-Python MotionForge styles** (`swiss-poster`, `blueprint-schematic`, `marker-whiteboard`, `pixel-quest`, `storybook-isometric`, `keynote-dark`, `transit-map`, `halftone-dossier`, `paper-cutout`, `screencast-zoom`) via `--style <slug>`.

---

## 🧭 Pipeline Architecture

```mermaid
flowchart TD
    S["script.json<br/>(Derja voice + French-Latin screen)"] --> H["hooks --pick<br/>(pattern_interrupt opening)"]
    H --> D{"Tunisian Derja Gate<br/>(tools/derja_lexicon.json)"}
    D -- "Lint errors" --> FIX["Fix script or run --fix<br/>(writes derja_report.md)"]
    FIX --> D
    D -- "0 issues (PASS)" --> M{"Output Format"}

    M -- "--format frames<br/>(0 TTS credits)" --> F["tools/carousel.py + cover_styles.py<br/>(4x 1080x1920 sRGB JPEGs + preview)"]
    M -- "--format video<br/>(ElevenLabs + Outro)" --> V["anim_dsl + ElevenLabs TTS + ffmpeg<br/>(1080x1920 MP4 + cover PNGs)"]

    F --> OUT["output/&lt;DATE&gt;/<br/>(local only, git-ignored)"]
    V --> OUT

    OUT --> TT["Optional TikTok Draft Push<br/>(inbox / MEDIA_UPLOAD via shorts.py tiktok)"]
```

---

## 🚀 5-Minute New Laptop Setup

### 1. Clone the repo & install system dependencies

```bash
git clone https://github.com/Sigm0oid/tiktok-automation.git ~/electrician_shorts
cd ~/electrician_shorts
```

**Ubuntu / Debian:**
```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip ffmpeg pkg-config libcairo2-dev fonts-noto-core
```

**macOS (Homebrew):**
```bash
brew install python ffmpeg cairo pkg-config
brew install --cask font-noto-sans-arabic
```

> Verify Arabic font availability: `fc-list | grep -i "Noto.*Arabic"`

### 2. Create a Python virtual environment & install packages

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

*(Optional: `pip install yt-dlp` to enable live YouTube/TikTok trend scraping in `python3 shorts.py trends`.)*

### 3. Configure local settings & secrets (never committed)

```bash
cp config.example.json config.json
```

Store API keys outside the repo in `~/.config/electrician_shorts/secrets.env` (`run_all.sh` and `shorts.py` load it automatically):

```bash
mkdir -p ~/.config/electrician_shorts
cat <<'EOF' > ~/.config/electrician_shorts/secrets.env
# Only needed for --format video (carousels use 0 TTS credits):
ELEVENLABS_API_KEY=your_elevenlabs_key_here

# Optional: only needed if pushing drafts to TikTok (MEDIA_UPLOAD / inbox):
# TIKTOK_CLIENT_KEY=...
# TIKTOK_CLIENT_SECRET=...
# TIKTOK_REFRESH_TOKEN=...
EOF
chmod 600 ~/.config/electrician_shorts/secrets.env
```

### 4. Verify offline (zero API keys or credits required)

```bash
# Run the full unit test suite (Derja linter, 4 carousel styles, TikTok pipeline)
python3 -m unittest discover -s tests

# Render a sample 4-slide swipeable carousel locally (0 TTS credits)
python3 shorts.py frames videos/2026-12-15/chta_ytayyah_dhaw/script.json --slides 4
```

Open `videos/2026-12-15/chta_ytayyah_dhaw/frames/bold-meme/frames_preview.png` to inspect all 4 slides!

---

## ⚡ Daily Commands Cheat Sheet

| Task | Command | Notes |
|---|---|---|
| **Build 1 carousel (0 credits)** | `python3 shorts.py make videos/<DATE>/<slug>/script.json --format frames --slides 4 --out output/<DATE> --no-tiktok` | Uses `script.json` `"style"` (default: `bold-meme`); auto-uses `<vdir>/photos/slide_01..04.jpg` for `photo-overlay` |
| **Build all carousels for a date** | `./run_all.sh <DATE> --frames --no-tiktok` | Copies all rendered slide folders into `output/<DATE>/` |
| **Build 1 animated video** | `python3 shorts.py make videos/<DATE>/<slug>/script.json --format video --style swiss-poster` | Runs Derja gate → animate → ElevenLabs voice → build + outro → covers |
| **Offline video smoke test** | `FAKE=1 ./run_all.sh 2026-12-02` | Tests the full video pipeline without spending ElevenLabs credits |
| **Tunisian Derja lint + auto-fix** | `python3 shorts.py check videos/<DATE>/<slug>/script.json --fix --strict --report` | Enforces Tunisian Derja, French-Latin on-screen terms, `الستاغ`, and writes `derja_report.md` |
| **Add pattern-interrupt hook** | `python3 shorts.py hooks videos/<DATE>/<slug>/script.json --pick` | Inserts Scene 1 (`pattern_interrupt`) and shifts existing clips/voices cleanly |
| **Preview animation layout** | `python3 shorts.py preview videos/<DATE>/<slug>/script.json` | Shades title/caption safe zones so you can check overlaps before voicing |
| **Refresh daily trends** | `python3 shorts.py trends` | Saves YouTube/TikTok electrical trends to `trends/<DATE>.json` (optional) |
| **Push carousel/video to TikTok Drafts** | `python3 shorts.py tiktok videos/<DATE>/<slug>/script.json --media photos --mode inbox --dry-run` | Remove `--dry-run` once TikTok OAuth & `photo_base_url` are set (draft mode only) |
| **Daily 2-carousel automation** | See **`PROMPTS.md` Section 2b** | Ready-to-paste Antigravity `/automation` prompt (07:00 daily, 1 `photo-overlay` + 1 `bold-meme`, no auto-upload) |

---

## 📦 What's Tracked in Git vs. Git-Ignored

This repository tracks **source code, style templates, scripts, and topic history** — and strictly ignores **generated media results and secrets**.

| Category | Tracked in Git? | Paths |
|---|:---:|---|
| Pipeline & style engines | ✅ Yes | `shorts.py`, `run_all.sh`, `inspire_flow.sh`, `tools/*.py`, `tools/derja_lexicon.json`, `requirements.txt` |
| Skills & style specs | ✅ Yes | `.agents/skills/motionforge/`, `.claude/skills/`, `skills/` |
| Automated test suite | ✅ Yes | `tests/test_derja_check.py`, `tests/test_carousel.py`, `tests/test_tiktok_pipeline.py` |
| Scripts & Derja audit reports | ✅ Yes | `videos/**/script.json`, `videos/**/derja_report.md` |
| Topic trackers & docs | ✅ Yes | `TOPICS.md`, `IDEAS.md`, `UPLOAD_LOG.md`, `AGENTS.md`, `PROMPTS.md`, `MANUAL.md`, `README.md` |
| Base template & README showcase | ✅ Yes | `assets/outro_bg.jpg`, `docs/images/carousel_styles_showcase.jpg`, `config.example.json` |
| **Rendered carousels & shorts** | ❌ Ignored | `output/`, `videos/**/frames/`, `videos/**/photos/`, `videos/**/*.mp4`, `videos/**/cover*.png`, `videos/**/preview*` |
| **Intermediate clips & audio** | ❌ Ignored | `videos/**/clips/`, `videos/**/work/`, `videos/**/*.wav`, `videos/**/*.mp3`, `assets/outro_voice.*`, `library/`, `trends/` |
| **Secrets & local config** | ❌ Ignored | `config.json`, `.env`, `*.env`, `secrets.env`, `tiktok_token.json` |

---

## 🗂️ Repository Map

```text
.
├── shorts.py                  # Main CLI pipeline (make, frames, check, hooks, preview, trends, tiktok drafts)
├── run_all.sh                 # Batch builder -> output/<DATE>/
├── config.example.json        # Template config (copy to git-ignored config.json)
├── requirements.txt           # Core Python deps (pycairo, Pillow, numpy)
├── tools/
│   ├── carousel.py            # 9:16 swipeable 4-photo carousel renderer
│   ├── cover_styles.py        # 4 permanent preferred non-technical styles
│   ├── anim_dsl.py            # Declarative JSON animation engine (9:16)
│   ├── anim_styles.py         # 3b1b + 10 pure-Python MotionForge video styles
│   ├── derja_check.py         # 2-step Tunisian Derja linter + deterministic auto-fixer
│   ├── derja_lexicon.json     # Permanent Tunisian lexicon & banned-word rules
│   ├── hooks.py               # Pattern-interrupt & scroll-stop hook generator
│   ├── trim.py                # Dead-air silence trimmer for rendered videos
│   ├── inspire.py             # Reference-video brief & contact-sheet builder
│   └── trends.py              # YouTube + TikTok trend fetcher
├── videos/<DATE>/<slug>/      # script.json + derja_report.md (media outputs git-ignored)
├── tests/                     # Unit tests (Derja gate, carousel styles, TikTok pipeline)
├── docs/images/               # README showcase graphics
├── assets/outro_bg.jpg        # Fixed outro backdrop for video mode
├── TOPICS.md                  # Full history of covered topics (prevents repeats)
├── UPLOAD_LOG.md              # Uploaded videos/carousels & redo queue
├── IDEAS.md                   # Backlog of upcoming home-electricity topics
├── AGENTS.md                  # Complete content, dialect, animation & QA rules
└── PROMPTS.md                 # Copy-paste prompts for daily automation & setup
```

---

## 📋 Content & Safety Rules (Quick Reference)

Read [`AGENTS.md`](AGENTS.md) before writing new scripts. Key rules enforced automatically by `shorts.py check`:

- **On-screen vs. `voice` split:** technical terms on screen (`topic`, `title`, `hook_text`, `caption`, per-scene `"screen"`) are always written in **French Latin** (`disjoncteur`, `différentiel`, `prise`, `faux plafond`, `multiprise`, `électricien`), while TTS `voice` uses Arabic-letter phonetics with zero digits.
- **Authentic Tunisian Derja:** always `الستاغ` in Arabic text, `قصّ`/`يقصّ` for power cuts, `تسكير الحيوط` / `قبل ما تسكّر الحيط` for wall closing, `مشربكة`/`باينين` for messy cables; never `الغين`/`gaine`, `مدلّية`, `طاح` (for power cuts), `البغلي`, or `التلبيس`.
- **Safe electrical advice only:** NF C 15-100 / Tunisian safety standards; never recommend bypassing the `différentiel` or working live. Every caption ends with Mohamed's contact CTA (`55 39 03 51`).

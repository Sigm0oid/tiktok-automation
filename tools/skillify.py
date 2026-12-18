#!/usr/bin/env python3
"""Save the "inspired shorts" flow as a reusable agent skill (Claude Code / Antigravity style SKILL.md).

Usage: python3 tools/skillify.py [--name inspired-shorts] [--dest .claude/skills]
Writes <dest>/<name>/SKILL.md (and a copy under skills/<name>/ for other agents).
"""

import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SKILL = """---
name: {name}
description: >-
  Makes an original Tunisian-electrician short inspired by reference videos the user gives (URLs or a
  txt list): downloads them with yt-dlp, transcribes with Whisper, measures pacing/hook/silence with
  ffmpeg, writes an ORIGINAL authentic Tunisian Derja script from the brief, runs the permanent 2-step
  Tunisian Derja gate (tools/derja_check.py + tools/derja_lexicon.json, writes derja_report.md, refuses
  to voice on lint errors), opens with a pattern_interrupt hook (varied same-day openers), builds it
  with the electrician_shorts pipeline (3b1b / MotionForge animations, ElevenLabs-only TTS via config
  tts.order, captions), cuts dead air with ffmpeg, and can export a timeline for Remotion or HyperFrames.
  Use when the user says "inspired by these videos", passes video links/a list, or asks to remake a
  style. Never copies footage, voice or sentences.
---

# Inspired shorts

Repo: electrician_shorts (read AGENTS.md first: content, language, animation, Derja check, pattern-interrupt hook, and safety rules).

## Steps
1. Inputs: video URLs as arguments and/or a txt file (one URL or local path per line).
2. Analyze:
   `python3 shorts.py inspire <URL ...> [--list videos.txt]`
   → `inspire/<date>/brief.md` + `brief.json` (median shot length, cuts/min, first cut, speech pace,
   silence ratio, recurring hook patterns) and per video `contact.png`, `transcript.json`.
   Look at the contact sheets. Use the transcripts only to understand ideas.
3. Write an ORIGINAL script: `videos/<date>/<slug>/script.json` (template: videos/2026-12-02/bit_banou).
   Borrow structure, pacing and hook type from the brief; write new text in authentic spoken Tunisian
   Derja using natural word order and Tunisian particles (`باش، توّا، برشا، فمّا، موش، تي، يزّي، هكّا،
   قدّاش، كيفاش، علاش`), zero MSA/Fusha and zero Moroccan/Algerian/Egyptian/Levantine/Gulf dialectisms.
   Keep French technical words written in **Arabic letters in `voice`** (`ديجونكتور، ديفرنسيال، بريز،
   طابلو، كليماتيزور، السخّان، الفريجيدار، الليد، الغين، البانوات، الفاز، النوتر، الأرض، إلكتريسيان،
   الستاغ`) so ElevenLabs pronounces them cleanly — never MSA translations, no full Tashkeel clutter,
   zero digits in `voice`. **Permanent STEG rule:** ALWAYS write `الستاغ` in `voice`, `title`,
   `hook_text`, and `caption` (never `STEG`, `S.T.E.G`, `ستيغ`, or `إس تي إي جي`); keep `"STEG"` and
   other technical labels in French Latin **inside `anim` JSON only**. Design our own anim JSON scenes
   with scene length ≈ the brief's median shot length. Never reuse reference footage, audio, voice,
   on-screen text or full sentences.
4. Hook (mandatory `pattern_interrupt` default): `python3 shorts.py hooks <script> --pick`
   (applies `pattern_interrupt` with hard glitch/RGB split/freeze-frame + `scratch`/`glitch` SFX;
   vary hook openers across same-day videos so you never repeat `"وقّف!"` on every video; pass
   `--pick <N>` only if another hook style is specifically requested).
5. Permanent 2-step Tunisian Derja gate & layout preview:
   Step 1: `python3 shorts.py check <script> --fix --strict --report` (runs `tools/derja_check.py`
   backed by `tools/derja_lexicon.json`, writes `derja_report.md`; also runs automatically before any
   voice call in `voice`, `make`, `batch`, `run_all.sh`, and `inspire_flow.sh` and refuses to voice on
   lint errors unless `--skip-derja` is passed). Step 2: native-Tunisian read-through for natural word
   order and varied openers. Then `python3 shorts.py preview <script>` and inspect `preview.png`.
6. Build: `python3 shorts.py make <script> [--style <slug>]` (ElevenLabs-only via `config.json`
   `"tts": {{"order": ["elevenlabs"]}}`, voice `rLV8Kl2ZMHc6XGR1u7PE`; re-enable Google TTS later via
   `"tts": {{"order": ["google", "elevenlabs"]}}` or `--tts google`; offline test: add `--fake`).
   For surgical partial re-voicing (e.g. hook only): `python3 shorts.py voice <script> --scenes 0`.
7. Cut dead air: `python3 shorts.py trim <script> --replace` (keeps the hook's first 3 s; `--mode both`
   only cuts where the picture is frozen too; `--dry-run` to see the cuts first).
8. Optional other renderer: `python3 shorts.py timeline <script>` → `timeline.json` (scene times, voice wavs,
   word timings, texts, anim specs). Feed it to the Remotion or HyperFrames skill to render an alternative
   look, then run step 7 on that render.
9. Optional publish: `python3 shorts.py tiktok <script>` (inbox draft; never `--force`).
10. Report: brief highlights, what you borrowed (ideas only), output files, durations before/after trim.

## Tools
- yt-dlp (download, subtitles), Whisper (faster-whisper or openai-whisper; falls back to subtitles),
  ffmpeg/ffprobe (scene, silence, freeze detection, trimming, `scratch`/`glitch`/`cinematic_hit` SFX),
  pycairo (3b1b + MotionForge animations), `tools/derja_check.py` + `tools/derja_lexicon.json`
  (permanent Tunisian Derja linter + auto-fixer), ElevenLabs TTS (`"tts": {{"order": ["elevenlabs"]}}`,
  voice `rLV8Kl2ZMHc6XGR1u7PE`; optional Google TTS re-enableable via `tts.order`, keys in
  `~/.config/electrician_shorts/secrets.env`), optional Remotion / HyperFrames.
"""


def main():
  ap = argparse.ArgumentParser()
  ap.add_argument("--name", default="inspired-shorts")
  ap.add_argument("--dest", default=str(ROOT / ".claude" / "skills"))
  a = ap.parse_args()
  text = SKILL.format(name=a.name)
  written = []
  for base in (Path(a.dest), ROOT / "skills"):
    d = base / a.name
    d.mkdir(parents=True, exist_ok=True)
    (d / "SKILL.md").write_text(text, encoding="utf-8")
    written.append(d / "SKILL.md")
  for w in written:
    print(f"Skill saved: {w}")


if __name__ == "__main__":
  main()

# Prompts for Antigravity

Three prompts:
1. **Setup + first run** (once, by hand): checks the machine, the repo and the keys, then makes today's videos.
2. **Daily** (scheduled automation): trends → 5 new ideas → 5 animated videos (with a hook and a cover) in `output/<date>/`.
3. **Inspired shorts** (on demand or scheduled): reference URLs in `inspire_queue.txt` → brief → 1–3 original videos with dead-air trimming in `output/<date>/`.

All three rely on `AGENTS.md` in the repo, which holds all the rules (Derja, layout, facts, outro).
Keep the prompts short and put any new rules in AGENTS.md.

---

## 1. Setup + first run (paste once)

```
You are working in my GitHub repo "electrician_shorts" (local clone: ~/electrician_shorts; adjust if different).
It generates Tunisian-Derja electrician shorts with 3Blue1Brown-style animations and an ElevenLabs voice.

Do this, in order, and stop to ask me only if something is truly blocking:
1. Read AGENTS.md and README.md completely.
2. Check the environment: python3 (>=3.9), ffmpeg, ffprobe, pycairo (`python3 -c "import cairo"`;
   if missing run `pip install -r requirements.txt`), yt-dlp (optional). Install what's missing if you can.
3. Check config.json exists (if not, copy config.example.json and tell me to fill voice.voice_id).
   Check its "language" ("derja" or "msa"; ask me if unsure which one I want).
   Check ELEVENLABS_API_KEY is set in the environment or in config.json. Never print the key.
4. Offline smoke test: `FAKE=1 ./run_all.sh 2026-12-02` must produce output/2026-12-02/bit_banou.mp4.
   Then delete videos/2026-12-02/bit_banou/bit_banou.mp4 and output/2026-12-02/ (it was only a test).
5. Run the "Daily routine" from AGENTS.md once for today's date (5 new topics, preview check, ./run_all.sh DATE,
   update TOPICS.md, commit and push, write output/DATE/SUMMARY.md).
6. Tell me where the 5 videos are and paste SUMMARY.md.
Never publish to Facebook. Never commit config.json or keys.
```

---

## 2. Daily scheduled prompt (cron, e.g. every day 07:00)

```
Daily run for my repo "electrician_shorts" (local clone: ~/electrician_shorts).
Follow AGENTS.md exactly, section "Daily routine", with DATE = today's date (YYYY-MM-DD):
- git pull, read AGENTS.md, TOPICS.md, IDEAS.md
- `python3 shorts.py trends` (today's trending hashtags, hook patterns, topic ideas; go on if it fails offline)
- pick 5 NEW topics (not in TOPICS.md), preferring what trends today (safe topics only)
- write videos/DATE/<slug>/script.json for each (authentic Tunisian Derja, French tech words in Arabic letters in
  voice, no full Tashkeel clutter, ALWAYS الستاغ — never STEG/ستيغ — in Arabic text, French Latin labels in anim JSON)
- for each: `python3 shorts.py hooks <script> --pick` (mandatory pattern_interrupt default; vary openers across
  same-day videos so you never repeat "وقّف!" on every video)
- run the 2-step Tunisian Derja check (`python3 shorts.py check <script> --fix --strict --report` + native-Tunisian
  read-through using Tunisian particles باش، توّا، برشا، فمّا، موش، تي، يزّي، هكّا، قدّاش، كيفاش، علاش)
- run `python3 shorts.py preview ...` for each and look at preview.png; fix overlaps with the red/yellow zones
- run `./run_all.sh DATE` (or `./run_all.sh DATE --frames` when `output_format` is `"frames"` for 4-photo swipeable
  carousels with zero TTS credits; add `--tiktok` or enable `config.json` `tiktok.auto_push: true` to push drafts to
  TikTok in `inbox` / `MEDIA_UPLOAD` draft mode at the end of the pipeline; Derja gate blocks voice/build on lint errors;
  outputs land in `output/DATE/`). Inspect every cover or `frames_preview.png`; fix and rerun if anything fails
- append to TOPICS.md, commit videos/DATE + TOPICS.md + IDEAS.md, push
- write output/DATE/SUMMARY.md (topics + trend behind each, files, covers, hook used, durations, captions,
  things for me to double-check)
If ElevenLabs fails (no credits, bad key), still commit the scripts, write the error in SUMMARY.md, and stop.
Never publish to Facebook, never commit config.json or API keys, never use --force.
```

---

## 2b. Daily 2-Carousel Automation (07:00 — frames only, zero TTS credits, no auto-upload)

Paste this directly into Antigravity `/automation` (daily at `07:00` `Africa/Tunis`) to generate **2 daily 4-photo swipeable carousels** (`1080×1920` sRGB JPEGs) in `output/$DATE/` — **Carousel 1 in `photo-overlay`** (with 4 freshly generated vertical 9:16 topic photographs, same style as `salon_tv_prises_propre`) and **Carousel 2 in `bold-meme`** (same style as `chta_ytayyah_dhaw`) — with **zero TTS credits** and **zero auto-uploads**:

```
Daily 2-carousel run for my repo "electrician_shorts" (workspace: ~/electrician_shorts). Do everything without asking me — CAROUSEL FRAMES ONLY (do NOT render videos, do NOT spend any TTS credits, and do NOT upload/push to TikTok or Facebook!).
Secrets live in ~/.config/electrician_shorts/secrets.env and git-ignored config.json: NEVER open, print, echo, or commit secrets or config.json.

1. Read AGENTS.md, TOPICS.md, IDEAS.md, and UPLOAD_LOG.md completely. If `.git` is configured with a remote, run `git pull --rebase`.
2. Let DATE=$(date +%F). Run `python3 shorts.py trends` and read `trends/$DATE.json` (if offline or blocked, note it and continue).
3. Pick **2 NEW uncovered topics** NOT in TOPICS.md (preferring today's trends + IDEAS.md backlog + practical Tunisian home-electricity mistakes; safe NF C 15-100 / Tunisian advice only) and assign their exact styles in `script.json`:
   - **Carousel 1 (`"style": "photo-overlay"`, same style as `salon_tv_prises_propre`)**: pick a visually photogenic home-electricity topic and generate **4 realistic vertical 9:16 photographs** matching Slides 1–4 (clean central hero subject with breathing room top & bottom for the frosted dark glass text bars), saving them to `videos/$DATE/<slug1>/photos/slide_01.jpg` .. `slide_04.jpg`.
   - **Carousel 2 (`"style": "bold-meme"`, same style as `chta_ytayyah_dhaw`)**: vibrant yellow/red sunburst Slide 1 cover + cohesive bold color-block Slides 2–4 with step badges (`1`/`2`/`3`) and friendly everyday-home vector icons.
4. For each of the 2 topics, write `videos/$DATE/<slug>/script.json` (without the hook scene yet):
   - Authentic spoken Tunisian Derja (particles: باش، توّا، برشا، فمّا، موش، تي، يزّي، هكّا، قدّاش، كيفاش، علاش); ZERO MSA/Fusha and ZERO Moroccan/Algerian/Egyptian/Levantine/Gulf dialectisms.
   - **Strict on-screen vs. `voice` split**: write ALL on-screen technical words (`topic`, `title`, `hook_text`, `caption`, and per-scene `"screen"` takeaway on body scenes) in **French Latin letters** (`disjoncteur`, `différentiel`, `prise`, `tableau`, `faux plafond`, `chauffage`, `multiprise`, `rallonge`, `thermostat`, `boîte`, `spots LED`, `plomberie`, `électricien`, `fibre`, `HDMI`, `Wi-Fi`); keep Arabic-letter French technical terms ONLY in `voice` (for TTS pronunciation), no full Tashkeel clutter, zero digits in `voice`.
   - **Forbidden words (permanent)**: NEVER use `الغين`/`غين`/`gaine` (rephrase naturally as `الخيوط في الحيط`/`في السقف`), NEVER use `طاح`/`يطيح`/`يطيّح` for power cuts (always `قصّ`/`يقصّ`), NEVER use `مدلّية` (use `مشربكة`/`باينين`), and NEVER use **`البغلي`/`بغلي`** OR **`التلبيس`/`تلبيس`** (always use `تسكير الحيوط` / `قبل ما تسكّر الحيط`).
   - Permanent STEG rule: ALWAYS write `الستاغ` in `voice`, `screen`, `title`, `hook_text`, `caption`, and `topic` (never `STEG`, `S.T.E.G`, `ستيغ`, `إس تي إي جي`); keep `"STEG"` and technical labels in French Latin ONLY inside `anim` JSON (`x 80..1000`, `y 380..1280`).
   - Include high-reach Tunisian hashtags (`#تونس #كهرباء` + 1–2 topic tags + `#fyp`) and end every `caption` with:
     `تحب استشارة محترفة؟ كلّم محمد على 55 39 03 51 ولا ابعثلنا في الإنبوكس.`
5. Apply the mandatory `pattern_interrupt` hook to each script: `python3 shorts.py hooks videos/$DATE/<slug>/script.json --pick`. Ensure both hooks are truthful, scroll-stopping, ≤ 5 words in `hook_text`, and have **2 distinct Tunisian openers** (never repeat the same opener on the same day).
6. Run the permanent 2-step Tunisian Derja gate on both scripts:
   - Step 1: `python3 shorts.py check videos/$DATE/<slug>/script.json --fix --strict --report` (MUST pass with 0 issues and write `derja_report.md`).
   - Step 2: Native-Tunisian read-through verifying natural word order, Tunisian particles, `الستاغ`, French-Latin on screen, zero banned words, and varied openers.
7. Build the **2 swipeable 4-photo carousels ONLY** (`--no-tiktok`, zero video rendering, zero TTS credits):
   - Run `python3 shorts.py make videos/$DATE/<slug>/script.json --format frames --slides 4 --out output/$DATE --no-tiktok` for each of the 2 scripts (`shorts.py` automatically picks up `videos/$DATE/<slug1>/photos/slide_01..04.jpg` for `photo-overlay`).
   - Visually inspect BOTH `output/$DATE/<stem>_frames/frames_preview.png` sheets via `read_file`: verify Slide 1 is an attractive scroll-stopping hook cover with crisp bold Arabic `hook_text` + swipe-right CTA (`"اسحب لليمين ›››"`) + `1/4` dots, Slides 2–4 match the same visual family with crisp Arabic + French-Latin titles/takeaways (and unobstructed real topic photos on Carousel 1), readable LTR phone number `55 39 03 51` on Slide 4, and ZERO overlap or clipping. Fix and re-render if needed.
8. **Do NOT upload or push to TikTok or Facebook** (`--no-tiktok` only; leave publishing strictly to the user).
9. Append the 2 new topics to `TOPICS.md` (tagged `[CAROUSEL READY]`), remove any used backlog entries from `IDEAS.md`, and write `output/$DATE/CAROUSEL_SUMMARY.md` listing both carousel folders (`output/$DATE/<stem>_frames/slide_01..04.jpg`), `frames_preview.png`, style (`photo-overlay` / `bold-meme`), hook text, and **ready-to-post descriptions (captions with Mohamed's `55 39 03 51` CTA + hashtags)**.
10. If `.git` has a configured remote, commit & push ONLY safe tracked files (`git add videos/$DATE TOPICS.md IDEAS.md && git commit -m "Daily 2 carousels $DATE" && git push`). Never commit `config.json`, secrets, `output/`, or media binaries.
```

## 3. Inspired shorts (automation: videos inspired by references you queue)

Put reference URLs in `inspire_queue.txt` (one per line), push, and let this prompt run (on demand or scheduled).
Skill used: `.claude/skills/inspired-shorts/SKILL.md` (copy in `skills/inspired-shorts/`).

```
Inspired-shorts run for my repo electrician_shorts at ~/electrician_shorts. Do everything without asking me.
Secrets are in ~/.config/electrician_shorts/secrets.env (run_all.sh / inspire_flow.sh load it): never open,
print or copy that file.
1. cd ~/electrician_shorts && git pull --rebase. Read AGENTS.md and .claude/skills/inspired-shorts/SKILL.md fully.
2. DATE=$(date +%F). Read inspire_queue.txt (ignore # lines). If it has no URLs, write "queue empty" in
   output/$DATE/INSPIRED_SUMMARY.md and stop.
3. Run `./inspire_flow.sh --list inspire_queue.txt --save-skill no`. Read inspire/$DATE/brief.md and look at every
   inspire/$DATE/*/contact.png.
4. Read TOPICS.md. Write 1 to 3 ORIGINAL videos inspired by the brief (structure, pacing, hook type, topic angle
   only; never their footage, voice, on-screen text or sentences; never a topic already in TOPICS.md):
   videos/$DATE/<slug>/script.json, following AGENTS.md (authentic Tunisian Derja, French tech terms in Arabic
   letters in voice, no full Tashkeel clutter, ALWAYS الستاغ — never STEG/ستيغ — in Arabic text, French Latin
   labels in anim JSON, scene length close to the brief's median shot length when it has one).
5. For each script: apply `python3 shorts.py hooks <script> --pick` (pattern_interrupt with varied same-day openers),
   run the 2-step Derja gate (`python3 shorts.py check <script> --fix --strict --report` + native Tunisian review),
   run `python3 shorts.py preview <script>` and LOOK at preview.png (fix overlaps), then
   `./inspire_flow.sh --script <script> --save-skill no` (or add `--format frames` for a 4-photo swipeable carousel,
   and `--tiktok` — or `config.json` `tiktok.auto_push: true` — to auto-push TikTok drafts in `inbox` / `MEDIA_UPLOAD`
   mode; note TikTok Photo Posts require `tiktok.photo_base_url` on a TikTok-verified domain).
6. Move the processed URLs from inspire_queue.txt to inspire_done.txt as "DATE | url | videos/$DATE/<slug>".
   Append the new topics to TOPICS.md.
7. Back up to git: git add videos/$DATE inspire/$DATE/brief.md inspire_queue.txt inspire_done.txt TOPICS.md
   .claude skills && git commit -m "Inspired videos $DATE" && git push.
   (Downloads, transcripts and mp4s are git-ignored on purpose.)
8. Write output/$DATE/INSPIRED_SUMMARY.md: the references, what you borrowed (ideas only), each new video's
   file, duration before/after trim, captions + hashtags, and anything I must double-check.
Never use --force, never commit config.json or secrets, never print a key. If a download, ElevenLabs or TikTok
fails, still commit what you have, explain the error in the summary, and stop.
```

### Scheduling

#### Option A: Antigravity Scheduled Automations (recommended)
Antigravity supports recurring background automations natively:

1. **Interactive setup (easiest):** Open this repo in Antigravity, run `/automation` in chat, pick your cadence and time (e.g., daily at `07:00` `Africa/Tunis` for Prompt 2, or weekly for Prompt 3), paste the prompt, run the optional test run to record permissions, then enable it in the **Automations** dashboard (**Scheduled Tasks** in the sidebar).
2. **Manual config (`sidecar.json`):** Create `~/.gemini/config/sidecars/electrician-shorts-daily/sidecar.json` (and optionally a second one such as `electrician-shorts-inspired/sidecar.json` for Prompt 3), then enable it in the **Automations** dashboard:

```json
{
  "builtin": "schedule",
  "args": [
    "CRON_TZ=Africa/Tunis 0 7 * * *",
    "agentapi",
    "new-conversation",
    "--",
    "<paste Prompt 2 here on one line>"
  ],
  "restart_policy": "always",
  "display_name": "Electrician Shorts Daily",
  "description": "Every day at 07:00 (Africa/Tunis): trends, 5 new videos with hooks & covers, push, write SUMMARY.md.",
  "agent_permissions": {
    "workspace_uris": ["file:///home/<you>/electrician_shorts"],
    "access_grants": [
      "command(git pull)",
      "command(git add)",
      "command(git commit)",
      "command(git push)",
      "command(python3 shorts.py)",
      "command(./run_all.sh)"
    ]
  }
}
```

Notes:
- Always prefix the 5-field cron expression with an IANA timezone (`CRON_TZ=Africa/Tunis ...`), and replace `/home/<you>/electrician_shorts` with your actual clone path.
- By default each scheduled run starts a fresh conversation. Add `"--reuse-conversation"` right after the cron string in `args` only if you want runs to continue one conversation.
- Unattended automations auto-deny unapproved commands, so run the prompt once manually (or via `/automation`'s test run) to verify `access_grants`. For Prompt 3, also add `"command(./inspire_flow.sh)"`.
- Run on a machine with normal internet access (GitHub, ElevenLabs, YouTube/TikTok) and `~/.config/electrician_shorts/secrets.env` configured. Logs are saved under `~/.gemini/antigravity/sidecar_data/<sidecar-id>/logs/`.

#### Option B: System `cron` with Antigravity CLI (`agy`)
If you prefer `crontab -e` with the Antigravity CLI (`agy`), authenticate `agy` once on that machine and run it headlessly with `-p` (`--prompt`):

```bash
0 7 * * * cd ~/electrician_shorts && agy -p "Daily run for my repo electrician_shorts. Follow AGENTS.md section Daily routine for today's date." >> output/cron.log 2>&1
```

#### Option C: Plain `cron` without an agent (rebuilds existing scripts only)
Cannot invent new ideas or write scripts — only builds scripts already in `videos/`:

```bash
0 7 * * * cd ~/electrician_shorts && git pull --rebase && ./run_all.sh >> output/cron.log 2>&1
```
(`run_all.sh` loads `~/.config/electrician_shorts/secrets.env` automatically, so never put `ELEVENLABS_API_KEY` inline in `crontab`.)

### Cost per day (approximate)
5 videos × ~450 characters ≈ 2,300 ElevenLabs credits/day ≈ 70k/month, which is more than the Starter plan
(30k). For daily runs, take **Creator** (121k/month), or make 5 videos every 2–3 days instead.

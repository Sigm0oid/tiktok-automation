# MANUAL: every command, in order

Copy-paste friendly. Secrets are **environment variables** (never in the repo).
Replace `~/electrician_shorts` if your clone lives elsewhere.

---

## 0. One-time setup

### 0.1 Clone + dependencies
```bash
git clone git@github.com:<you>/electrician_shorts.git ~/electrician_shorts
cd ~/electrician_shorts
sudo apt install -y ffmpeg python3-pip           # Mac: brew install ffmpeg
pip install -r requirements.txt                  # pycairo (animations)
pip install -U yt-dlp                            # trends (YouTube/TikTok search)
cp config.example.json config.json               # local settings, git-ignored
```
Edit `config.json` (git-ignored):
- `"output_format"`: `"video"` (default) or `"frames"` (4-photo swipeable carousel, zero TTS credits), plus `"frames": {"count": 4, "include_outro": false, "quality": 92, "swipe_cta": "اسحب لليسار"}`.
- `"tts": {"order": ["elevenlabs"]}`, `voice.voice_id` (default `rLV8Kl2ZMHc6XGR1u7PE`), `"language": "derja"` or `"msa"`, and `"outro": {"image": "assets/outro_bg.jpg", ...}` (fixed outro frame rendered with Mohamed's contact overlay across all styles — `3b1b` and MotionForge). To re-enable Google TTS later, set `"tts": {"order": ["google", "elevenlabs"]}` (or `["google"]`) and keep `GOOGLE_TTS_API_KEY` / `GEMINI_API_KEY` in `secrets.env`.
- `"tiktok"`: you can configure TikTok draft auto-push, OAuth permissions (`scopes`), credentials, and Photo Mode hosting (`photo_base_url`, `photo_upload_cmd`) directly in local git-ignored `config.json` OR via `~/.config/electrician_shorts/secrets.env` (env vars override `config.json` when set). Never commit `config.json` or keys.

### 0.2 Secrets as environment variables
One file outside the repo. `run_all.sh` loads it automatically.
```bash
mkdir -p ~/.config/electrician_shorts
cat > ~/.config/electrician_shorts/secrets.env <<'EOF'
ELEVENLABS_API_KEY=sk_xxx
TIKTOK_CLIENT_KEY=xxx
TIKTOK_CLIENT_SECRET=xxx
TIKTOK_REDIRECT_URI=https://your-registered-redirect/callback
TIKTOK_REFRESH_TOKEN=xxx
TIKTOK_MODE=inbox
TIKTOK_PRIVACY=PUBLIC_TO_EVERYONE
EOF
chmod 600 ~/.config/electrician_shorts/secrets.env
```
For manual `shorts.py` commands in a new terminal, load the file first:
```bash
set -a; . ~/.config/electrician_shorts/secrets.env; set +a
```

### 0.3 TikTok app, permissions & draft auto-push (once)
1. https://developers.tiktok.com → **Manage apps → Create app**.
2. Add products **Login Kit** and **Content Posting API**:
   - **Draft mode (`"mode": "inbox"` — recommended):** needs scopes `user.info.basic` and `video.upload` (sends videos to your TikTok inbox and photo carousels via `MEDIA_UPLOAD` as drafts in the TikTok app).
   - **Direct publish (`"mode": "direct"`):** additionally requires `video.publish` (audited apps only; unaudited apps are forced to `SELF_ONLY`).
3. Register a **redirect URI** (https, a page you own; it only needs to load). Copy the **Client key**, **Client secret**, and **redirect URI** into `config.json`'s `"tiktok"` block (git-ignored) or into `~/.config/electrician_shorts/secrets.env`:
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
   - Set `"auto_push": true` if you want `shorts.py make`, `run_all.sh`, and `inspire_flow.sh` to push every finished video or photo carousel to TikTok drafts automatically at the end of the pipeline (override per run with `--tiktok` or `--no-tiktok`).
   - **Photo Mode (`frames`) hosting requirement:** TikTok's Content Posting API v2 Photo endpoint (`POST /v2/post/publish/content/init/`, `"post_mode": "MEDIA_UPLOAD"` for drafts, `"media_type": "PHOTO"`) requires `source: "PULL_FROM_URL"` on a **TikTok-verified domain**. Set `"photo_base_url"` to the public HTTPS URL prefix where your slide folders live, and optionally set `"photo_upload_cmd"` (e.g. `rclone copy {dir} remote:bucket/{slug}_{style}` using `{dir}`, `{slug}`, `{style}` placeholders) so slides upload automatically before TikTok pulls them.
4. Get the refresh token (log in with the page's TikTok account):
```bash
cd ~/electrician_shorts && set -a; . ~/.config/electrician_shorts/secrets.env; set +a
python3 shorts.py tiktok-auth                    # prints OAuth URL using config.json tiktok.scopes
python3 shorts.py tiktok-auth --code '<code>'    # saves tokens to ~/.config/electrician_shorts/tiktok_token.json
```
After this the token cache keeps itself fresh (`refresh_token` is only the fallback).
5. Dry-run before your first live API push (prints exact endpoint + JSON payload without sending anything):
```bash
python3 shorts.py tiktok videos/$DATE/<slug>/script.json --dry-run
python3 shorts.py tiktok videos/$DATE/<slug>/script.json --media photos --dry-run
```

Notes:
- `"mode": "inbox"` (default & recommended): videos arrive in your TikTok inbox and photo carousels arrive via `MEDIA_UPLOAD` as **drafts in the TikTok app** so you can review and add trending audio on your phone.
- `"mode": "direct"`: posts directly. Until TikTok **audits** your app, direct posts are forced to **private (SELF_ONLY)**.
- State tracking: video pushes write `tiktok.json` and photo carousel pushes write `tiktok_photos.json` next to `script.json` so nothing is sent twice (never pass `--force` unless you intentionally want to resend).

### 0.4 Check everything offline (no credits)
```bash
cd ~/electrician_shorts
FAKE=1 ./run_all.sh 2026-12-02 --no-trends       # must produce output/2026-12-02/bit_banou.mp4
rm -rf output/2026-12-02 videos/2026-12-02/bit_banou/bit_banou.mp4
python3 shorts.py voicetest <VOICE_ID>           # listen to voice_tests/*.mp3
```

---

## 1. One end-to-end iteration (manual)

```bash
cd ~/electrician_shorts
set -a; . ~/.config/electrician_shorts/secrets.env; set +a
DATE=$(date +%F)
```

**1.1 Update**
```bash
git pull --rebase
```

**1.2 Trends** (TikTok + YouTube → `trends/$DATE.json`)
```bash
python3 shorts.py trends
```
Look at the printed top hashtags, hook patterns and topic suggestions (`already_done` ones are in TOPICS.md).

**1.3 Previous topics** (never repeat)
```bash
cat TOPICS.md
```

**1.4 Write the scripts** for the topics you picked (5 is the target). One folder per video:
```bash
mkdir -p videos/$DATE/<slug>
cp videos/2026-12-02/bit_banou/script.json videos/$DATE/<slug>/script.json
# edit: name, topic, caption, scenes (voice / title / anim). Rules: AGENTS.md
```
(Or let the agent write them: section 2.)

**1.5 Hook (mandatory `pattern_interrupt` scroll-stopper at the start)**
```bash
python3 shorts.py hooks videos/$DATE/<slug>/script.json             # shows ranked options (#1 = pattern_interrupt)
python3 shorts.py hooks videos/$DATE/<slug>/script.json --pick      # applies pattern_interrupt as scene 0 (or --pick N)
```
Vary hook openers across same-day videos (never repeat `"وقّف!"` on every video).

**1.6 Permanent Tunisian Derja check & layout preview before spending credits**
```bash
python3 shorts.py check videos/$DATE/<slug>/script.json --fix --strict --report   # writes derja_report.md
python3 shorts.py preview videos/$DATE/<slug>/script.json
xdg-open videos/$DATE/<slug>/preview.png                            # Mac: open
```
Step 1 (`tools/derja_check.py` + `tools/derja_lexicon.json`) flags MSA/Fusha, non-Tunisian dialectisms, `STEG` instead of `الستاغ`, digits in `voice`, hook length limits, and repeated same-day hook openers (the pipeline refuses to voice on lint errors unless `--skip-derja` is passed). Step 2: read every line in natural Tunisian Derja — keep French technical terms in Arabic letters in `voice` (`ديجونكتور، ديفرنسيال، بريز، طابلو، كليماتيزور، السخّان، الفريجيدار، الليد، الغين، البانوات، الفاز، النوتر، الأرض، الستاغ`), no full Tashkeel clutter, and always `الستاغ` (never `STEG`/`ستيغ`; `"STEG"` in Latin only inside `anim`).
Nothing in `preview.png` may touch the red (title) or yellow (caption) bands, except the hook text, which goes there on purpose.

**1.7 Build all of today's videos — OR 4-photo swipeable carousels (`frames` mode)**
```bash
# Video mode (default; ElevenLabs voice via tts.order → mp4 + covers in output/$DATE/)
./run_all.sh $DATE
ls output/$DATE/

# Frames / 4-photo carousel mode (zero TTS credits; 1080x1920 JPEGs in output/$DATE/<stem>_frames/)
./run_all.sh $DATE --frames
# Single script as a 4-photo carousel (Slide 1 = scroll-stopping hook cover, Slides 2–4 = swipe-left story):
python3 shorts.py frames videos/$DATE/<slug>/script.json --style swiss-poster --slides 4
python3 shorts.py make videos/$DATE/<slug>/script.json --format frames --tiktok
```
Watch the videos or inspect `frames_preview.png` on your phone. To redo one scene only (e.g. scene 0 hook without touching scenes 1..5 or outro): `python3 shorts.py voice videos/$DATE/<slug>/script.json --scenes 0 && python3 shorts.py plan ... && python3 shorts.py build ...`. To redo a full video: fix its script, delete its `<name>.mp4`, rerun `./run_all.sh $DATE` (unchanged real WAVs are reused automatically).

**1.8 Send to TikTok in draft mode** (all of today's, or one — video or photo carousel)
```bash
for s in videos/$DATE/*/script.json; do python3 shorts.py tiktok "$s"; done
# test payload without uploading: python3 shorts.py tiktok videos/$DATE/<slug>/script.json --dry-run
# photo carousel draft (requires tiktok.photo_base_url on a TikTok-verified domain):
python3 shorts.py tiktok videos/$DATE/<slug>/script.json --media photos --mode inbox
# direct + public (audited app only): python3 shorts.py tiktok <script> --mode direct --privacy PUBLIC_TO_EVERYONE
```
Steps 1.7 and 1.8 in one go: `./run_all.sh $DATE --tiktok` (or `./run_all.sh $DATE --frames --tiktok`), or set `"tiktok": {"auto_push": true}` in `config.json` (pass `--no-tiktok` to skip auto-push for a single run).
`tiktok.json` (video) and `tiktok_photos.json` (photos) next to each script prevent sending the same item twice (`--force` to resend).

**1.9 Record and push**
```bash
for d in videos/$DATE/*/; do echo "$DATE | ${d%/} | $(python3 -c "import json,sys;print(json.load(open(sys.argv[1])).get('topic',''))" $d/script.json)"; done >> TOPICS.md
git add videos/$DATE TOPICS.md IDEAS.md
git commit -m "Daily videos $DATE"
git push
```

---

## 2. Scheduled automation (Jetski / Antigravity)

> [!IMPORTANT]
> Run the automation on a machine with normal internet (your laptop or a personal server): it needs GitHub,
> ElevenLabs and TikTok. The Google cloudtop can't reach them.

### 2.1 Daily prompt (self-contained)
```
Daily run of my repo electrician_shorts at ~/electrician_shorts. Do everything without asking me.
Secrets are already in ~/.config/electrician_shorts/secrets.env: never open, print or copy that file.
1. cd ~/electrician_shorts && git pull --rebase. Read AGENTS.md fully and follow it.
2. DATE=$(date +%F). Run `python3 shorts.py trends` and read trends/$DATE.json.
3. Read TOPICS.md and IDEAS.md. Pick 5 NEW topics (never in TOPICS.md), favouring trend topic_suggestions
   and IDEAS.md; only safe, legal advice.
4. For each: write videos/$DATE/<slug>/script.json per AGENTS.md (authentic Tunisian Derja, French tech terms in
   Arabic letters in voice, no full Tashkeel clutter, always الستاغ never STEG/ستيغ in Arabic text, French Latin
   labels in anim JSON), apply `python3 shorts.py hooks <script> --pick` (pattern_interrupt, varied openers across
   same-day videos), run the 2-step Derja gate (`python3 shorts.py check <script> --fix --strict --report` + native
   Tunisian review), then `python3 shorts.py preview <script>` and LOOK at preview.png; fix any overlap or empty
   scene and preview again.
5. Run `./run_all.sh $DATE --tiktok` (ElevenLabs-only voice via config tts.order + build + covers + TikTok inbox
   drafts; Derja gate blocks voice on lint errors). If something fails, read the error, fix the script, rerun the
   same command (finished videos and unchanged real WAVs are skipped).
6. Append the 5 topics to TOPICS.md, remove them from IDEAS.md, then
   git add videos/$DATE TOPICS.md IDEAS.md && git commit -m "Daily videos $DATE" && git push.
7. Write output/$DATE/SUMMARY.md: topics, mp4 + cover files, durations, TikTok status per video,
   TikTok/Facebook captions + hashtags, and anything I must double-check (facts, pronunciation).
Never use --force, never commit config.json or secrets, never print a key.
If ElevenLabs or TikTok fails (credits, auth), still commit the scripts, put the error in SUMMARY.md, and stop.
```

### 2.2 Jetski scheduled automation (sidecar)
On the machine that will run it, create `~/.gemini/config/sidecars/electrician-shorts-daily/sidecar.json`
(set your timezone and hour), then enable **Electrician Shorts Daily** in Jetski's Automations dashboard:
```json
{
  "builtin": "schedule",
  "args": [
    "CRON_TZ=Africa/Tunis 0 7 * * *",
    "agentapi",
    "new-conversation",
    "--",
    "<paste the prompt from 2.1 here, on one line>"
  ],
  "restart_policy": "always",
  "display_name": "Electrician Shorts Daily",
  "description": "Every day at 07:00: pull repo, trends, 5 new videos with hooks, ElevenLabs voice, TikTok drafts, push.",
  "agent_permissions": {
    "workspace_uris": ["file:///home/<you>/electrician_shorts"],
    "access_grants": [
      "command(git pull)", "command(git add)", "command(git commit)", "command(git push)",
      "command(python3 shorts.py)", "command(./run_all.sh)"
    ]
  }
}
```
Run the prompt once by hand in a normal conversation first. That shows which permissions it really needs, so
the scheduled run doesn't get stuck on a prompt.

### 2.3 Without an agent (plain cron, rebuilds existing scripts only)
```bash
crontab -e
0 7 * * * cd ~/electrician_shorts && git pull --rebase && ./run_all.sh --tiktok >> output/cron.log 2>&1
```

---

## 3. Useful one-liners
```bash
python3 shorts.py check videos/<...>/script.json --fix --strict --report  # Derja lint + auto-fix + derja_report.md
python3 shorts.py frames videos/<...>/script.json [--style <slug>] --slides 4  # 4-photo swipeable JPEG carousel (0 TTS credits)
python3 shorts.py make videos/<...>/script.json --format frames [--tiktok]     # Derja check → 4-photo carousel → optional TikTok draft
python3 shorts.py tiktok videos/<...>/script.json [--media photos] --dry-run   # preview TikTok draft API payload safely
python3 shorts.py voice videos/<...>/script.json --scenes 0               # re-voice scene 0 ONLY (keeps scenes 1..5 & outro)
python3 shorts.py make videos/<...>/script.json [--style <slug>]          # one video (check → animate → voice → build → cover → optional draft push)
python3 shorts.py cover videos/<...>/script.json [--style <slug>]         # just the covers
python3 shorts.py voicetest ID1 ID2 --models eleven_multilingual_v2 eleven_v3
FAKE=1 ./run_all.sh $DATE                                                 # offline dry run, no credits
./run_all.sh $DATE --frames [--tiktok]                                    # build all of today's scripts as 4-photo carousels
./run_all.sh $DATE --force                                                # rebuild today (regenerates voices: costs credits)
```

---

## 4. New flow: inspired by videos you give (classic flow above still works)

Extra tools (on your laptop): `pip install -U yt-dlp faster-whisper` (or `pip install openai-whisper`).
Whisper is optional: without it, the platform's subtitles are used, or no transcript.

**4.1 Analyze the reference videos** (args, a txt list, or both; local files work too)
```bash
cat > videos.txt <<'EOT'
https://www.tiktok.com/@someone/video/123
https://www.youtube.com/shorts/abc
# comments are ignored
EOT
./inspire_flow.sh --list videos.txt                 # or: ./inspire_flow.sh URL1 URL2
cat inspire/$(date +%F)/brief.md                    # hook styles, shot length, pace, silence, target length
```
It downloads (yt-dlp), transcribes (Whisper), measures with ffmpeg (cuts, silences, frozen frames), and writes
`brief.md` plus a `contact.png` per video. It's for ideas only: never reuse their footage, voice or sentences.

**4.2 Write your ORIGINAL script** from the brief: `videos/$(date +%F)/<slug>/script.json`
(template: `videos/2026-12-02/bit_banou/script.json`, rules: AGENTS.md). Or ask the agent: "write an original
script from inspire/<date>/brief.md".

**4.3 Build + cut dead air + save as skill**
```bash
./inspire_flow.sh --script videos/$(date +%F)/<slug>/script.json        # add --fake for a free dry run
```
It adds a hook if the script has none, builds (voice + animations + captions + cover), cuts silences longer than
0.45 s with ffmpeg (the hook's first 3 s are protected; an untrimmed copy is kept), exports `timeline.json`, copies the
result to `output/<date>/`, then **asks whether to save the flow as a skill** (`.claude/skills/inspired-shorts/SKILL.md`).

**Single commands**
```bash
python3 shorts.py inspire URL1 URL2 --list videos.txt     # analysis only
python3 shorts.py trim videos/<...>/script.json --dry-run # show what would be cut
python3 shorts.py trim any_video.mp4 --mode both          # cut only where silent AND frozen
python3 shorts.py timeline videos/<...>/script.json       # timeline.json for Remotion / HyperFrames
python3 tools/skillify.py                                 # save the skill without running the flow
```
**Remotion / HyperFrames:** `timeline.json` has every scene's start/end, voice wav, word timings, title, hook text and
anim spec. Give it to your Remotion or HyperFrames skill to render another look, then run `shorts.py trim` on that render.

**4.4 As an automation (Antigravity / Jetski):** add URLs to `inspire_queue.txt`, `git push`, then run the
"Inspired shorts" prompt from PROMPTS.md section 3 (paste it into a scheduled task the same way as the daily one,
for example weekly). It commits the scripts, briefs, queue and skill back to git.

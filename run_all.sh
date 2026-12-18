#!/usr/bin/env bash
# Build every video (or swipeable 4-photo carousel) that isn't built yet,
# copy results to output/<date>/, and optionally push to TikTok in draft mode.
#
#   ./run_all.sh                     # all videos under videos/
#   ./run_all.sh 2026-12-02          # only videos/2026-12-02/*
#   ./run_all.sh DATE --frames       # render 4-photo swipeable carousels (zero TTS credits)
#   ./run_all.sh DATE --format frames --slides 4 --include-outro
#   ./run_all.sh --force             # rebuild everything (regenerates voices: costs credits)
#   FAKE=1 ./run_all.sh DATE         # offline test with a placeholder voice (no credits)
#   ./run_all.sh --no-trends         # skip the daily trends refresh (also skipped when FAKE=1)
#   ./run_all.sh DATE --tiktok       # push each built video/carousel to TikTok draft mode
#   ./run_all.sh DATE --no-tiktok    # disable TikTok push even if config.json tiktok.auto_push=true
#
# Once per day it first refreshes trends/<today>.json (python3 shorts.py trends). Offline or
# failing sources only print a warning; the build goes on (and the next run tries again). Videos with a hook scene also get
# <name>_cover.png and <name>_cover_square.png in output/<date>/.
#
# Needs: python3, ffmpeg, pycairo (pip install pycairo), config.json with voice_id,
# and ELEVENLABS_API_KEY in the environment (or in config.json) for video mode.
set -euo pipefail
cd "$(dirname "$0")"

# Secrets live OUTSIDE the repo, so neither git nor the agent's edits can leak them.
# File format (one per line):  ELEVENLABS_API_KEY=sk_...
SECRETS_FILE="${SHORTS_SECRETS:-$HOME/.config/electrician_shorts/secrets.env}"
if [ -f "$SECRETS_FILE" ]; then
  set -a; . "$SECRETS_FILE"; set +a
fi

DATE_FILTER=""
FORCE=""
SKIP_DERJA=""
FORMAT="${OUTPUT_FORMAT:-$(python3 -c "import json;print(json.load(open('config.json')).get('output_format','video'))" 2>/dev/null || echo video)}"
SLIDES_FLAG=""
INCLUDE_OUTRO=""
TIKTOK_FLAG=""
TRENDS="${TRENDS:-1}"
while [ $# -gt 0 ]; do
  case "$1" in
    --force) FORCE="--force"; shift ;;
    --skip-derja) SKIP_DERJA="--skip-derja"; shift ;;
    --no-trends) TRENDS=0; shift ;;
    --frames) FORMAT="frames"; shift ;;
    --format) FORMAT="$2"; shift 2 ;;
    --slides) SLIDES_FLAG="--slides $2"; shift 2 ;;
    --include-outro) INCLUDE_OUTRO="--include-outro"; shift ;;
    --tiktok) TIKTOK_FLAG="--tiktok"; shift ;;
    --no-tiktok) TIKTOK_FLAG="--no-tiktok"; shift ;;
    *) DATE_FILTER="$1"; shift ;;
  esac
done

PROVIDER="${TTS_PROVIDER:-$(python3 -c "import json;c=json.load(open('config.json'));o=(c.get('tts') or {}).get('order');print(o[0] if isinstance(o,list) and o else c.get('voice',{}).get('provider','elevenlabs'))" 2>/dev/null || echo elevenlabs)}"
CFG_KEY="$(python3 -c "import json;print(json.load(open('config.json')).get('elevenlabs_api_key',''))" 2>/dev/null || true)"
if [ "$FORMAT" = "video" ] && [ "$PROVIDER" = "elevenlabs" ] && [ -z "${ELEVENLABS_API_KEY:-}" ] && [ -z "$CFG_KEY" ] && [ -z "${FAKE:-}" ]; then
  echo "ELEVENLABS_API_KEY not set. Put it in $SECRETS_FILE, in config.json, or export it." >&2
  exit 1
fi

TODAY="$(date +%F)"
OUT="output/${DATE_FILTER:-$TODAY}"
mkdir -p "$OUT"

# Daily trends refresh (optional; never blocks the build). Retried on the next run if today's
# file is missing or every source failed in it.
trends_ok() {
  python3 -c "import json,sys;sys.exit(0 if json.load(open(sys.argv[1])).get('sources_ok') else 1)" \
    "trends/$TODAY.json" 2>/dev/null
}
if [ "$TRENDS" = "1" ] && [ -z "${FAKE:-}" ] && [ -f tools/trends.py ] && ! trends_ok; then
  echo "Refreshing trends -> trends/$TODAY.json (skip with --no-trends)"
  python3 shorts.py trends --timeout 300 || echo "  ! trends skipped (offline or source error); continuing"
fi

if [ -n "$DATE_FILTER" ]; then
  mapfile -t SCRIPTS < <(ls videos/"$DATE_FILTER"/*/script.json 2>/dev/null || true)
else
  mapfile -t SCRIPTS < <(ls videos/*/script.json videos/*/*/script.json 2>/dev/null || true)
fi

TODO=()
for s in "${SCRIPTS[@]}"; do
  d="$(dirname "$s")"
  name="$(python3 -c "import json,sys;print(json.load(open(sys.argv[1]))['name'])" "$s")"
  if [ "$FORMAT" = "frames" ]; then
    if [ -n "$FORCE" ] || [ ! -f "$d/frames/slide_01.jpg" ]; then
      TODO+=("$s")
    else
      mkdir -p "$OUT/${name}_frames"
      cp -n "$d"/frames/slide_*.jpg "$OUT/${name}_frames/" 2>/dev/null || true
      [ -f "$d/frames/frames_preview.png" ] && cp -n "$d/frames/frames_preview.png" "$OUT/${name}_frames/" 2>/dev/null || true
    fi
  else
    if [ -n "$FORCE" ] || [ ! -f "$d/$name.mp4" ]; then
      TODO+=("$s")
    else
      cp -n "$d/$name.mp4" "$OUT/" 2>/dev/null || true
      [ -f "$d/cover.png" ] && cp -n "$d/cover.png" "$OUT/${name}_cover.png" 2>/dev/null || true
      [ -f "$d/cover_square.png" ] && cp -n "$d/cover_square.png" "$OUT/${name}_cover_square.png" 2>/dev/null || true
    fi
  fi
done

if [ ${#TODO[@]} -eq 0 ]; then
  echo "Nothing to build. Outputs are in $OUT/"
  exit 0
fi

echo "Building ${#TODO[@]} item(s) [format=$FORMAT] -> $OUT/"
python3 shorts.py batch "${TODO[@]}" --format "$FORMAT" --out "$OUT" $SLIDES_FLAG $INCLUDE_OUTRO $FORCE $SKIP_DERJA $TIKTOK_FLAG ${FAKE:+--fake} || echo "!! some items failed (see above)"
echo
echo "Done. Outputs: $OUT/"
ls -1 "$OUT"

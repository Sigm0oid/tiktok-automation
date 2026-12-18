#!/usr/bin/env bash
# Inspired-shorts flow: reference videos -> brief -> (your original script) -> build -> cut dead air
# -> optional TikTok draft push -> ask to save the flow as a skill. The classic daily flow (run_all.sh) is untouched.
#
#   ./inspire_flow.sh URL1 URL2 ...                       # analyze only, then write your script
#   ./inspire_flow.sh --list videos.txt                   # same, URLs from a file (one per line)
#   ./inspire_flow.sh --list videos.txt --script videos/2026-12-11/my_slug/script.json
#                                                         # analyze + build + trim that script
# Options: --fake (placeholder voice, no credits)  --save-skill yes|no (skip the question)
#          --format video|frames  --frames  --slides N  --include-outro
#          --tiktok (push to TikTok draft)  --no-tiktok (skip TikTok auto_push)
#          --style <slug> (e.g. 3b1b, swiss-poster, blueprint-schematic, marker-whiteboard, ...)
#          --tts google|elevenlabs  --skip-derja  --whisper-model small|medium|large-v3
set -euo pipefail
cd "$(dirname "$0")"

SECRETS_FILE="${SHORTS_SECRETS:-$HOME/.config/electrician_shorts/secrets.env}"
[ -f "$SECRETS_FILE" ] && { set -a; . "$SECRETS_FILE"; set +a; }

URLS=(); LIST=""; SCRIPT=""; FAKE_FLAG=""; TTS_FLAG=""; STYLE_FLAG=""; STYLE_ARG=""; SKIP_DERJA=""; SAVE=""; WMODEL="small"
FORMAT="${OUTPUT_FORMAT:-$(python3 -c "import json;print(json.load(open('config.json')).get('output_format','video'))" 2>/dev/null || echo video)}"
SLIDES_FLAG=""; INCLUDE_OUTRO=""; TIKTOK_MODE_FLAG=""
while [ $# -gt 0 ]; do
  case "$1" in
    --list) LIST="$2"; shift 2 ;;
    --script) SCRIPT="$2"; shift 2 ;;
    --fake) FAKE_FLAG="--fake"; shift ;;
    --tts) TTS_FLAG="--tts $2"; shift 2 ;;
    --style) STYLE_ARG="$2"; STYLE_FLAG="--style $2"; shift 2 ;;
    --format) FORMAT="$2"; shift 2 ;;
    --frames) FORMAT="frames"; shift ;;
    --slides) SLIDES_FLAG="--slides $2"; shift 2 ;;
    --include-outro) INCLUDE_OUTRO="--include-outro"; shift ;;
    --tiktok) TIKTOK_MODE_FLAG="on"; shift ;;
    --no-tiktok) TIKTOK_MODE_FLAG="off"; shift ;;
    --skip-derja) SKIP_DERJA="--skip-derja"; shift ;;
    --save-skill) SAVE="$2"; shift 2 ;;
    --whisper-model) WMODEL="$2"; shift 2 ;;
    *) URLS+=("$1"); shift ;;
  esac
done
DATE="$(date +%F)"
OUTDIR="inspire/$DATE"

echo "== 1/4 Analyze reference videos -> $OUTDIR/brief.md"
if [ ${#URLS[@]} -gt 0 ] || [ -n "$LIST" ]; then
  python3 shorts.py inspire "${URLS[@]}" ${LIST:+--list "$LIST"} --out "$OUTDIR" --whisper-model "$WMODEL"
  echo; sed -n '1,25p' "$OUTDIR/brief.md"
else
  echo "(no videos given, skipping analysis)"
fi

if [ -z "$SCRIPT" ]; then
  echo
  echo "== Next: write an ORIGINAL script inspired by $OUTDIR/brief.md (rules: AGENTS.md), e.g."
  echo "   videos/$DATE/<slug>/script.json   (template: videos/2026-12-02/bit_banou/script.json)"
  echo "   then run:  ./inspire_flow.sh --script videos/$DATE/<slug>/script.json"
  exit 0
fi

echo "== 2/4 Hook + Derja check + build [format=$FORMAT]: $SCRIPT"
if ! python3 -c "import json,sys;sys.exit(0 if any(s.get('hook') for s in json.load(open(sys.argv[1]))['scenes']) else 1)" "$SCRIPT"; then
  python3 shorts.py hooks "$SCRIPT" --pick
fi
if [ -z "$SKIP_DERJA" ]; then
  python3 shorts.py check "$SCRIPT" --report
fi

AUTO_PUSH="$(python3 -c "import json;print('1' if (json.load(open('config.json')).get('tiktok') or {}).get('auto_push') else '0')" 2>/dev/null || echo 0)"
DO_TIKTOK="0"
if [ -z "$FAKE_FLAG" ]; then
  if [ "$TIKTOK_MODE_FLAG" = "on" ]; then DO_TIKTOK="1"
  elif [ "$TIKTOK_MODE_FLAG" = "off" ]; then DO_TIKTOK="0"
  elif [ "$AUTO_PUSH" = "1" ]; then DO_TIKTOK="1"
  fi
fi

mkdir -p "output/$DATE"
if [ "$FORMAT" = "frames" ]; then
  TT_ARG="--no-tiktok"
  [ "$DO_TIKTOK" = "1" ] && TT_ARG="--tiktok"
  python3 shorts.py make "$SCRIPT" --format frames --out "output/$DATE" $SLIDES_FLAG $INCLUDE_OUTRO $STYLE_FLAG $SKIP_DERJA $TT_ARG
  echo "== 3/4 Dead-air trim skipped (frames carousel mode)"
else
  # Suppress TikTok push inside make so we push the dead-air trimmed final MP4 in step 3.
  python3 shorts.py make "$SCRIPT" --format video --no-tiktok $FAKE_FLAG $TTS_FLAG $STYLE_FLAG $SKIP_DERJA

  echo "== 3/4 Cut dead air (ffmpeg)"
  STEM="$(python3 -c "import json,sys,pathlib; sys.path.insert(0,'tools'); import anim_styles as S; d=json.load(open(sys.argv[1])); cfg=json.load(open('config.json')) if pathlib.Path('config.json').exists() else {}; st=S.resolve_style(sys.argv[2] or d.get('style') or cfg.get('style') or '3b1b'); n=d['name']; print(n if st=='3b1b' else f'{n}_{st}')" "$SCRIPT" "$STYLE_ARG")"
  VDIR="$(dirname "$SCRIPT")"
  cp -f "$VDIR/$STEM.mp4" "$VDIR/${STEM}_untrimmed.mp4"
  python3 shorts.py trim "$SCRIPT" $STYLE_FLAG --replace
  python3 shorts.py timeline "$SCRIPT" $STYLE_FLAG || true
  cp -f "$VDIR/$STEM.mp4" "output/$DATE/"
  if [ -f "$VDIR/${STEM}_cover.png" ]; then
    cp -f "$VDIR/${STEM}_cover.png" "$VDIR/${STEM}_cover_square.png" "output/$DATE/" 2>/dev/null || true
  else
    cp -f "$VDIR"/cover*.png "output/$DATE/" 2>/dev/null || true
  fi
  echo "Video: output/$DATE/$STEM.mp4  (untrimmed copy: $VDIR/${STEM}_untrimmed.mp4)"
  if [ "$DO_TIKTOK" = "1" ]; then
    python3 shorts.py tiktok "$SCRIPT" --media video $STYLE_FLAG
  fi
fi

echo "== 4/4 Save this flow as a skill?"
if [ -z "$SAVE" ]; then
  if [ -t 0 ]; then
    read -r -p "Store this workflow as a new skill (.claude/skills/inspired-shorts)? [y/N] " SAVE
  else
    SAVE="no"; echo "(non-interactive: not saving; pass --save-skill yes to save)"
  fi
fi
case "$SAVE" in
  y|Y|yes|YES) python3 tools/skillify.py ;;
  *) echo "Not saved. Later: python3 tools/skillify.py" ;;
esac

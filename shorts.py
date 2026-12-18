#!/usr/bin/env python3
"""Electrician shorts pipeline: script -> voice over -> clips -> edit -> Facebook Reel.

Only needs Python 3.9+ (stdlib), ffmpeg/ffprobe, and yt-dlp (for `fetch`).

Steps (each one is a subcommand, `make` runs animate+voice+plan+build+cover):
  animate Renders the JSON "anim" scenes (tools/anim_dsl.py).
  voice   ElevenLabs TTS per scene, trims silences, saves word timings.
  plan    Matches each scene to a clip in library/, lists what's missing.
  fetch   Downloads candidate clips for missing scenes with yt-dlp (reference/b-roll).
  build   ffmpeg edit: 9:16 crop, cut to voice length, captions, hook text + sfx, music, loudnorm.
  cover   cover.png (1080x1920) + cover_square.png (1080x1080) from the hook scene.
  upload  Publishes the mp4 as a Facebook Page Reel (draft by default).

Ideas and hooks:
  trends  What's trending in electrical shorts (tools/trends.py) -> trends/<date>.json.
  hooks   Proposes attention hooks for a script (tools/hooks.py); --pick N adds one as scene 0.

Usage:
  python3 shorts.py trends
  python3 shorts.py hooks  videos/DATE/slug/script.json --pick 1
  python3 shorts.py make   videos/DATE/slug/script.json
  python3 shorts.py upload videos/breaker/script.json --publish
"""

import argparse
import base64
import datetime
import hashlib
import inspect
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
W, H, FPS = 1080, 1920, 30
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
LANGUAGES = ("derja", "msa")
HOOK_DEFAULT_DURATION = 2.0
HOOK_TEXT_Y = 1475  # center of the hook text: the caption band, below the drawings (y 380..1280)
SFX_VOLUME = 0.22   # fallback linear volume if relative dB balancing isn't used
SFX_TARGET_DB = -14.5  # target SFX peak relative to speaking voice peak (-12 dB to -18 dB)
SFX_PRE_ROLL = {"cinematic_hit": 0.18, "scratch": 0.12, "glitch": 0.10}  # brief lead before the voice starts


# ---------------------------------------------------------------- helpers

def _parse_bool_env(val):
  s = str(val or "").strip().lower()
  if s in ("1", "true", "yes", "on"):
    return True
  if s in ("0", "false", "no", "off"):
    return False
  return None


def _default_frames_cfg():
  return {
      "count": 4,
      "include_outro": False,
      "quality": 92,
      "swipe_cta": "اسحب لليمين",
      "default_style": "bold-meme",
      "preferred_styles": ["bold-meme", "chalk-cafe", "soft-pastel-card", "photo-overlay"],
  }


def _default_tiktok_cfg():
  return {
      "auto_push": False,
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
      "auto_add_music": True,
  }


def load_config(required=True):
  cfg_path = ROOT / "config.json"
  if not cfg_path.exists():
    if not required:
      return {"language": "derja", "output_format": "video", "frames": _default_frames_cfg(),
              "captions": {}, "tiktok": _default_tiktok_cfg()}
    sys.exit("config.json missing. Copy config.example.json to config.json and fill it in.")
  cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
  # Env vars win over the file, so secrets don't have to live on disk.
  cfg["elevenlabs_api_key"] = os.environ.get("ELEVENLABS_API_KEY", cfg.get("elevenlabs_api_key", ""))
  cfg["fb_page_token"] = os.environ.get("FB_PAGE_TOKEN", cfg.get("fb_page_token", ""))
  cfg["fb_page_id"] = os.environ.get("FB_PAGE_ID", cfg.get("fb_page_id", ""))
  cfg["output_format"] = (os.environ.get("OUTPUT_FORMAT") or cfg.get("output_format") or "video").strip().lower()
  cfg["frames"] = {**_default_frames_cfg(), **(cfg.get("frames") or {})}
  tk = {**_default_tiktok_cfg(), **(cfg.get("tiktok") or {})}
  for key, env in (("client_key", "TIKTOK_CLIENT_KEY"), ("client_secret", "TIKTOK_CLIENT_SECRET"),
                   ("refresh_token", "TIKTOK_REFRESH_TOKEN"), ("access_token", "TIKTOK_ACCESS_TOKEN"),
                   ("redirect_uri", "TIKTOK_REDIRECT_URI"), ("mode", "TIKTOK_MODE"),
                   ("media_type", "TIKTOK_MEDIA_TYPE"), ("privacy", "TIKTOK_PRIVACY"),
                   ("photo_base_url", "TIKTOK_PHOTO_BASE_URL"),
                   ("photo_upload_cmd", "TIKTOK_PHOTO_UPLOAD_CMD")):
    if os.environ.get(env):
      tk[key] = os.environ[env]
  for key, env in (("auto_push", "TIKTOK_AUTO_PUSH"), ("auto_add_music", "TIKTOK_AUTO_ADD_MUSIC")):
    if env in os.environ and os.environ.get(env) != "":
      b = _parse_bool_env(os.environ.get(env))
      if b is not None:
        tk[key] = b
  if os.environ.get("TIKTOK_PHOTO_COVER_INDEX"):
    try:
      tk["photo_cover_index"] = int(os.environ["TIKTOK_PHOTO_COVER_INDEX"])
    except ValueError:
      sys.exit(f"Invalid TIKTOK_PHOTO_COVER_INDEX: {os.environ['TIKTOK_PHOTO_COVER_INDEX']!r}")
  if os.environ.get("TIKTOK_SCOPES"):
    tk["scopes"] = [s.strip() for s in os.environ["TIKTOK_SCOPES"].split(",") if s.strip()]
  elif isinstance(tk.get("scopes"), str):
    tk["scopes"] = [s.strip() for s in tk["scopes"].split(",") if s.strip()]
  cfg["tiktok"] = tk
  vc = dict(cfg.get("voice", {}))
  if os.environ.get("TTS_PROVIDER"):
    vc["provider"] = os.environ["TTS_PROVIDER"]
  cfg["voice"] = vc
  gt = dict(cfg.get("google_tts", {}))
  gt["api_key"] = (os.environ.get("GOOGLE_TTS_API_KEY") or os.environ.get("GOOGLE_API_KEY")
                   or os.environ.get("GEMINI_API_KEY") or gt.get("api_key", ""))
  gt["gemini_api_key"] = (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
                          or os.environ.get("GOOGLE_TTS_API_KEY") or gt.get("api_key", ""))
  gt["project_id"] = (os.environ.get("GOOGLE_TTS_PROJECT") or os.environ.get("GOOGLE_CLOUD_PROJECT")
                      or gt.get("project_id", ""))
  if os.environ.get("GOOGLE_TTS_ENDPOINT"):
    gt["endpoint"] = os.environ["GOOGLE_TTS_ENDPOINT"]
  if os.environ.get("GOOGLE_TTS_MODEL"):
    gt["model_name"] = gt["gemini_model"] = os.environ["GOOGLE_TTS_MODEL"]
  cfg["google_tts"] = gt
  return cfg


def config_language(cfg):
  """"derja" (Tunisian) or "msa" (Modern Standard Arabic): which text hooks use."""
  lang = str(cfg.get("language", "derja")).strip().lower()
  if lang not in LANGUAGES:
    sys.exit(f'config.json "language" must be one of {", ".join(LANGUAGES)} (got "{lang}").')
  return lang


def load_script(path):
  path = Path(path).resolve()
  data = json.loads(path.read_text(encoding="utf-8"))
  workdir = path.parent / "work"
  workdir.mkdir(exist_ok=True)
  return path, data, workdir


def run(cmd):
  print("  $", " ".join(str(c) for c in cmd)[:300])
  subprocess.run([str(c) for c in cmd], check=True)


def duration(path):
  out = subprocess.run(
      ["ffprobe", "-v", "error", "-show_entries", "format=duration",
       "-of", "default=nw=1:nk=1", str(path)],
      check=True, capture_output=True, text=True).stdout.strip()
  try:
    return float(out)
  except ValueError:
    return 0.0


def safe_filter(src, dst, fn):
  """Runs an audio cleanup step; if it eats the whole file, keeps the input."""
  fn()
  if duration(dst) < 0.3:
    print("  ! cleanup removed everything (voice too quiet?), keeping the original")
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-ar", "44100", "-ac", "1", dst])


def http(method, url, headers=None, body=None, timeout=300):
  req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
  try:
    with urllib.request.urlopen(req, timeout=timeout) as r:
      return r.read()
  except urllib.error.HTTPError as e:
    sys.exit(f"HTTP {e.code} from {url.split('?')[0]}: {e.read().decode(errors='replace')[:800]}")


# ---------------------------------------------------------------- 1. voice

def tts_elevenlabs(cfg, text, out_mp3):
  """Returns word timings [(word, start, end)] relative to the clip."""
  vc = cfg["voice"]
  url = (f"https://api.elevenlabs.io/v1/text-to-speech/{vc['voice_id']}/with-timestamps"
         f"?output_format=mp3_44100_128")
  payload = {
      "text": text,
      "model_id": vc.get("model_id", "eleven_multilingual_v2"),
      "voice_settings": {
          "stability": vc.get("stability", 0.5),
          "similarity_boost": vc.get("similarity_boost", 0.8),
          "style": vc.get("style", 0.2),
          "speed": vc.get("speed", 1.05),
          "use_speaker_boost": True,
      },
  }
  if vc.get("language_code"):
    payload["language_code"] = vc["language_code"]
  body = json.dumps(payload).encode()
  raw = http("POST", url, {"xi-api-key": cfg["elevenlabs_api_key"],
                           "Content-Type": "application/json"}, body)
  resp = json.loads(raw)
  Path(out_mp3).write_bytes(base64.b64decode(resp["audio_base64"]))
  al = resp.get("alignment") or {}
  return chars_to_words(al.get("characters", []),
                        al.get("character_start_times_seconds", []),
                        al.get("character_end_times_seconds", []))


def _gcloud_access_token():
  """Return a gcloud OAuth access token if gcloud ADC/user auth is configured, else None."""
  if not shutil.which("gcloud"):
    return None
  for cmd in (["gcloud", "auth", "application-default", "print-access-token"],
              ["gcloud", "auth", "print-access-token"]):
    r = subprocess.run(cmd, capture_output=True, text=True)
    tok = (r.stdout or "").strip()
    if r.returncode == 0 and tok and " " not in tok:
      return tok
  return None


def _looks_like_google_api_key(val):
  """Google API keys (AIza... or AQ....); gen-lang-client-* is a GCP project ID, not a key."""
  v = str(val or "").strip()
  return bool(v) and not v.startswith("gen-lang-client-")


def _is_auth_capable_api_key(val):
  """AQ.-prefixed Google API keys work on generativelanguage.googleapis.com, not texttospeech.googleapis.com."""
  return str(val or "").strip().startswith("AQ.")


def _google_tts_endpoint(gt):
  ep = str(gt.get("endpoint", "auto")).strip().lower()
  if ep in ("cloud", "gemini"):
    return ep
  # auto: AQ.* keys only authenticate against Gemini API (Cloud TTS rejects them with HTTP 401).
  env_cloud_key = os.environ.get("GOOGLE_TTS_API_KEY", "").strip()
  cfg_key = str(gt.get("api_key", "")).strip()
  gem_key = str(gt.get("gemini_api_key", "")).strip()
  if _is_auth_capable_api_key(env_cloud_key or cfg_key or gem_key):
    return "gemini"
  if (env_cloud_key and _looks_like_google_api_key(env_cloud_key)) or _gcloud_access_token():
    return "cloud"
  if _looks_like_google_api_key(gem_key):
    return "gemini"
  return "cloud"


class TTSQuotaError(RuntimeError):
  """Raised when a TTS provider hits daily quota or unrecoverable HTTP 429 rate limits."""


def _http_post_retry(url, headers, body, timeout=300, max_retries=4):
  """POST with automatic backoff on HTTP 429 rate limits and 500/503 transient errors."""
  safe_url = url.split("?")[0]
  for attempt in range(max_retries + 1):
    req = urllib.request.Request(url, data=body, method="POST", headers=headers or {})
    try:
      with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()
    except urllib.error.HTTPError as e:
      err_txt = e.read().decode(errors="replace")
      if e.code == 429:
        # Respect server retryDelay (e.g. Gemini free-tier 3 RPM); raise TTSQuotaError immediately on daily quota.
        if (("PerDay" in err_txt or "per day" in err_txt.lower() or re.search(r"retry in \d+h", err_txt, re.I))
            and "PerMinute" not in err_txt and "per minute" not in err_txt.lower()):
          raise TTSQuotaError(f"HTTP 429 (daily quota exhausted) from {safe_url}: {err_txt[:600]}")
        if attempt < max_retries:
          m = re.search(r'"retryDelay"\s*:\s*"(\d+(?:\.\d+)?)s"', err_txt)
          if not m:
            m = re.search(r"retry in (\d+(?:\.\d+)?)s", err_txt, re.I)
          wait_s = min(90.0, float(m.group(1)) + 1.5) if m else min(60.0, 22.0 * (attempt + 1))
          print(f"  ! Google TTS rate-limited (HTTP 429); sleeping {wait_s:.1f}s before retry {attempt + 1}/{max_retries}...")
          time.sleep(wait_s)
          continue
        raise TTSQuotaError(f"HTTP 429 (rate/quota limit after retries) from {safe_url}: {err_txt[:600]}")
      if e.code == 403 and ("quota" in err_txt.lower() or "RESOURCE_EXHAUSTED" in err_txt):
        raise TTSQuotaError(f"HTTP 403 (quota) from {safe_url}: {err_txt[:600]}")
      if e.code in (500, 502, 503, 504) and attempt < max_retries:
        wait_s = 2.0 * (2 ** attempt)
        print(f"  ! Google TTS transient HTTP {e.code}; sleeping {wait_s:.0f}s before retry {attempt + 1}/{max_retries}...")
        time.sleep(wait_s)
        continue
      sys.exit(f"HTTP {e.code} from {safe_url}: {err_txt[:800]}")


def _ssml_escape(s):
  return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
           .replace('"', "&quot;").replace("'", "&apos;"))


def tts_google(cfg, text, out_mp3):
  """Synthesize speech via Google Cloud TTS (Gemini-TTS / Chirp3-HD / WaveNet) or Gemini API TTS.

  Returns [(word, start, end)] when SSML timepoints are available, else None (caller uses even_words).
  """
  gt = cfg.get("google_tts", {})
  ep = _google_tts_endpoint(gt)
  lang = gt.get("language_code", "ar-XA")
  voice_name = gt.get("voice_name", "Koda")
  model_name = gt.get("model_name", "gemini-3.8-flash-tts")
  prompt = gt.get("prompt", "")
  rate = float(gt.get("speaking_rate", 1.05))
  pitch = float(gt.get("pitch", 0.0))
  project_id = str(gt.get("project_id", "")).strip()

  if ep == "gemini":
    key = str(gt.get("gemini_api_key", "")).strip()
    if not _looks_like_google_api_key(key):
      sys.exit("Google Gemini TTS needs a Google API key (AIza... or AQ....) in "
               "GEMINI_API_KEY, GOOGLE_TTS_API_KEY, or config.json google_tts.api_key "
               "(note: gen-lang-client-* is a GCP project ID, not an API key).")
    gmodel = gt.get("gemini_model") or gt.get("model_name") or "gemini-3.8-flash-tts"
    url = (f"https://generativelanguage.googleapis.com/v1beta/models/{gmodel}:generateContent"
           f"?key={urllib.parse.quote(key)}")
    # Gemini TTS requires '<style prompt>:\n<transcript>' (with colon); without ':' it reads the prompt aloud.
    # Lite TTS models read prefixed style prompts aloud and disallow systemInstruction, so send transcript only.
    p = str(prompt or "").strip().rstrip(":")
    used_prompt = bool(p and "lite-tts" not in gmodel.lower())
    spoken = f"{p}:\n{text}" if used_prompt else text
    def _call_gemini(txt):
      body = json.dumps({
          "contents": [{"parts": [{"text": txt}]}],
          "generationConfig": {
              "responseModalities": ["AUDIO"],
              "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice_name}}},
          },
      }).encode()
      resp = json.loads(_http_post_retry(url, {"Content-Type": "application/json"}, body))
      part = resp["candidates"][0]["content"]["parts"][0]["inlineData"]
      raw = base64.b64decode(part["data"])
      mime = str(part.get("mimeType", "")).lower()
      if "pcm" in mime or "l16" in mime:
        m = re.search(r"rate=(\d+)", mime)
        sr = m.group(1) if m else "24000"
        pcm = Path(out_mp3).with_suffix(".pcm")
        pcm.write_bytes(raw)
        run(["ffmpeg", "-y", "-loglevel", "error", "-f", "s16le", "-ar", sr, "-ac", "1",
             "-i", pcm, "-c:a", "libmp3lame", "-b:a", "192k", out_mp3])
        pcm.unlink(missing_ok=True)
      elif Path(out_mp3).suffix.lower() == ".mp3" and "mpeg" not in mime and "mp3" not in mime:
        ext = ".wav" if "wav" in mime else ".audio"
        tmp_raw = Path(out_mp3).with_suffix(ext)
        tmp_raw.write_bytes(raw)
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", tmp_raw,
             "-c:a", "libmp3lame", "-b:a", "192k", out_mp3])
        tmp_raw.unlink(missing_ok=True)
      else:
        Path(out_mp3).write_bytes(raw)
    _call_gemini(spoken)
    # Guard against stochastic Gemini TTS prompt leakage (reading the English style prompt aloud).
    n_words = len(spoken_text(text).split())
    max_ok = max(9.5, n_words * 0.75 + 3.5)
    if used_prompt and duration(out_mp3) > max_ok:
      print(f"  ! Google TTS output too long ({duration(out_mp3):.1f}s for {n_words} words — prompt likely spoken); retrying transcript-only")
      _call_gemini(text)
    return None

  # Google Cloud Text-to-Speech API (v1beta1 supports enableTimePointing + Gemini-TTS + Chirp3-HD).
  api_key = str(gt.get("api_key", "")).strip()
  headers = {"Content-Type": "application/json; charset=utf-8"}
  if _looks_like_google_api_key(api_key) and not _is_auth_capable_api_key(api_key):
    url = f"https://texttospeech.googleapis.com/v1beta1/text:synthesize?key={urllib.parse.quote(api_key)}"
    if project_id:
      headers["x-goog-user-project"] = project_id
  else:
    tok = _gcloud_access_token()
    if not tok:
      sys.exit("Google Cloud TTS needs either a standard Cloud API key (AIza...) in "
               "GOOGLE_TTS_API_KEY, or `gcloud auth application-default login` "
               "(note: AQ.* keys require google_tts.endpoint = 'gemini', and gen-lang-client-* is a project ID).")
    url = "https://texttospeech.googleapis.com/v1beta1/text:synthesize"
    headers["Authorization"] = f"Bearer {tok}"
    if project_id:
      headers["x-goog-user-project"] = project_id

  voice_obj = {"languageCode": lang}
  if voice_name:
    voice_obj["name"] = voice_name
  if model_name:
    voice_obj["modelName"] = model_name

  audio_cfg = {"audioEncoding": "MP3", "speakingRate": rate}
  if pitch and not model_name and "chirp" not in voice_name.lower():
    audio_cfg["pitch"] = pitch

  use_ssml_marks = (not model_name) and ("chirp" not in voice_name.lower())
  words_clean = spoken_text(text).split()
  if use_ssml_marks and words_clean:
    ssml = "<speak>" + " ".join(
        f'<mark name="w{k}"/>{_ssml_escape(w)}' for k, w in enumerate(words_clean)
    ) + "</speak>"
    payload = {
        "input": {"ssml": ssml},
        "voice": voice_obj,
        "audioConfig": audio_cfg,
        "enableTimePointing": ["SSML_MARK"],
    }
  else:
    inp = {"text": text}
    if model_name and prompt:
      inp["prompt"] = prompt
    payload = {"input": inp, "voice": voice_obj, "audioConfig": audio_cfg}

  resp = json.loads(_http_post_retry(url, headers, json.dumps(payload).encode()))
  Path(out_mp3).write_bytes(base64.b64decode(resp["audioContent"]))
  tps = resp.get("timepoints") or []
  if use_ssml_marks and tps:
    starts = {}
    for tp in tps:
      m = re.match(r"^w(\d+)$", str(tp.get("markName", "")))
      if m:
        starts[int(m.group(1))] = float(tp.get("timeSeconds", 0.0))
    if starts:
      total_raw = duration(out_mp3)
      out_words = []
      for k, w in enumerate(words_clean):
        s = starts.get(k, out_words[-1][2] if out_words else 0.0)
        e = starts.get(k + 1, total_raw)
        out_words.append((w, s, max(s + 0.05, e)))
      return out_words
  return None


def tts_order(cfg, args=None):
  """Ordered list of TTS providers from --tts, TTS_PROVIDER, or config.json tts.order (default: ['elevenlabs'])."""
  override = getattr(args, "tts", None) or os.environ.get("TTS_PROVIDER")
  if override:
    order = [p.strip().lower() for p in str(override).split(",") if p.strip()]
  else:
    raw = (cfg.get("tts") or {}).get("order")
    if isinstance(raw, list) and raw:
      order = [str(p).strip().lower() for p in raw if str(p).strip()]
    elif cfg.get("voice", {}).get("provider"):
      order = [str(cfg["voice"]["provider"]).strip().lower()]
    else:
      order = ["elevenlabs"]
  for p in order:
    if p not in ("elevenlabs", "google"):
      sys.exit(f'TTS provider must be "elevenlabs" or "google" (got "{p}").')
  return order or ["elevenlabs"]


def tts_provider(cfg, args=None):
  return tts_order(cfg, args)[0]


def parse_scene_indices(raw, total_scenes):
  """Parse --scenes specs like '0', '0,2', '1-3', or 'outro' into a set of 0-based indices (outro = total_scenes)."""
  if raw is None or raw == "":
    return None
  out = set()
  tokens = raw if isinstance(raw, (list, tuple)) else [raw]
  for tok in tokens:
    for part in str(tok).split(","):
      part = part.strip().lower()
      if not part:
        continue
      if part == "outro":
        out.add(total_scenes)
      elif "-" in part and part.count("-") == 1:
        a, b = part.split("-")
        if not (a.isdigit() and b.isdigit()):
          sys.exit(f"Invalid --scenes range '{part}' (use 0-based indices like 0, 0,2, 1-3, or outro)")
        for idx in range(int(a), int(b) + 1):
          out.add(idx)
      elif part.isdigit():
        out.add(int(part))
      else:
        sys.exit(f"Invalid --scenes value '{part}' (use 0-based indices like 0, 0,2, 1-3, or outro)")
  return out


def chars_to_words(chars, starts, ends):
  words, cur, s, e = [], "", None, None
  for c, cs, ce in zip(chars, starts, ends):
    if c.isspace():
      if cur:
        words.append((cur, s, e))
      cur, s = "", None
      continue
    if s is None:
      s = cs
    cur, e = cur + c, ce
  if cur:
    words.append((cur, s, e))
  return words


def tts_fake(text, out_mp3):
  """Offline stand-in: a quiet tone sized like real speech (~2.6 words/s)."""
  words = text.split()
  dur = max(1.5, len(words) / 2.6)
  run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
       "-i", f"sine=frequency=220:duration={dur:.2f}", "-af", "volume=1.5",
       "-c:a", "libmp3lame", "-b:a", "128k", out_mp3])
  step = dur / max(1, len(words))
  return [(w, i * step, (i + 1) * step) for i, w in enumerate(words)]


def trim_edges(src, dst, threshold_db):
  """Cut leading and trailing silence only, so word timings stay valid."""
  f = (f"silenceremove=start_periods=1:start_threshold={threshold_db}dB:start_silence=0.05,"
       f"areverse,"
       f"silenceremove=start_periods=1:start_threshold={threshold_db}dB:start_silence=0.12,"
       f"areverse")
  run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-af", f, "-ar", "44100", "-ac", "1", dst])


def squeeze_pauses(src, dst, threshold_db, max_pause):
  """Shortens every internal pause longer than max_pause to max_pause."""
  f = (f"silenceremove=stop_periods=-1:stop_duration={max_pause}:"
       f"stop_threshold={threshold_db}dB:stop_silence={max_pause}")
  run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-af", f, "-ar", "44100", "-ac", "1", dst])


def all_scenes(cfg, script, style="3b1b"):
  """Script scenes plus the fixed outro from config (unless the script opts out)."""
  scenes = list(script["scenes"])
  if cfg.get("outro") and not script.get("no_outro"):
    outro = dict(cfg["outro"], _outro=True)
    if script.get("card_bg"):
      outro["card_bg"] = script["card_bg"]
    elif style and style != "3b1b":
      outro["card_bg"] = _styles_module().card_bg_for_style(style)
    elif any(s.get("anim") for s in scenes):
      outro["card_bg"] = "0x131314"
    scenes.append(outro)
  return scenes


def voice_files(scene, i, work):
  """(final wav, timings json, raw tts mp3, manual mp3) for a scene.

  The outro voice is shared by every video, so it lives in assets/ and is made once.
  Manual files: videos/<name>/voice_in/01.mp3, 02.mp3 ... and assets/outro.mp3.
  """
  if scene.get("_outro"):
    a = ROOT / "assets"
    a.mkdir(exist_ok=True)
    return a / "outro_voice.wav", a / "outro_voice.json", a / "outro_raw.mp3", a / "outro.mp3"
  b = work / f"voice_{i:02d}"
  return (b.with_suffix(".wav"), b.with_suffix(".json"), work / f"voice_{i:02d}_raw.mp3",
          work.parent / "voice_in" / f"{i + 1:02d}.mp3")


def spoken_text(text):
  """Drops ElevenLabs tags (<break .../>, [pause]) so captions show only real words."""
  return re.sub(r"\s+", " ", re.sub(r"<[^>]*>|\[[^\]]*\]", " ", text)).strip()


def even_words(text, total):
  words = spoken_text(text).split()
  step = total / max(1, len(words))
  return [(w, k * step, (k + 1) * step) for k, w in enumerate(words)]


def make_silence(out, seconds):
  run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
       "anullsrc=r=44100:cl=mono", "-t", f"{max(0.1, seconds):.2f}", out])


def check_tashkeel(label, text):
  """Deprecated no-op: full Arabic Tashkeel is no longer required for Tunisian Derja."""
  return


def _elevenlabs_mode(cfg):
  vc = cfg.get("voice", {})
  lang = vc.get("language_code", "")
  st = vc.get("stability", 0.5)
  sb = vc.get("similarity_boost", 0.8)
  sy = vc.get("style", 0.2)
  return f"elevenlabs:{vc.get('voice_id', '')}/{vc.get('model_id', 'eleven_multilingual_v2')}/{lang}/{st}/{sb}/{sy}"


def _google_mode(cfg):
  gt = cfg.get("google_tts", {})
  ep = _google_tts_endpoint(gt)
  mdl = (gt.get("gemini_model") or gt.get("model_name") or "gemini-3.8-flash-tts") if ep == "gemini" else gt.get("model_name", "")
  ph = hashlib.sha1(str(gt.get("prompt", "")).strip().encode("utf-8")).hexdigest()[:8]
  return (f"google:{ep}/{mdl}/{gt.get('voice_name', '')}/{gt.get('language_code', 'ar-XA')}/"
          f"{gt.get('speaking_rate', 1.05)}/{ph}")


def _is_fake(args=None):
  return bool(getattr(args, "fake", False) or str(os.environ.get("FAKE", "")).strip().lower() in ("1", "true", "yes"))


def voice_mode(cfg, args):
  """Where a new voice would come from; stored next to each voice file."""
  if _is_fake(args):
    return "fake"
  prov = tts_provider(cfg, args)
  if prov == "google":
    return _google_mode(cfg)
  return _elevenlabs_mode(cfg)


def stamp_path(out):
  return out.with_name(out.stem + ".stamp.json")


def _google_voice_sig(src):
  """Extract (voice_name, language_code, speaking_rate, prompt_hash) from a google:* stamp."""
  if not str(src or "").startswith("google:"):
    return None
  parts = str(src).split("/")
  return tuple(parts[2:]) if len(parts) >= 5 else None


def voice_is_ready(scene, out, js, mode, cfg=None):
  """A voice is reused if it exists, matches this exact text, and is a real (non-fake) voice.

  Existing real WAVs (stamped google:*, elevenlabs:*, manual, legacy, or silent) are preserved
  across TTS provider switches and offline --fake tests unless --force is passed or the text
  changed. 'fake' WAVs are never accepted for real runs.
  """
  if not (out.exists() and js.exists()):
    return False
  st = stamp_path(out)
  if not st.exists():
    return True
  try:
    stamp = json.loads(st.read_text(encoding="utf-8"))
  except ValueError:
    return False
  if stamp.get("text") != scene.get("voice", ""):
    return False
  prev = str(stamp.get("src", ""))
  if prev in ("manual", "legacy", "silent"):
    return True
  if prev == "fake":
    return mode == "fake"
  if prev == mode:
    return True
  if prev.startswith("google:") or prev.startswith("elevenlabs:"):
    return True
  return False


def _derja_module():
  """Loads tools/derja_check.py if present."""
  p = ROOT / "tools" / "derja_check.py"
  if not p.exists():
    return None
  sys.path.insert(0, str(ROOT / "tools"))
  import derja_check
  return derja_check


def _write_fallback_derja_report(issues, report_path, script_path=None, fixes=None):
  lines = ["# Tunisian Derja Check Report", ""]
  if script_path:
    lines.append(f"- Script: `{script_path}`")
  errs = sum(1 for x in issues if str(x.get("severity", "error")).lower() in ("error", "err", "fail"))
  warns = len(issues) - errs
  lines.append(f"- Summary: **{len(issues)}** issue(s) ({errs} error(s), {warns} warning(s))")
  if fixes:
    lines.append(f"- Auto-fixes applied: **{len(fixes)}**")
  lines.append("")
  if not issues:
    lines.append("All checks passed (0 issues).")
  else:
    for x in issues:
      sev = str(x.get("severity", "error")).upper()
      loc = x.get("field") or x.get("location") or ""
      msg = x.get("message") or x.get("token") or ""
      sug = x.get("suggestion") or ""
      s = f"- **[{sev}]** `{loc}`: {msg}" if loc else f"- **[{sev}]** {msg}"
      if sug and sug not in s:
        s += f" (suggestion: `{sug}`)"
      lines.append(s)
  Path(report_path).write_text("\n".join(lines) + "\n", encoding="utf-8")
  return Path(report_path)


def run_derja_check(script, script_path=None, cfg=None, label="", strict=False,
                    write_report=False, block_on_errors=False, fixes=None):
  """Cross-checks Tunisian Derja, STEG rule, outro, and repeated hook openers."""
  mod = _derja_module()
  if mod is None:
    return 0, 0, []
  check_fn = getattr(mod, "check_script", None)
  if check_fn is None:
    return 0, 0, []
  sig = inspect.signature(check_fn).parameters
  kw = {}
  if "script_path" in sig and script_path is not None:
    kw["script_path"] = str(script_path)
  if "config" in sig and cfg is not None:
    kw["config"] = cfg
  if "check_siblings" in sig:
    kw["check_siblings"] = True
  res = check_fn(script, **kw)
  if isinstance(res, dict):
    issues = list(res.get("issues") or [])
    if not issues:
      for sev_key, sev in (("errors", "error"), ("warnings", "warning")):
        for item in (res.get(sev_key) or []):
          if isinstance(item, dict):
            issues.append(dict(item, severity=item.get("severity", sev)))
          else:
            issues.append({"severity": sev, "message": str(item)})
  elif isinstance(res, list):
    issues = [x if isinstance(x, dict) else {"severity": "error", "message": str(x)} for x in res]
  else:
    issues = []
  # If check_script didn't accept config, also run check_outro when language == derja.
  if "config" not in sig and cfg is not None and config_language(cfg) == "derja" and hasattr(mod, "check_outro"):
    outro_issues = mod.check_outro(cfg) or []
    issues.extend(x if isinstance(x, dict) else {"severity": "error", "message": str(x)} for x in outro_issues)

  if write_report and script_path is not None:
    rpath = Path(script_path).resolve().parent / "derja_report.md"
    if hasattr(mod, "write_derja_report"):
      mod.write_derja_report(issues, rpath, script_path=str(script_path), fixes=fixes, data=script)
    else:
      _write_fallback_derja_report(issues, rpath, script_path=str(script_path), fixes=fixes)

  tag = f" ({label})" if label else ""
  errs = sum(1 for x in issues if str(x.get("severity", x.get("level", "error"))).lower() in ("error", "err", "fail"))
  warns = len(issues) - errs
  if not issues:
    print(f"Derja check{tag}: OK (0 issues)")
  else:
    print(f"Derja check{tag}: {len(issues)} issue(s) ({errs} error(s), {warns} warning(s)):")
    for x in issues:
      sev = str(x.get("severity", x.get("level", "error"))).upper()
      loc = x.get("location") or x.get("where") or x.get("field") or (f"scene {x['scene']}" if x.get("scene") is not None else "")
      cat = x.get("code") or x.get("category") or x.get("rule") or x.get("kind") or ""
      msg = x.get("message") or x.get("detail") or ""
      tok = x.get("token") or x.get("word") or x.get("found") or ""
      sug = x.get("suggestion") or x.get("fix") or ""
      text_msg = msg or tok
      loc_part = f"{loc}:" if (loc and not str(text_msg).startswith(f"{loc}:")) else ""
      parts = [p for p in (f"[{sev}]", f"({cat})" if cat else "", loc_part, text_msg) if p]
      line = " ".join(parts)
      if sug and sug not in line:
        line += f" -> {sug}"
      print(f"  ! {line}")
  if block_on_errors and errs > 0:
    sys.exit(f"Derja check blocked voice generation ({errs} error(s)). "
             f"Run `python3 shorts.py check {script_path or '<script>'} --fix` or pass --skip-derja.")
  if strict and len(issues) > 0:
    sys.exit(f"Derja check failed (--strict) with {len(issues)} issue(s).")
  return errs, warns, issues


def cmd_check(args):
  cfg = load_config(required=False)
  spath, script, _ = load_script(args.script)
  fixes = None
  if getattr(args, "fix", False):
    mod = _derja_module()
    if mod is None:
      sys.exit("tools/derja_check.py not found.")
    if hasattr(mod, "fix_file"):
      script, fixes = mod.fix_file(str(spath), write=True)
    elif hasattr(mod, "fix_script"):
      script, fixes = mod.fix_script(script)
      spath.write_text(json.dumps(script, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    else:
      sys.exit("tools/derja_check.py does not support --fix.")
    print(f"Derja auto-fix ({spath.parent.name}): applied {len(fixes or [])} fix(es)")
  write_rep = bool(getattr(args, "report", False) or getattr(args, "fix", False))
  errs, _, _ = run_derja_check(script, script_path=spath, cfg=cfg, label=spath.parent.name,
                               strict=args.strict, write_report=write_rep, block_on_errors=False, fixes=fixes)
  if errs > 0 and not args.strict:
    sys.exit(1)


def voice_cache_key(text, src):
  return hashlib.sha1(f"{src}\n{text}".encode("utf-8")).hexdigest()[:16]


def cmd_voice(args):
  cfg = load_config()
  spath, script, work = load_script(args.script)
  if not getattr(args, "skip_derja", False) and not getattr(args, "_derja_checked", False):
    run_derja_check(script, script_path=spath, cfg=cfg, label=spath.parent.name,
                    write_report=True, block_on_errors=True)
  vc = cfg["voice"]
  thr = vc.get("silence_threshold_db", -40)
  order = tts_order(cfg, args)
  mode = voice_mode(cfg, args)
  el_mode = _elevenlabs_mode(cfg)
  g_mode = _google_mode(cfg)
  selected = parse_scene_indices(getattr(args, "scenes", None), len(script["scenes"]))
  cache = work / "voice_cache"
  done, need = [], []
  google_quota_exhausted = False
  for i, scene in enumerate(all_scenes(cfg, script)):
    out, js, raw, manual = voice_files(scene, i, work)
    label = "outro" if scene.get("_outro") else f"scene {i + 1}"
    if selected is not None and i not in selected:
      print(f"{label}: skipped (--scenes)")
      continue
    text = scene.get("voice", "")
    if voice_is_ready(scene, out, js, mode, cfg=cfg) and not args.force:
      print(f"{label}: voice ready")
      if not stamp_path(out).exists():
        stamp_path(out).write_text(json.dumps({"text": text, "src": "legacy"}, ensure_ascii=False),
                                   encoding="utf-8")
      done.append((label, out))
      continue
    # Same text already voiced (e.g. scenes shifted by a new hook scene): reuse it, no credits.
    if not scene.get("_outro") and not args.force:
      cache_candidates = (mode, el_mode, g_mode, "manual") if mode != "fake" else ("fake", "manual")
      hit_pair = next(((cache / f"{voice_cache_key(text, s)}", s) for s in cache_candidates
                       if (cache / f"{voice_cache_key(text, s)}.wav").exists()), None)
      if hit_pair is not None and hit_pair[0].with_suffix(".json").exists():
        hit, hit_src = hit_pair
        print(f"{label}: reusing an earlier voice for the same text")
        shutil.copy2(hit.with_suffix(".wav"), out)
        shutil.copy2(hit.with_suffix(".json"), js)
        st_obj = {"text": text, "src": hit_src}
        if mode.startswith("google:") and hit_src == el_mode:
          st_obj["fallback_from"] = "google"
        stamp_path(out).write_text(json.dumps(st_obj, ensure_ascii=False), encoding="utf-8")
        done.append((label, out))
        continue
    if scene.get("hook") and not spoken_text(text) and not manual.exists():
      # Silent hook: the text, animation and sound effect carry it.
      print(f"{label}: silent hook")
      make_silence(out, float(scene.get("duration", HOOK_DEFAULT_DURATION)))
      js.write_text("[]")
      stamp_path(out).write_text(json.dumps({"text": text, "src": "silent"}, ensure_ascii=False),
                                 encoding="utf-8")
      done.append((label, out))
      continue
    src_kind = mode
    fallback_from = None
    if manual.exists():
      print(f"{label}: using your file {manual.name}")
      src, words, src_kind = manual, None, "manual"
    elif _is_fake(args):
      src, words = raw, tts_fake(spoken_text(text), raw)
    else:
      synthesized = False
      last_quota_err = None
      for idx_p, prov in enumerate(order):
        if prov == "google":
          if google_quota_exhausted:
            continue
          print(f"{label}: Google TTS ({_google_tts_endpoint(cfg.get('google_tts', {}))})")
          try:
            src, words = raw, tts_google(cfg, text, raw)
            src_kind = g_mode
            synthesized = True
            break
          except TTSQuotaError as e:
            google_quota_exhausted = True
            last_quota_err = e
            print(f"  ! {label}: Google TTS quota hit ({str(e).splitlines()[0][:180]})")
            continue
        elif prov == "elevenlabs":
          if not cfg.get("elevenlabs_api_key"):
            if idx_p == len(order) - 1 and not synthesized:
              need.append(manual)
            continue
          if vc.get("voice_id", "PUT").startswith("PUT"):
            sys.exit("Set voice.voice_id in config.json (ElevenLabs > Voices > your voice > ID).")
          if idx_p > 0:
            print(f"{label}: automatic fallback -> ElevenLabs TTS")
            fallback_from = order[0]
          else:
            print(f"{label}: ElevenLabs TTS")
          src, words = raw, tts_elevenlabs(cfg, text, raw)
          words = [w for w in words if not re.match(r"^[<\[]", w[0])]
          src_kind = el_mode
          synthesized = True
          break
      if not synthesized:
        if manual in need:
          continue
        if last_quota_err is not None:
          sys.exit(f"TTS quota exhausted for provider order {order}: {str(last_quota_err)[:300]}")
        need.append(manual)
        continue
    if vc.get("squeeze_pauses"):
      tmp = out.with_name(out.stem + "_sq.wav")
      safe_filter(src, tmp, lambda: squeeze_pauses(src, tmp, thr, vc.get("max_pause", 0.25)))
      safe_filter(tmp, out, lambda: trim_edges(tmp, out, thr))
    else:
      safe_filter(src, out, lambda: trim_edges(src, out, thr))
    total = duration(out)
    if not words:
      words = even_words(text, total)
    else:
      # Pause squeezing and edge trimming change the length; stretch timings to match.
      s0, e1 = words[0][1], words[-1][2]
      ratio = total / max(0.01, e1 - s0)
      words = [(w, (s - s0) * ratio, (e - s0) * ratio) for w, s, e in words]
    js.write_text(json.dumps(words, ensure_ascii=False))
    stamp_obj = {"text": text, "src": src_kind}
    if fallback_from:
      stamp_obj["fallback_from"] = fallback_from
    stamp_path(out).write_text(json.dumps(stamp_obj, ensure_ascii=False), encoding="utf-8")
    if not scene.get("_outro"):
      cache.mkdir(exist_ok=True)
      key = cache / voice_cache_key(text, src_kind)
      shutil.copy2(out, key.with_suffix(".wav"))
      shutil.copy2(js, key.with_suffix(".json"))
    done.append((label, out))
  print("voice ready:", ", ".join(f"{l}={duration(p):.1f}s" for l, p in done))
  if need:
    print("\nMissing voice files. Either set ELEVENLABS_API_KEY, or put these files in place:")
    for p in need:
      print("  ", p)
    sys.exit(1)


# ---------------------------------------------------------------- 2. plan

def library_index(lib):
  """Clip name + optional sidecar tags (clip.mp4 -> clip.txt with keywords)."""
  items = []
  for p in sorted(lib.rglob("*")):
    if p.suffix.lower() not in VIDEO_EXT:
      continue
    tags = p.stem.replace("_", " ").replace("-", " ").lower()
    side = p.with_suffix(".txt")
    if side.exists():
      tags += " " + side.read_text(encoding="utf-8").lower()
    items.append((p, set(re.findall(r"\w+", tags))))
  return items


def match_scene(scene, index, used):
  if scene.get("clip"):
    p = (ROOT / "library" / scene["clip"])
    return p if p.exists() else None
  want = set(re.findall(r"\w+", " ".join(scene.get("tags", [])).lower()))
  best, score = None, 0
  for p, tags in index:
    s = len(want & tags) - (0.5 if p in used else 0)
    if s > score:
      best, score = p, s
  return best


def cmd_plan(args):
  cfg = load_config()
  _, script, work = load_script(args.script)
  style_slug = resolve_video_style(cfg, script, args)
  index = library_index(ROOT / "library")
  plan, used, missing = [], set(), []
  for i, scene in enumerate(all_scenes(cfg, script, style=style_slug)):
    label = "outro" if scene.get("_outro") else f"scene {i + 1}"
    if scene.get("anim"):
      clip = anim_clip_path(work, i, style_slug)
      clip = clip if clip.exists() else None
    else:
      clip = match_scene(scene, index, used)
    if clip:
      used.add(clip)
    elif not scene.get("card") and not scene.get("hook"):
      missing.append(i)
    # A hook scene without an animation gets a plain card background.
    plan.append({"scene": i, "clip": str(clip) if clip else None,
                 "card": bool(scene.get("card") or (scene.get("hook") and not clip)),
                 "tags": scene.get("tags", []), "search": scene.get("search", "")})
    shown = clip.name if clip else ("auto card" if (scene.get("card") or scene.get("hook")) else "MISSING")
    want = scene.get("clip") or scene.get("tags")
    print(f"{label}: {shown}  (wants {want})")
  plan_file_path(work, style_slug).write_text(json.dumps(plan, ensure_ascii=False, indent=2))
  if missing:
    print(f"\n{len(missing)} scene(s) need a clip in library/: "
          + ", ".join(str(all_scenes(cfg, script, style=style_slug)[i].get("clip") or i + 1) for i in missing))
  return missing


# ---------------------------------------------------------------- 2b. animations (JSON scenes)

def _styles_module():
  sys.path.insert(0, str(ROOT / "tools"))
  try:
    import anim_styles  # noqa: F401
  except ImportError as e:
    sys.exit(f"Style engine needs pycairo + numpy: {e}")
  return anim_styles


def resolve_video_style(cfg, script, args=None):
  """Resolve canonical visual style: CLI --style > script.json 'style' > config.json 'style' > '3b1b'."""
  raw = getattr(args, "style", None) or script.get("style") or (cfg or {}).get("style") or "3b1b"
  try:
    return _styles_module().resolve_style(raw)
  except ValueError as e:
    sys.exit(str(e))


def anim_clip_path(work, i, style="3b1b"):
  if style and style != "3b1b":
    return work.parent / "clips" / style / f"{i + 1:02d}.mp4"
  return work.parent / "clips" / f"{i + 1:02d}.mp4"


def plan_file_path(work, style="3b1b"):
  return work / ("plan.json" if (not style or style == "3b1b") else f"plan_{style}.json")


def output_stem(spath, script, style="3b1b"):
  base = script.get("name", spath.parent.name)
  return base if (not style or style == "3b1b") else f"{base}_{style}"


def cover_paths(spath, script, style="3b1b"):
  if not style or style == "3b1b":
    return spath.parent / "cover.png", spath.parent / "cover_square.png"
  stem = output_stem(spath, script, style)
  return spath.parent / f"{stem}_cover.png", spath.parent / f"{stem}_cover_square.png"


def styled_captions(cfg, script, style_slug="3b1b", animated=False):
  """Merge config captions, animation margin, visual style light/dark theme, and script overrides."""
  ov = _styles_module().ass_style_overrides(style_slug) if style_slug != "3b1b" else {}
  return {**(cfg or {}).get("captions", {}), **({"margin_v": 420} if animated else {}),
          **ov, **script.get("captions", {})}


def _anim_module():
  sys.path.insert(0, str(ROOT / "tools"))
  try:
    import anim_dsl  # noqa: F401
  except ImportError as e:
    sys.exit(f"Animations need pycairo: pip install pycairo  ({e})")
  return anim_dsl


def cmd_animate(args):
  """Renders every scene that has an "anim" spec (only when the spec changed)."""
  cfg = load_config(required=False)
  _, script, work = load_script(args.script)
  style_slug = resolve_video_style(cfg, script, args)
  selected = parse_scene_indices(getattr(args, "scenes", None), len(script["scenes"]))
  todo = [(i, s) for i, s in enumerate(script["scenes"])
          if s.get("anim") and (selected is None or i in selected)]
  if not todo:
    return
  dsl = _anim_module()
  for i, scene in todo:
    if hasattr(dsl, "check_english_labels"):
      for orig, fr in dsl.check_english_labels(scene["anim"]):
        print(f"scene {i + 1}: normalized English label '{orig}' -> '{fr}'")
    out = anim_clip_path(work, i, style_slug)
    out.parent.mkdir(parents=True, exist_ok=True)
    spec = json.dumps(scene["anim"], sort_keys=True, ensure_ascii=False)
    stamp = out.with_suffix(".json")
    if out.exists() and stamp.exists() and stamp.read_text(encoding="utf-8") == spec:
      print(f"scene {i + 1} [{style_slug}]: animation up to date")
      continue
    print(f"scene {i + 1} [{style_slug}]: rendering animation")
    dsl.render_spec(scene["anim"], out, scene.get("anim_seconds", 10), style=style_slug)
    stamp.write_text(spec, encoding="utf-8")


def fonts_opt():
  """The ass filter's fontsdir option for the bundled fonts/ folder ("" if absent)."""
  fonts = ROOT / "fonts"
  return f":fontsdir='{fonts.as_posix().replace(':', chr(92) + ':')}'" if fonts.is_dir() else ""


def render_frame(dsl, anim, png, t=4.0, style="3b1b"):
  """One PNG of an anim spec at time t in the requested visual style."""
  params = inspect.signature(dsl.render_spec).parameters
  kw = {"preview_png": png}
  if "preview_t" in params:
    kw["preview_t"] = t
  if "style" in params:
    kw["style"] = style
  dsl.render_spec(anim, None, **kw)


def cmd_preview(args):
  """One PNG per animated scene (at t=4 s, hooks at t=1 s) with the title/caption zones shaded."""
  cfg = load_config(required=False)
  spath, script, work = load_script(args.script)
  run_derja_check(script, script_path=spath, cfg=cfg, label=spath.parent.name, strict=False)
  style_slug = resolve_video_style(cfg, script, args)
  dsl = _anim_module()
  pdir = work.parent / ("preview" if style_slug == "3b1b" else f"preview/{style_slug}")
  pdir.mkdir(parents=True, exist_ok=True)
  shots = []
  for i, scene in enumerate(script["scenes"]):
    if not scene.get("anim"):
      continue
    if hasattr(dsl, "check_english_labels"):
      for orig, fr in dsl.check_english_labels(scene["anim"]):
        print(f"scene {i + 1}: normalized English label '{orig}' -> '{fr}'")
    png = pdir / f"{i + 1:02d}.png"
    render_frame(dsl, scene["anim"], png, 1.0 if scene.get("hook") else 4.0, style=style_slug)
    if scene.get("hook") and scene.get("hook_text"):
      # Burn the hook text as it will appear (after the pop), to check the Arabic and the fit.
      ass = pdir / f"{i + 1:02d}_hook.ass"
      write_ass(ass, [(0, 5, hook_cue_text(scene["hook_text"], scene.get("hook_y", HOOK_TEXT_Y),
                                           pop=False), "Hook")],
                styled_captions(cfg, script, style_slug, animated=True), fade=False)
      tmp = pdir / f"{i + 1:02d}_hook.png"
      run(["ffmpeg", "-y", "-loglevel", "error", "-i", png, "-vf",
           f"ass='{ass.as_posix().replace(':', chr(92) + ':')}'{fonts_opt()}",
           "-frames:v", "1", "-update", "1", tmp])
      tmp.replace(png)
    marked = pdir / f"{i + 1:02d}_zones.png"
    # Red = title zone, yellow = caption zone: drawings must stay out of both.
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", png, "-vf",
         "drawbox=y=150:h=190:w=iw:color=red@0.25:t=fill,"
         "drawbox=y=1330:h=280:w=iw:color=yellow@0.20:t=fill,scale=360:-2", marked])
    shots.append(marked)
  if shots:
    sheet = work.parent / ("preview.png" if style_slug == "3b1b" else f"preview_{style_slug}.png")
    ins = []
    for s in shots:
      ins += ["-i", s]
    run(["ffmpeg", "-y", "-loglevel", "error", *ins, "-filter_complex",
         f"hstack={len(shots)}" if len(shots) > 1 else "null", sheet])
    print(f"Preview [{style_slug}]: {sheet}")


# ---------------------------------------------------------------- 3. fetch

def cmd_fetch(args):
  _, script, work = load_script(args.script)
  missing = cmd_plan(args)
  dest = ROOT / "library" / "_candidates"
  dest.mkdir(parents=True, exist_ok=True)
  for i in missing:
    scene = script["scenes"][i]
    q = scene.get("search") or " ".join(scene.get("tags", []))
    if not q:
      continue
    print(f"\nscene {i}: searching '{q}'")
    run(["yt-dlp", f"ytsearch{args.n}:{q} shorts",
         "--match-filter", f"duration < {args.max_len}",
         "-f", "bv*[height<=1920][ext=mp4]+ba[ext=m4a]/b[ext=mp4]/b",
         "--merge-output-format", "mp4", "--no-playlist", "--restrict-filenames",
         "-o", str(dest / f"scene{i:02d}_%(id)s.%(ext)s"),
         "--write-info-json", "--ignore-errors"])
  print(f"\nCandidates in {dest}. Watch them, move the good ones to library/ with a clear name.")


# ---------------------------------------------------------------- 4. build

def ass_time(t):
  h, rem = divmod(max(0, t), 3600)
  m, s = divmod(rem, 60)
  return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def rtl_ass(text):
  """Wrap Arabic / mixed Arabic+French ASS lines in RLE..PDF so French words stay in RTL order."""
  idx = 0
  while idx < len(text) and text[idx] == "{":
    end = text.find("}", idx)
    if end == -1:
      break
    idx = end + 1
  prefix, body = text[:idx], text[idx:]
  parts = []
  for line in body.split("\\N"):
    if re.search(r"[\u0600-\u06FF]", line):
      parts.append(f"\u202b{line}\u202c")
    else:
      parts.append(line)
  return prefix + "\\N".join(parts)


def write_ass(path, cues, style, play=(W, H), fade=True):
  font = style.get("font", "Noto Sans Arabic")
  size = style.get("size", 86)
  color = style.get("color", "&H0000FFFF")  # ASS is &HAABBGGRR: yellow
  outline_color = style.get("outline_color", "&H00000000")
  back_color = style.get("back_color", "&H80000000")
  outline = style.get("outline", 6)
  shadow = style.get("shadow", 2)
  margin_v = style.get("margin_v", 520)
  hook_size = style.get("hook_size", int(size * 1.75))
  title_color = style.get("title_color", "&H00FFFFFF")
  title_outline = style.get("title_outline", "&H00000000")
  title_back = style.get("title_back", "&HA0000000")
  card_color = style.get("card_color", "&H00FFFFFF")
  card_outline = style.get("card_outline", "&H00000000")
  hook_color = style.get("hook_color", "&H0000E5FF")
  hook_outline = style.get("hook_outline", "&H00000000")
  hook_back = style.get("hook_back", "&H90000000")
  hook_outline_w = style.get("hook_outline_w", 10)
  hook_shadow = style.get("hook_shadow", 5)
  head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {play[0]}
PlayResY: {play[1]}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{font},{size},{color},&H00FFFFFF,{outline_color},{back_color},-1,0,0,0,100,100,0,0,1,{outline},{shadow},2,60,60,{margin_v},1
Style: Title,{font},{int(size*1.1)},{title_color},&H00FFFFFF,{title_outline},{title_back},-1,0,0,0,100,100,0,0,3,18,0,8,60,60,180,1
Style: Card,{font},{int(size*1.3)},{card_color},&H00FFFFFF,{card_outline},&H80000000,-1,0,0,0,100,100,0,0,1,5,0,5,70,70,0,1
Style: CardPhoto,{font},{int(size*0.84)},&H00FFFFFF,&H00FFFFFF,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,4,2,2,72,72,66,1
Style: Hook,{font},{hook_size},{hook_color},&H00FFFFFF,{hook_outline},{hook_back},-1,0,0,0,100,100,0,0,1,{hook_outline_w},{hook_shadow},5,50,50,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
  fad = "{\\fad(60,60)}" if fade else ""
  lines = [f"Dialogue: 0,{ass_time(s)},{ass_time(e)},{st},,0,0,0,,{fad}{rtl_ass(t)}"
           for s, e, t, st in cues]
  Path(path).write_text(head + "\n".join(lines) + "\n", encoding="utf-8")


def ass_escape(text):
  return str(text).replace("{", "").replace("}", "").replace("\r", "").replace("\n", "\\N")


def hook_lines(text, per_line=3):
  """Hook text on at most 2 balanced lines (fixed breaks, so the pop-in never re-wraps)."""
  text = str(text).replace("\\N", "\n").strip()
  if "\n" in text:
    return "\\N".join(ass_escape(l.strip()) for l in text.split("\n") if l.strip())
  words = text.split()
  if len(words) <= per_line:
    return ass_escape(text)
  # Break after punctuation if there is some ("حبس! | ما تعملش هكا"), else in the middle.
  cut = next((k + 1 for k, w in enumerate(words[:-1])
              if w[-1] in "!?؟:،.," and max(k + 1, len(words) - k - 1) <= 4), (len(words) + 1) // 2)
  return ass_escape(" ".join(words[:cut])) + "\\N" + ass_escape(" ".join(words[cut:]))


def hook_cue_text(text, y=HOOK_TEXT_Y, x=W // 2, pop=True):
  """Big centered hook text; pops in (scale 30% -> 118% -> 100%) in the first 0.3 s."""
  tags = f"\\q2\\an5\\pos({x},{y})"
  if pop:
    tags += "\\fscx30\\fscy30\\t(0,170,\\fscx118\\fscy118)\\t(170,300,\\fscx100\\fscy100)"
  return "{" + tags + "}" + hook_lines(text)


# Sound effects are synthesized by ffmpeg (no audio files to ship or license).
SFX = {
    # Brief rising Whoosh (0.00->0.18s) building tension into a punchy Cinematic Hit / Heavy Thud at 0.18s.
    "cinematic_hit": (
        "complex",
        "anoisesrc=d=0.22:c=pink:r=44100:a=1.0,"
        "bandpass=f=850:width_type=o:w=2.4,"
        "volume=3.2,"
        "afade=t=in:st=0:d=0.17:curve=qsin,"
        "afade=t=out:st=0.17:d=0.05:curve=qsin[w];"
        "aevalsrc='0.82*sin(2*PI*(38*t+(120/14)*(1-exp(-14*t))))*exp(-4.0*t)"
        "+0.45*sin(2*PI*78*t)*exp(-10*t)"
        "+0.30*sin(2*PI*155*t)*exp(-20*t)"
        "+0.42*(2*random(0)-1)*exp(-50*t)':s=44100:d=0.95,"
        "lowpass=f=1900,"
        "adelay=180:all=1[h];"
        "[w][h]amix=inputs=2:duration=longest:normalize=0,"
        "alimiter=limit=0.92:attack=2:release=40[out]",
    ),
    # Electric buzz + crackle that dies out.
    "zap": ("aevalsrc='(0.6*sgn(sin(2*PI*110*t))*(0.5+0.5*sgn(sin(2*PI*33*t)))"
            "+0.5*(2*random(0)-1))*exp(-5*t)':s=44100:d=0.55,highpass=f=250,lowpass=f=7000"),
    # Band-passed pink noise swelling and fading.
    "whoosh": ("anoisesrc=d=0.7:c=pink:r=44100:a=0.9,bandpass=f=900:width_type=o:w=2,"
               "afade=t=in:st=0:d=0.35,afade=t=out:st=0.35:d=0.35"),
    # Short falling blip.
    "pop": "aevalsrc='0.9*sin(2*PI*(650*t-1400*t*t))*exp(-22*t)':s=44100:d=0.22",
    # Two-tone alarm, three beeps.
    "alarm": ("aevalsrc='0.45*sgn(sin(2*PI*if(lt(mod(t,0.4),0.2),960,720)*t))':s=44100:d=1.2,"
              "lowpass=f=3200,afade=t=out:st=0.9:d=0.3"),
    # Vinyl record scratch chirp/sweep + crisp needle crackle (pattern interrupt).
    "scratch": (
        "complex",
        "aevalsrc='"
        "(0.55*sin(2*PI*(180*t+950*exp(-18*t)*sin(2*PI*7.5*t)))"
        "+0.30*sin(2*PI*(360*t+1900*exp(-16*t)*sin(2*PI*7.5*t)))"
        "+0.20*sgn(sin(2*PI*(240*t+1100*exp(-14*t)*sin(2*PI*6.0*t))))"
        ")*exp(-4.5*t)*(1-exp(-90*t))':s=44100:d=0.45,"
        "bandpass=f=1250:width_type=o:w=2.4[ch];"
        "anoisesrc=d=0.45:c=white:r=44100:a=0.35,"
        "bandpass=f=2800:width_type=o:w=1.8,"
        "afade=t=in:st=0:d=0.02,afade=t=out:st=0.22:d=0.23[cr];"
        "[ch][cr]amix=inputs=2:duration=first:normalize=0,"
        "afade=t=out:st=0.34:d=0.11,"
        "alimiter=limit=0.82:level=false:attack=2:release=30[out]",
    ),
    # Short punchy digital stutter/glitch burst (pattern interrupt).
    "glitch": (
        "complex",
        "aevalsrc='"
        "(0.42*sgn(sin(2*PI*(if(lt(mod(t,0.065),0.022),1320,if(lt(mod(t,0.065),0.044),520,2180)))*t))"
        "+0.32*(2*random(0)-1)*gt(mod(t,0.048),0.018)"
        ")*gt(sin(2*PI*22*t),-0.25)*exp(-4.2*t)':s=44100:d=0.38,"
        "highpass=f=280,lowpass=f=6800,"
        "afade=t=out:st=0.28:d=0.10,"
        "alimiter=limit=0.80:level=false:attack=2:release=25[out]",
    ),
}


def peak_db(wav):
  """Measure max_volume in dBFS via ffmpeg volumedetect (returns None if silent/unreadable)."""
  r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(wav), "-af", "volumedetect", "-f", "null", "-"],
                     capture_output=True, text=True)
  m = re.search(r"max_volume:\s*(-?[\d.]+)\s*dB", r.stderr)
  return float(m.group(1)) if m else None


def sfx_file(name, work):
  """Renders a named sound effect to work/sfx_<name>.wav (once). None if the name is unknown."""
  name = str(name or "").lower()
  if name not in SFX:
    if name:
      print(f"  ! unknown sfx '{name}' (use one of {', '.join(SFX)}); skipping it")
    return None
  out = work / f"sfx_{name}.wav"
  spec = SFX[name]
  if not out.exists():
    if isinstance(spec, tuple) and spec[0] == "complex":
      run(["ffmpeg", "-y", "-loglevel", "error", "-filter_complex", spec[1],
           "-map", "[out]", "-ac", "1", "-ar", "44100", out])
    else:
      run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", spec,
           "-ac", "1", "-ar", "44100", out])
  return out


def mix_sfx(voice_track, hits, work):
  """Mixes (time, wav, vol_spec) sound effects under the voice track; returns the new track.

  vol_spec may be ("rel_db", -14.5) to balance SFX peak relative to the speaking voice peak,
  or a float linear gain.
  """
  if not hits:
    return voice_track
  v_peak = peak_db(voice_track)
  ins, fil = ["-i", voice_track], []
  for k, (t0, wav, vol_spec) in enumerate(hits):
    ins += ["-i", wav]
    ms = int(round(t0 * 1000))
    if isinstance(vol_spec, tuple) and vol_spec[0] == "rel_db":
      s_peak = peak_db(wav)
      if v_peak is not None and s_peak is not None:
        gain_db = (v_peak + float(vol_spec[1])) - s_peak
        vol_arg = f"{gain_db:.2f}dB"
      else:
        vol_arg = f"{float(vol_spec[1]):.2f}dB"
    else:
      vol_arg = f"{float(vol_spec):.4f}"
    fil.append(f"[{k + 1}:a]adelay={ms}:all=1,volume={vol_arg}[s{k}]")
  fil.append("[0:a]" + "".join(f"[s{k}]" for k in range(len(hits)))
             + f"amix=inputs={len(hits) + 1}:duration=first:normalize=0[mx]")
  out = work / "voice_sfx.wav"
  run(["ffmpeg", "-y", "-loglevel", "error", *ins, "-filter_complex", ";".join(fil),
       "-map", "[mx]", "-ar", "44100", "-ac", "1", out])
  return out


def caption_cues(words, offset, per_cue):
  cues = []
  for k in range(0, len(words), per_cue):
    chunk = words[k:k + per_cue]
    text = " ".join(w for w, _, _ in chunk).replace("{", "").replace("}", "")
    cues.append((offset + chunk[0][1], offset + chunk[-1][2] + 0.05, text, "Cap"))
  # Close tiny gaps so the caption doesn't flicker between chunks.
  for j in range(len(cues) - 1):
    s, e, t, st = cues[j]
    cues[j] = (s, max(e, cues[j + 1][0]), t, st)
  return cues


def resolve_outro_image(scene):
  """Return Path to the outro background image if configured or if assets/outro_bg.jpg exists."""
  raw = scene.get("image")
  if raw == "":
    return None
  if raw:
    p = Path(raw)
    if not p.is_absolute():
      p = ROOT / p
    return p if p.exists() else None
  if scene.get("_outro"):
    default_img = ROOT / "assets" / "outro_bg.jpg"
    if default_img.exists():
      return default_img
  return None


def render_outro_bg_frame(img_path, out_png):
  """Scale & center-crop outro image to 1080x1920 with a sleek dark lower CTA panel (y=1470..1920)."""
  from PIL import Image, ImageDraw
  im = Image.open(img_path).convert("RGB")
  sw, sh = im.size
  scale = max(W / sw, H / sh)
  nw, nh = int(round(sw * scale)), int(round(sh * scale))
  im = im.resize((nw, nh), Image.Resampling.LANCZOS)
  left = (nw - W) // 2
  top = (nh - H) // 2
  im = im.crop((left, top, left + W, top + H)).convert("RGBA")

  overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
  draw = ImageDraw.Draw(overlay)
  # Smooth gradient scrim from y=1370 to y=1920 (leaves cat, cigarette, screwdriver & wall socket 100% clear).
  grad_top, grad_mid = 1370, 1510
  for y in range(grad_top, H):
    if y < grad_mid:
      frac = (y - grad_top) / max(1, grad_mid - grad_top)
      alpha = int(round(135 * (frac ** 1.4)))
    else:
      frac = (y - grad_mid) / max(1, H - grad_mid)
      alpha = int(round(135 + 80 * frac))
    draw.line([(0, y), (W, y)], fill=(10, 13, 18, alpha))

  # Sleek translucent dark glass panel at bottom for Mohamed's CTA + phone number.
  panel_box = [48, 1480, W - 48, 1882]
  draw.rounded_rectangle(panel_box, radius=30, fill=(10, 14, 20, 205), outline=(255, 210, 48, 165), width=3)
  # Centered gold accent bar along the top edge of the panel.
  bar_w = 190
  draw.rounded_rectangle([W // 2 - bar_w // 2, 1492, W // 2 + bar_w // 2, 1499],
                         radius=4, fill=(255, 210, 48, 245))

  out = Image.alpha_composite(im, overlay).convert("RGB")
  out.save(out_png, "PNG")
  return out_png


def cmd_build(args):
  cfg = load_config()
  spath, script, work = load_script(args.script)
  style_slug = resolve_video_style(cfg, script, args)
  plan_file = plan_file_path(work, style_slug)
  if not plan_file.exists():
    sys.exit("Run `plan` first.")
  plan = json.loads(plan_file.read_text())
  if any(p["clip"] is None and not p.get("card") for p in plan):
    sys.exit("Some scenes have no clip. Fix them (see `plan`) before building.")
  animated = any(s.get("anim") for s in script["scenes"])
  style = styled_captions(cfg, script, style_slug, animated=animated)
  per_cue = style.get("words_per_cue", 3)
  card_accent_ass = style.get("card_accent", "&H0000D4FF")
  card_bar_hex = "0x" + _styles_module().STYLES[style_slug]["card_accent"].lstrip("#").upper()

  segs, cues, voices, hits, t = [], [], [], [], 0.0
  scenes = all_scenes(cfg, script, style=style_slug)
  if len(plan) != len(scenes):
    sys.exit("Scenes changed since `plan`. Run `plan` again.")
  for i, scene in enumerate(scenes):
    hook = bool(scene.get("hook"))
    voice, js, _, _ = voice_files(scene, i, work)
    if not voice.exists():
      if not hook:
        sys.exit(f"Missing voice for scene {i + 1}. Run `voice` first.")
      # A hook may be silent: the build goes on with silence instead of failing.
      print(f"  ! scene {i + 1} (hook) has no voice file; using silence")
      voice = work / f"silence_{i:02d}.wav"
      make_silence(voice, float(scene.get("duration", HOOK_DEFAULT_DURATION)))
      words = []
    else:
      words = json.loads(js.read_text()) if js.exists() else []
    sfx_name = scene.get("sfx") if hook else (scene.get("sfx") or (cfg.get("intro_sfx") if i == 0 else None))
    lead = float(SFX_PRE_ROLL.get(str(sfx_name or "").lower(), 0.0)) if i == 0 else 0.0
    d = duration(voice) + lead + scene.get("pad", 0.15)
    if hook:
      d = max(d, float(scene.get("duration", HOOK_DEFAULT_DURATION)))
    seg = work / f"seg_{i:02d}.mp4"
    if plan[i]["clip"]:
      clip = Path(plan[i]["clip"])
      start = scene.get("clip_start", 0)
      zoom = scene.get("zoom", 1.0 if scene.get("anim") else cfg.get("default_zoom", 1.06))
      # Fill 9:16, slow push-in so reused clips look less static, drop clip audio.
      vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
            f"scale={int(W*zoom)}:-2,zoompan=z='min(1+0.0008*on,{zoom})':d=1:"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={W}x{H}:fps={FPS},"
            f"setsar=1,format=yuv420p")
      # Clips shorter than the voice loop, except hooks: replaying the flash would look like a
      # glitch, so a hook holds its last frame instead.
      loop = ["-stream_loop", "-1"]
      if hook:
        loop, vf = [], "tpad=stop_mode=clone:stop_duration=60," + vf
      run(["ffmpeg", "-y", "-loglevel", "error", *loop, "-ss", start, "-i", clip,
           "-t", f"{d:.3f}", "-vf", vf, "-an", "-c:v", "libx264", "-preset", "veryfast",
           "-crf", "20", "-r", FPS, seg])
    else:
      outro_img = resolve_outro_image(scene)
      if outro_img:
        outro_png = work / f"outro_bg_{i:02d}.png"
        render_outro_bg_frame(outro_img, outro_png)
        run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-framerate", str(FPS),
             "-i", outro_png, "-t", f"{d:.3f}", "-vf", "setsar=1,format=yuv420p",
             "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage", "-crf", "19",
             "-r", str(FPS), seg])
      else:
        # Auto card: background matching the visual style with an accent bar; text comes from ASS.
        bg = scene.get("card_bg", "0x131314" if hook else "0x0E1A2B")
        light_card = _styles_module().is_light_style(style_slug)
        vig = "" if light_card else "vignette=PI/5,"
        vf = (f"{vig}format=yuv420p" if hook else
              f"drawbox=x=0:y=ih*0.24:w=iw:h=14:color={card_bar_hex}@1:t=fill,"
              f"drawbox=x=0:y=ih*0.76:w=iw:h=14:color={card_bar_hex}@1:t=fill,"
              f"{vig}format=yuv420p")
        run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
             "-i", f"color=c={bg}:s={W}x{H}:r={FPS}", "-t", f"{d:.3f}", "-vf", vf,
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", seg])
    segs.append(seg)
    voices.append((voice, d, lead))
    if sfx_name:
      wav = sfx_file(sfx_name, work)
      if wav:
        if "sfx_volume" in scene:
          vspec = float(scene["sfx_volume"])
        else:
          vspec = ("rel_db", float(scene.get("sfx_db", cfg.get("intro_sfx_db", SFX_TARGET_DB))))
        hits.append((t, wav, vspec))
    if hook:
      # Hook: big popping text in the caption band, no title, no word captions.
      if scene.get("hook_text"):
        cues.append((t, t + d, hook_cue_text(scene["hook_text"], scene.get("hook_y", HOOK_TEXT_Y)),
                     "Hook"))
      if not sfx_name and not spoken_text(scene.get("voice", "")):
        print(f"  ! scene {i + 1}: silent hook without a sound effect: the video opens in silence"
              f" (add \"sfx\": scratch/glitch/cinematic_hit/zap/whoosh/pop/alarm or a voice)")
      t += d
      continue
    if scene.get("card"):
      if (not plan[i]["clip"]) and resolve_outro_image(scene):
        lines = [(f"{{\\c&H0030D2FF&\\fs120}}" + l[1:] + "{\\r}") if l.startswith("!") else l
                 for l in scene["card"]]
        cues.append((t, t + d, "\\N".join(lines), "CardPhoto"))
      else:
        lines = [(f"{{\\c{card_accent_ass}&\\fs150}}" + l[1:] + "{\\r}") if l.startswith("!") else l
                 for l in scene["card"]]
        cues.append((t, t + d, "\\N".join(lines), "Card"))
    if scene.get("title"):
      cues.append((t, t + d, scene["title"], "Title"))
    if not scene.get("no_captions") and not scene.get("card"):
      cues += caption_cues(words, t + lead, per_cue)
    t += d

  # Concat video segments.
  lst = work / "segs.txt"
  lst.write_text("".join(f"file '{s.as_posix()}'\n" for s in segs))
  silent = work / "video_silent.mp4"
  run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
       "-c", "copy", silent])

  # Voice track: each scene padded to its segment length (with optional intro pre-roll lead).
  vin, vfil = [], []
  for k, (v, d, lead) in enumerate(voices):
    vin += ["-i", v]
    pre = f"adelay={int(round(lead * 1000))}:all=1," if lead > 0 else ""
    vfil.append(f"[{k}:a]{pre}apad,atrim=0:{d:.3f},asetpts=N/SR/TB[a{k}]")
  vfil.append("".join(f"[a{k}]" for k in range(len(voices))) + f"concat=n={len(voices)}:v=0:a=1[vo]")
  voice_track = work / "voice_full.wav"
  run(["ffmpeg", "-y", "-loglevel", "error", *vin, "-filter_complex", ";".join(vfil),
       "-map", "[vo]", "-ar", "44100", voice_track])
  voice_track = mix_sfx(voice_track, hits, work)

  ass = work / ("captions.ass" if style_slug == "3b1b" else f"captions_{style_slug}.ass")
  write_ass(ass, cues, style)

  out = spath.parent / f"{output_stem(spath, script, style_slug)}.mp4"
  music = script.get("music") or cfg.get("default_music")
  music_path = (ROOT / music) if music else None
  ass_arg = ass.as_posix().replace(":", r"\:")
  fonts = ROOT / "fonts"
  font_opt = f":fontsdir='{fonts.as_posix().replace(':', chr(92) + ':')}'" if fonts.is_dir() else ""
  inputs = ["-i", silent, "-i", voice_track]
  if music_path and music_path.exists():
    inputs += ["-stream_loop", "-1", "-i", music_path]
    mv = cfg.get("music_volume", 0.12)
    afil = (f"[2:a]volume={mv}[m];[m][1:a]sidechaincompress=threshold=0.03:ratio=8:"
            f"attack=20:release=300[md];[1:a][md]amix=inputs=2:duration=first:normalize=0,"
            f"loudnorm=I=-14:TP=-1.5:LRA=11[aout]")
  else:
    afil = "[1:a]loudnorm=I=-14:TP=-1.5:LRA=11[aout]"
  run(["ffmpeg", "-y", "-loglevel", "error", *inputs,
       "-filter_complex", f"[0:v]ass='{ass_arg}'{font_opt}[vout];{afil}",
       "-map", "[vout]", "-map", "[aout]", "-c:v", "libx264", "-preset", "medium", "-crf", "19",
       "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart",
       "-t", f"{t:.3f}", out])
  print(f"\nDONE: {out}  ({t:.1f}s)")
  if getattr(args, "out", None):
    dest = Path(args.out)
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copy2(out, dest / out.name)
    print(f"Copied to {dest / out.name}")


# ---------------------------------------------------------------- 5. upload

def cmd_upload(args):
  cfg = load_config()
  spath, script, _ = load_script(args.script)
  video = spath.parent / (script.get("name", spath.parent.name) + ".mp4")
  page, token = cfg["fb_page_id"], cfg["fb_page_token"]
  if not (page and token):
    sys.exit("Set FB_PAGE_ID and FB_PAGE_TOKEN (or put them in config.json).")
  api = f"https://graph.facebook.com/{cfg.get('graph_version', 'v21.0')}"
  start = json.loads(http("POST", f"{api}/{page}/video_reels?" + urllib.parse.urlencode(
      {"upload_phase": "start", "access_token": token})))
  vid = start["video_id"]
  print("reel id:", vid)
  data = video.read_bytes()
  http("POST", f"https://rupload.facebook.com/video-upload/{cfg.get('graph_version', 'v21.0')}/{vid}",
       {"Authorization": f"OAuth {token}", "offset": "0", "file_size": str(len(data))}, data)
  caption = script.get("caption", "")
  if script.get("hashtags"):
    caption += "\n\n" + " ".join(script["hashtags"])
  fin = json.loads(http("POST", f"{api}/{page}/video_reels?" + urllib.parse.urlencode({
      "upload_phase": "finish", "video_id": vid, "access_token": token,
      "video_state": "PUBLISHED" if args.publish else "DRAFT", "description": caption})))
  print("finish:", fin)
  print("Published." if args.publish else "Saved as DRAFT. Review it in Meta Business Suite.")


# ---------------------------------------------------------------- 6. trends, hooks, cover

def latest_trends():
  files = sorted((ROOT / "trends").glob("????-??-??.json"))
  return files[-1] if files else None


def print_trends(data, top=10):
  print(f"\nTrends {data.get('date', '?')}  sources ok: {', '.join(data.get('sources_ok', [])) or 'none'}")
  for src, err in (data.get("sources_failed") or {}).items():
    print(f"  ! {src} failed: {str(err)[:160]}")
  for w in (data.get("warnings") or [])[:5]:
    print(f"  ! {str(w)[:160]}")
  print(f"  {len(data.get('videos', []))} videos")
  tags = data.get("hashtags") or []
  if tags:
    print("\nTop hashtags:")
    for h in tags[:top]:
      print(f"  {h.get('tag', ''):<28} x{h.get('count', 0):<3} {','.join(h.get('platforms', []))}")
  pats = sorted(data.get("hook_patterns") or [], key=lambda p: -p.get("count", 0))
  if pats:
    print("\nHook patterns (most used first):")
    for p in pats[:top]:
      ex = (p.get("example_titles") or [""])[0]
      print(f"  {p.get('pattern_id', ''):<18} x{p.get('count', 0):<3} e.g. {ex[:70]}")
  sugg = data.get("topic_suggestions") or []
  if sugg:
    print("\nTopic suggestions:")
    for s in sugg[:top]:
      done = "  [already done]" if s.get("already_done") else ""
      print(f"  - {s.get('topic_ar', '')} / {s.get('topic_fr', '')}{done}: {str(s.get('why', ''))[:90]}")


def cmd_trends(args):
  """Runs tools/trends.py into trends/<date>.json and prints a summary. Never fatal offline."""
  tool = ROOT / "tools" / "trends.py"
  if not tool.exists():
    sys.exit("tools/trends.py not found.")
  out = Path(args.out) if args.out else ROOT / "trends" / f"{datetime.date.today().isoformat()}.json"
  out.parent.mkdir(parents=True, exist_ok=True)
  cmd = [sys.executable, str(tool), "--out", str(out), "--limit", str(args.limit)]
  if args.sources:
    cmd += ["--sources", args.sources]
  print("  $", " ".join(cmd))
  try:
    r = subprocess.run(cmd, timeout=args.timeout)
    code = r.returncode
  except subprocess.TimeoutExpired:
    code = "timeout"
  if not out.exists():
    sys.exit(f"trends: nothing written (exit {code}). Offline? Hooks still work without trends.")
  try:
    data = json.loads(out.read_text(encoding="utf-8"))
  except ValueError as e:
    sys.exit(f"trends: {out} is not valid JSON ({e}).")
  if not isinstance(data, dict):
    sys.exit(f"trends: {out} has an unexpected format (not an object).")
  print_trends(data)
  print(f"\nSaved: {out}")
  if not data.get("sources_ok"):
    print("  ! every source failed: hooks will use their default ranking.")


def _hooks_module():
  sys.path.insert(0, str(ROOT / "tools"))
  try:
    import hooks  # noqa: F401
  except ImportError as e:
    sys.exit(f"tools/hooks.py could not be imported ({e}).")
  return hooks


def proposal_list(obj):
  if isinstance(obj, dict):
    obj = obj.get("proposals", [])
  return list(obj or [])


def shift_scene_files(vdir, work, n_scenes):
  """After a hook is inserted as scene 0, moves every per-scene file one slot later
  (voices, manual voice_in/NN.mp3, rendered clips) so nothing is regenerated or mismatched."""
  def mv(a, b):
    if a.exists():
      a.replace(b)
  clip_dirs = [vdir / "clips"]
  if (vdir / "clips").is_dir():
    clip_dirs += [d for d in (vdir / "clips").iterdir() if d.is_dir()]
  for i in range(n_scenes - 1, -1, -1):
    for suffix in (".wav", ".json", ".stamp.json", "_raw.mp3"):
      mv(work / f"voice_{i:02d}{suffix}", work / f"voice_{i + 1:02d}{suffix}")
    mv(vdir / "voice_in" / f"{i + 1:02d}.mp3", vdir / "voice_in" / f"{i + 2:02d}.mp3")
    for cdir in clip_dirs:
      for ext in (".mp4", ".json"):
        mv(cdir / f"{i + 1:02d}{ext}", cdir / f"{i + 2:02d}{ext}")
  (work / "plan.json").unlink(missing_ok=True)
  for pf in work.glob("plan_*.json"):
    pf.unlink(missing_ok=True)


def cmd_hooks(args):
  """Proposes hooks into <video>/hooks.json; --pick [N] inserts pattern_interrupt (default) or proposal N."""
  cfg = load_config(required=False)
  lang = args.language or config_language(cfg)
  spath, script, work = load_script(args.script)
  hfile = spath.parent / "hooks.json"
  H = _hooks_module()

  def _generate():
    tpath = Path(args.trends) if args.trends else latest_trends()
    trends = None
    if tpath and tpath.exists():
      try:
        trends = json.loads(tpath.read_text(encoding="utf-8"))
        print(f"Ranking hook styles with {tpath}")
      except ValueError as e:
        print(f"  ! {tpath} is not valid JSON ({e}); ignoring trends")
    elif args.trends:
      print(f"  ! {args.trends} not found; ignoring trends")
    topic = script.get("topic") or script.get("name") or spath.parent.name
    kw = {"trends": trends, "n": args.n, "language": lang}
    if "script" in inspect.signature(H.propose).parameters:
      kw["script"] = script  # lets hooks.py drop styles the video doesn't deliver (e.g. "3 things")
    props = proposal_list(H.propose(topic, **kw))
    hfile.write_text(json.dumps(props, ensure_ascii=False, indent=2), encoding="utf-8")
    return props

  used_cached = False
  if args.pick is not None and hfile.exists() and not (args.refresh or args.trends):
    proposals = proposal_list(json.loads(hfile.read_text(encoding="utf-8")))
    used_cached = True
    print(f"Using the options already in {hfile.name} (add --refresh for new ones).")
  else:
    proposals = _generate()
  if args.pick == "default" and used_cached and not any(p.get("style") == "pattern_interrupt" for p in proposals):
    print("Cached hooks.json lacks pattern_interrupt; refreshing hook proposals...")
    proposals = _generate()
  if not proposals:
    sys.exit("No hook proposals.")
  print(f"\nHooks for {spath.parent.name} (language: {lang}):")
  for k, p in enumerate(proposals, 1):
    ht = p.get("hook_text") or {}
    vo = p.get("voice") or {}
    ht = ht.get(lang, "") if isinstance(ht, dict) else ht
    vo = vo.get(lang, "") if isinstance(vo, dict) else vo
    print(f"\n [{k}] {p.get('style', '?')}  {p.get('duration', '?')} s  sfx={p.get('sfx')}")
    print(f"     text : {ht}")
    print(f"     voice: {vo}")
    if p.get("why"):
      print(f"     why  : {p['why']}")
  print(f"\nSaved: {hfile}")
  if args.pick is None:
    print(f"Apply default (pattern_interrupt): python3 shorts.py hooks {args.script} --pick")
    print(f"Or pick a specific option:         python3 shorts.py hooks {args.script} --pick N")
    return
  if args.pick == "default":
    pick_idx = next((k for k, p in enumerate(proposals, 1) if p.get("style") == "pattern_interrupt"), 1)
  elif str(args.pick).isdigit():
    pick_idx = int(args.pick)
    if not 1 <= pick_idx <= len(proposals):
      sys.exit(f"--pick must be 1..{len(proposals)}")
  else:
    pick_idx = next((k for k, p in enumerate(proposals, 1) if p.get("style") == str(args.pick)), None)
    if pick_idx is None:
      sys.exit(f"--pick must be 1..{len(proposals)}, a style name, or omitted for pattern_interrupt")
  scenes = script.get("scenes", [])
  had_hook = bool(scenes and scenes[0].get("hook"))
  H.apply(str(spath), proposals[pick_idx - 1], lang)
  if not had_hook:
    shift_scene_files(spath.parent, work, len(scenes))
  chosen_style = proposals[pick_idx - 1].get("style", "?")
  print(f"Hook [{pick_idx}] ({chosen_style}) is now scene 1 of {spath}. Next: preview, then make/build.")
  _, updated_script, _ = load_script(str(spath))
  run_derja_check(updated_script, script_path=spath, cfg=cfg, label=spath.parent.name,
                  write_report=True, block_on_errors=False)


def cmd_cover(args):
  """cover.png (1080x1920) and cover_square.png (1080x1080): hook frame + hook text, no pop."""
  cfg = load_config(required=False)
  spath, script, work = load_script(args.script)
  style_slug = resolve_video_style(cfg, script, args)
  scenes = script.get("scenes", [])
  idx = next((i for i, s in enumerate(scenes) if s.get("hook")), None)
  if idx is None:
    idx = next((i for i, s in enumerate(scenes) if s.get("anim")), 0)
    scene = scenes[idx] if scenes else {}
    text = scene.get("title") or script.get("topic", "")
    print("  ! no hook scene: using the first scene and its title (run `hooks --pick` for a better cover)")
  else:
    scene = scenes[idx]
    text = scene.get("hook_text", "")
  frame = work / ("cover_frame.png" if style_slug == "3b1b" else f"cover_frame_{style_slug}.png")
  if scene.get("anim"):
    dsl = _anim_module()
    if "preview_t" in inspect.signature(dsl.render_spec).parameters:
      render_frame(dsl, scene["anim"], frame, args.at, style=style_slug)
    else:
      cmd_animate(args)
      run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{args.at:.2f}",
           "-i", anim_clip_path(work, idx, style_slug), "-frames:v", "1", frame])
  else:
    # Library clip scenes (older videos): a frame of the clip, filled to 9:16.
    clip = match_scene(scene, library_index(ROOT / "library"), set()) if scene else None
    if clip:
      run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{scene.get('clip_start', 0) + args.at:.2f}",
           "-i", clip, "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}",
           "-frames:v", "1", "-update", "1", frame])
    if not frame.exists() or not clip:
      bg_ff = _styles_module().card_bg_for_style(style_slug)
      run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
           f"color=c={bg_ff}:s={W}x{H}", "-frames:v", "1", "-update", "1", frame])
  style = styled_captions(cfg, script, style_slug, animated=True)
  font_opt = fonts_opt()

  tall_ass = work / ("cover.ass" if style_slug == "3b1b" else f"cover_{style_slug}.ass")
  write_ass(tall_ass, [(0, 5, hook_cue_text(text, scene.get("hook_y", HOOK_TEXT_Y), pop=False),
                        "Hook")] if text else [], style, fade=False)
  tall, square = cover_paths(spath, script, style_slug)
  ass_arg = tall_ass.as_posix().replace(":", r"\:")
  run(["ffmpeg", "-y", "-loglevel", "error", "-i", frame, "-vf", f"ass='{ass_arg}'{font_opt}",
       "-frames:v", "1", "-update", "1", tall])
  # Square: the band y 290..1670 (drawing + hook text) scaled into 1080 px high, centered on a
  # blurred copy of itself so nothing is cut.
  run(["ffmpeg", "-y", "-loglevel", "error", "-i", tall, "-filter_complex",
       f"[0:v]crop={W}:1380:0:290,split[a][b];[a]scale={W}:{W},boxblur=24[bg];"
       f"[b]scale=-2:{W}[fg];[bg][fg]overlay=(W-w)/2:0", "-frames:v", "1", "-update", "1", square])
  print(f"Cover [{style_slug}]: {tall}\n       {square}")
  return tall, square


# ---------------------------------------------------------------- 7. inspiration flow helpers

def cmd_inspire(args):
  """Download + transcribe + measure reference videos, write inspire/<date>/brief.md (ideas only)."""
  tool = ROOT / "tools" / "inspire.py"
  cmd = [sys.executable, str(tool), *args.urls]
  if args.list:
    cmd += ["--list", args.list]
  if args.out:
    cmd += ["--out", args.out]
  cmd += ["--whisper-model", args.whisper_model]
  subprocess.run(cmd, check=True)


def cmd_trim(args):
  """Cut dead air out of a built video (script.json or an mp4)."""
  sys.path.insert(0, str(ROOT / "tools"))
  import trim as T
  target = Path(args.target)
  if target.suffix == ".json":
    cfg = load_config(required=False)
    spath, script, _ = load_script(target)
    style_slug = resolve_video_style(cfg, script, args)
    target = spath.parent / f"{output_stem(spath, script, style_slug)}.mp4"
    hook = any(sc.get("hook") for sc in script["scenes"])
    keep_start = args.keep_start if args.keep_start is not None else (3.0 if hook else 0.0)
  else:
    keep_start = args.keep_start or 0.0
  if not target.exists():
    sys.exit(f"{target} not found (build it first).")
  out = target if args.replace else None
  tmp = target.with_name(target.stem + "_trim.mp4")
  r = T.trim(target, tmp, args.dry_run, min_silence=args.min_silence, noise=args.noise, pad=args.pad,
             mode=args.mode, keep_start=keep_start, keep_end=args.keep_end)
  print(f"{len(r['cuts'])} cut(s), removed {r['removed_s']} s: {r['duration']} s -> {r['new_duration']} s")
  if out and tmp.exists() and not args.dry_run:
    tmp.replace(out)
    print(f"Replaced {out}")
  elif tmp.exists():
    print(f"Wrote {tmp}")


def cmd_timeline(args):
  """Export timeline.json (scene timings, voice files, word timings, texts) for Remotion / HyperFrames."""
  cfg = load_config()
  spath, script, work = load_script(args.script)
  style_slug = resolve_video_style(cfg, script, args)
  scenes, t = [], 0.0
  for i, sc in enumerate(all_scenes(cfg, script, style=style_slug)):
    voice, js, _, _ = voice_files(sc, i, work)
    if not voice.exists():
      sys.exit(f"Scene {i + 1} has no voice yet: run `voice` (or `make`) first.")
    d = duration(voice) + sc.get("pad", 0.15)
    if sc.get("hook"):
      d = max(d, float(sc.get("duration", HOOK_DEFAULT_DURATION)))
    words = json.loads(js.read_text()) if js.exists() else []
    clip = anim_clip_path(work, i, style_slug) if sc.get("anim") else None
    scenes.append({"index": i, "start": round(t, 3), "end": round(t + d, 3),
                   "kind": "outro" if sc.get("_outro") else ("hook" if sc.get("hook") else "scene"),
                   "voice_text": spoken_text(sc.get("voice", "")), "voice_wav": str(voice),
                   "words": [{"w": w, "start": round(t + s, 3), "end": round(t + e, 3)} for w, s, e in words],
                   "title": sc.get("title"), "hook_text": sc.get("hook_text"), "card": sc.get("card"),
                   "clip": str(clip) if clip and clip.exists() else sc.get("clip"),
                   "anim": sc.get("anim"), "sfx": sc.get("sfx")})
    t += d
  tl = {"name": script.get("name"), "style": style_slug, "width": W, "height": H, "fps": FPS, "duration": round(t, 3),
        "language": cfg.get("language", "derja"), "voice_full": str(work / "voice_full.wav"),
        "font_dir": str(ROOT / "fonts"), "caption_style": cfg.get("captions", {}), "scenes": scenes}
  out = spath.parent / ("timeline.json" if style_slug == "3b1b" else f"timeline_{style_slug}.json")
  out.write_text(json.dumps(tl, ensure_ascii=False, indent=1), encoding="utf-8")
  print(f"Timeline [{style_slug}]: {out}  ({len(scenes)} scenes, {t:.1f} s)")


def _carousel_module():
  """Loads tools/carousel.py for swipeable 9:16 photo carousel generation."""
  sys.path.insert(0, str(ROOT / "tools"))
  try:
    import carousel
  except ImportError as e:
    sys.exit(f"Carousel module tools/carousel.py unavailable: {e}")
  return carousel


def resolve_output_format(cfg, script, args=None):
  """Resolve output format ('video' or 'frames'): CLI --format > script.json > config.json > 'video'."""
  raw = (getattr(args, "format", None)
         or (script or {}).get("output_format")
         or (cfg or {}).get("output_format")
         or "video")
  fmt = str(raw).strip().lower()
  if fmt not in ("video", "frames"):
    sys.exit(f'output_format must be "video" or "frames" (got "{fmt}").')
  return fmt


def _cover_styles_module():
  """Loads tools/cover_styles.py if present."""
  p = ROOT / "tools" / "cover_styles.py"
  if not p.exists():
    return None
  sys.path.insert(0, str(ROOT / "tools"))
  import cover_styles
  return cover_styles


def resolve_frames_style(cfg, script, args=None):
  """Resolve carousel style: CLI --style > script 'style' > config frames.default_style > 'bold-meme'.

  Accepts both the 4 preferred non-technical carousel styles (bold-meme, chalk-cafe,
  soft-pastel-card, photo-overlay) and all anim_styles (3b1b + 10 MotionForge styles).
  """
  fcfg = (cfg or {}).get("frames") or {}
  raw = (getattr(args, "style", None)
         or (script or {}).get("style")
         or fcfg.get("default_style")
         or (cfg or {}).get("style")
         or "bold-meme")
  cs = _cover_styles_module()
  if cs is not None and hasattr(cs, "resolve_cover_style"):
    try:
      return cs.resolve_cover_style(raw)
    except ValueError:
      pass
  elif str(raw).strip().lower() in ("bold-meme", "chalk-cafe", "soft-pastel-card", "photo-overlay"):
    return str(raw).strip().lower()
  try:
    return _styles_module().resolve_style(raw)
  except ValueError as e:
    sys.exit(str(e))


def frames_dir(spath, style_slug="3b1b"):
  """Per-style directory where carousel slide_01.jpg..slide_0N.jpg are stored."""
  base = Path(spath).resolve().parent / "frames"
  return base if style_slug == "3b1b" else (base / style_slug)


def cmd_frames(args):
  """Render swipeable 9:16 JPEG photo carousel slides (zero TTS credits)."""
  cfg = load_config(required=False)
  spath, script, _ = load_script(args.script)
  if not getattr(args, "skip_derja", False) and not getattr(args, "_derja_checked", False):
    run_derja_check(script, script_path=spath, cfg=cfg, label=spath.parent.name,
                    write_report=True, block_on_errors=True)
  style_slug = resolve_frames_style(cfg, script, args)
  fcfg = {**_default_frames_cfg(), **(cfg.get("frames") or {}), **(script.get("frames") or {})}
  count = int(args.slides) if getattr(args, "slides", None) is not None else int(fcfg.get("count", 4))
  include_outro = bool(getattr(args, "include_outro", False) or fcfg.get("include_outro", False))
  quality = int(fcfg.get("quality", 92))
  swipe_cta = str(fcfg.get("swipe_cta", "اسحب لليمين"))

  photo_dir = getattr(args, "photo_dir", None)
  if not photo_dir:
    default_photos = spath.parent / "photos"
    if default_photos.is_dir():
      photo_dir = default_photos

  C = _carousel_module()
  kw = dict(
      style=style_slug,
      count=count,
      include_outro=include_outro,
      quality=quality,
      swipe_cta=swipe_cta,
      cfg=cfg,
  )
  try:
    params = inspect.signature(C.build_carousel).parameters
  except (TypeError, ValueError):
    params = {}
  if photo_dir is not None and ("photo_dir" in params or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())):
    kw["photo_dir"] = photo_dir
  res = C.build_carousel(spath, **kw)
  print(f"Frames [{res.get('style', style_slug)}]: {res.get('count', len(res.get('slides', [])))} slide(s) -> {res['dir']}")
  if res.get("preview"):
    print(f"Preview: {res['preview']}")
  out_root = getattr(args, "out", None)
  if out_root:
    stem = output_stem(spath, script, style_slug)
    dest = Path(out_root) / f"{stem}_frames"
    dest.mkdir(parents=True, exist_ok=True)
    for stale in dest.glob("slide_*.jpg"):
      stale.unlink(missing_ok=True)
    for slide in res.get("slides", []):
      shutil.copy2(slide, dest / Path(slide).name)
    if res.get("preview") and Path(res["preview"]).exists():
      shutil.copy2(res["preview"], dest / "frames_preview.png")
    if res.get("manifest") and Path(res["manifest"]).exists():
      shutil.copy2(res["manifest"], dest / "manifest.json")
    print(f"Copied carousel slides -> {dest}")
  return res


# ---------------------------------------------------------------- 6. TikTok (Content Posting API v2)
# Flow (video): refresh token -> (direct: creator_info) -> init -> PUT file -> poll status.
# Flow (photos): refresh token -> optional photo_upload_cmd -> content/init (PULL_FROM_URL) -> poll status.
# mode "inbox" (default): draft in TikTok app inbox (video: inbox/video/init, photos: post_mode=MEDIA_UPLOAD).
# mode "direct": posts straight to profile (unaudited TikTok apps can only post SELF_ONLY).

TT_API = "https://open.tiktokapis.com/v2"
TT_TOKEN_CACHE = Path(os.environ.get("TIKTOK_TOKEN_CACHE",
                                     Path.home() / ".config" / "electrician_shorts" / "tiktok_token.json"))
TT_PHOTO_EXT = {".jpg", ".jpeg", ".webp"}


def _tt_json(method, path, token, body=None):
  raw = http(method, f"{TT_API}{path}", {"Authorization": f"Bearer {token}",
                                         "Content-Type": "application/json; charset=UTF-8"},
             json.dumps(body or {}).encode())
  resp = json.loads(raw)
  err = resp.get("error", {})
  if err.get("code") not in (None, "ok"):
    sys.exit(f"TikTok {path}: {err.get('code')} {err.get('message')} (log_id {err.get('log_id')})")
  return resp.get("data", {})


def _tt_token_request(form):
  raw = http("POST", f"{TT_API}/oauth/token/", {"Content-Type": "application/x-www-form-urlencoded"},
             urllib.parse.urlencode(form).encode())
  resp = json.loads(raw)
  if "access_token" not in resp:
    sys.exit(f"TikTok token error: {resp.get('error')} {resp.get('error_description')}")
  TT_TOKEN_CACHE.parent.mkdir(parents=True, exist_ok=True)
  TT_TOKEN_CACHE.write_text(json.dumps(resp))
  os.chmod(TT_TOKEN_CACHE, 0o600)
  return resp


def tiktok_token(cfg):
  """Access token: cached refresh token (TikTok rotates it) > TIKTOK_REFRESH_TOKEN > TIKTOK_ACCESS_TOKEN."""
  tk = cfg["tiktok"]
  refresh = tk.get("refresh_token")
  if TT_TOKEN_CACHE.exists():
    refresh = json.loads(TT_TOKEN_CACHE.read_text()).get("refresh_token") or refresh
  if refresh and tk.get("client_key") and tk.get("client_secret"):
    return _tt_token_request({"client_key": tk["client_key"], "client_secret": tk["client_secret"],
                              "grant_type": "refresh_token", "refresh_token": refresh})["access_token"]
  if tk.get("access_token"):
    return tk["access_token"]
  sys.exit("No TikTok credentials. Set tiktok.client_key, client_secret, and refresh_token (or access_token) "
           "in config.json or ~/.config/electrician_shorts/secrets.env "
           "(run `python3 shorts.py tiktok-auth` once to authorize).")


def _tiktok_scopes(cfg, override=None):
  if override:
    scopes = [s.strip() for s in str(override).split(",") if s.strip()]
  else:
    raw = (cfg.get("tiktok") or {}).get("scopes") or ["user.info.basic", "video.upload", "video.publish"]
    scopes = [s.strip() for s in (raw.split(",") if isinstance(raw, str) else raw) if str(s).strip()]
  return scopes or ["user.info.basic", "video.upload"]


def cmd_tiktok_auth(args):
  """One-time login: prints the authorize URL with configured scopes, then exchanges the code you paste back."""
  cfg = load_config(required=False)
  tk = cfg.get("tiktok", {}) or {}
  key = tk.get("client_key", "")
  secret = tk.get("client_secret", "")
  redirect = tk.get("redirect_uri", "")
  scopes = _tiktok_scopes(cfg, getattr(args, "scopes", None))
  if not (key and secret and redirect):
    sys.exit("Set tiktok.client_key, tiktok.client_secret, and tiktok.redirect_uri in config.json "
             "(or TIKTOK_CLIENT_KEY, TIKTOK_CLIENT_SECRET, TIKTOK_REDIRECT_URI in secrets.env) first.")
  if not args.code:
    scope_str = ",".join(scopes)
    q = urllib.parse.urlencode({"client_key": key, "response_type": "code", "redirect_uri": redirect,
                                "scope": scope_str, "state": "shorts"})
    print("TikTok OAuth permissions requested:", scope_str)
    print("  - Draft mode (video inbox / photo MEDIA_UPLOAD) needs: user.info.basic, video.upload")
    print("  - Direct post additionally needs: video.publish (unaudited apps are limited to SELF_ONLY)")
    print("  - Photo carousels also require tiktok.photo_base_url on a TikTok-verified URL prefix\n")
    print("1) Open this URL, log in with the page's TikTok account and allow access:\n")
    print(f"   https://www.tiktok.com/v2/auth/authorize/?{q}\n")
    print("2) You get redirected to your redirect URI. Copy the `code=` value from the address bar and run:")
    print("   python3 shorts.py tiktok-auth --code '<code>'")
    return
  code = urllib.parse.unquote(args.code)
  resp = _tt_token_request({"client_key": key, "client_secret": secret, "code": code,
                            "grant_type": "authorization_code", "redirect_uri": redirect})
  print(f"OK. Tokens cached in {TT_TOKEN_CACHE} (chmod 600).")
  print("Put the refresh_token in ~/.config/electrician_shorts/secrets.env as TIKTOK_REFRESH_TOKEN "
        "(or config.json tiktok.refresh_token; valid ~1 year, cache keeps it rotated).")
  print("   " + resp.get("refresh_token", "?")[:6] + "…  (full value is in the cache file)")


def _tiktok_caption(script):
  caption = script.get("tiktok_caption") or script.get("caption", "")
  tags = script.get("tiktok_hashtags") or script.get("hashtags") or []
  if tags:
    caption = (caption + "\n\n" + " ".join(tags)).strip()
  return caption


def _find_carousel_slides(fdir):
  """Find slide_* images in a carousel directory; returns (valid_slides, invalid_pngs)."""
  if not fdir.exists():
    return [], []
  valid = sorted(p for p in fdir.glob("slide_*") if p.is_file() and p.suffix.lower() in TT_PHOTO_EXT)
  bad_png = sorted(p for p in fdir.glob("slide_*.png") if p.is_file())
  return valid, bad_png


def _resolve_tiktok_media(cfg, script, spath, style_slug, args):
  tk = cfg.get("tiktok", {}) or {}
  req = str(getattr(args, "media", None) or tk.get("media_type", "auto") or "auto").strip().lower()
  if req in ("video", "photos"):
    return req
  if req != "auto":
    sys.exit(f'TikTok media_type must be "auto", "video", or "photos" (got "{req}").')
  stem = output_stem(spath, script, style_slug)
  mp4 = spath.parent / f"{stem}.mp4"
  slides, _ = _find_carousel_slides(frames_dir(spath, style_slug))
  fmt = resolve_output_format(cfg, script, args)
  if fmt == "frames" and slides:
    return "photos"
  if mp4.exists():
    return "video"
  if slides:
    return "photos"
  return "photos" if fmt == "frames" else "video"


def _build_photo_urls(base_url, slides, slug, style_slug, stem):
  base = str(base_url or "").strip().rstrip("/")
  if not base:
    return []
  if any(tok in base for tok in ("{slug}", "{stem}", "{style}")):
    prefix = base.format(slug=slug, stem=stem, style=style_slug).rstrip("/")
  else:
    prefix = f"{base}/{stem}"
  return [f"{prefix}/{urllib.parse.quote(p.name)}" for p in slides]


def _poll_tiktok_status(token, pub_id):
  status = "?"
  for _ in range(40):
    st = _tt_json("POST", "/post/publish/status/fetch/", token, {"publish_id": pub_id})
    status = st.get("status", "?")
    if status in ("PUBLISH_COMPLETE", "SEND_TO_USER_INBOX", "FAILED"):
      if status == "FAILED":
        sys.exit(f"TikTok processing failed: {st.get('fail_reason')}")
      break
    time.sleep(3)
  return status


def cmd_tiktok(args):
  """Push built video or swipeable photo carousel to TikTok (inbox draft by default)."""
  cfg = load_config()
  spath, script, _ = load_script(args.script)
  tk = cfg["tiktok"]
  req_media = str(getattr(args, "media", None) or tk.get("media_type", "auto") or "auto").strip().lower()
  fmt_hint = resolve_output_format(cfg, script, args)
  raw_style = getattr(args, "style", None) or (script or {}).get("style") or ""
  cs = _cover_styles_module()
  is_cover_only = False
  if raw_style and cs is not None and hasattr(cs, "resolve_cover_style"):
    try:
      cs.resolve_cover_style(raw_style)
      is_cover_only = True
    except ValueError:
      is_cover_only = False
  if req_media == "photos" or is_cover_only or (req_media == "auto" and fmt_hint == "frames"):
    style_slug = resolve_frames_style(cfg, script, args)
  else:
    style_slug = resolve_video_style(cfg, script, args)
  stem = output_stem(spath, script, style_slug)
  slug = script.get("name", spath.parent.name)
  mode = str(getattr(args, "mode", None) or tk.get("mode", "inbox") or "inbox").strip().lower()
  if mode not in ("inbox", "direct"):
    sys.exit(f'TikTok mode must be "inbox" or "direct" (got "{mode}").')
  dry_run = bool(getattr(args, "dry_run", False))
  media = _resolve_tiktok_media(cfg, script, spath, style_slug, args)
  caption_full = _tiktok_caption(script)

  if media == "photos":
    fdir = frames_dir(spath, style_slug)
    slides, bad_png = _find_carousel_slides(fdir)
    if bad_png and not slides:
      sys.exit(f"TikTok Photo Mode requires JPEG or WEBP slides (not PNG): found {len(bad_png)} PNG(s) in {fdir}. "
               f"Re-run `python3 shorts.py frames {args.script}` to render JPEG slides.")
    if not (2 <= len(slides) <= 35):
      sys.exit(f"TikTok Photo Mode requires 2..35 JPEG/WEBP slides in {fdir} (found {len(slides)}). "
               f"Run `python3 shorts.py frames {args.script}` first.")
    state_file = spath.parent / "tiktok_photos.json"
    if state_file.exists() and not args.force and not dry_run:
      print(f"Already sent photo carousel to TikTok ({state_file}). Use --force to send again.")
      return

    photo_base_url = str(tk.get("photo_base_url", "")).strip()
    if not photo_base_url:
      sys.exit(
          "TikTok Photo Mode (Content Posting API v2) requires PULL_FROM_URL on a verified domain.\n"
          "Set `tiktok.photo_base_url` in config.json (or TIKTOK_PHOTO_BASE_URL in env), e.g.:\n"
          '  "photo_base_url": "https://media.yourdomain.com/shorts"\n'
          "Optionally set `tiktok.photo_upload_cmd` to sync slides before pushing, e.g.:\n"
          '  "photo_upload_cmd": "rclone copy {dir} r2:my-bucket/shorts/{stem}"\n'
          "Verify that URL prefix in TikTok Developer Portal > Content Posting API > URL properties."
      )
    upload_cmd_tpl = str(tk.get("photo_upload_cmd", "")).strip()
    upload_cmd = upload_cmd_tpl.format(dir=str(fdir), slug=slug, style=style_slug, stem=stem) if upload_cmd_tpl else ""
    photo_urls = _build_photo_urls(photo_base_url, slides, slug, style_slug, stem)
    cover_idx = int(tk.get("photo_cover_index", 0))
    if not (0 <= cover_idx < len(slides)):
      cover_idx = 0
    auto_add_music = bool(tk.get("auto_add_music", True))
    post_mode = "DIRECT_POST" if mode == "direct" else "MEDIA_UPLOAD"
    photo_title = (script.get("topic") or slug).strip()[:90]
    photo_desc = caption_full[:4000]
    post_info = {
        "title": photo_title,
        "description": photo_desc,
        "auto_add_music": auto_add_music,
    }
    if mode == "direct":
      privacy = getattr(args, "privacy", None) or tk.get("privacy", "PUBLIC_TO_EVERYONE")
      post_info["privacy_level"] = privacy
      post_info["disable_comment"] = False
    endpoint = "/post/publish/content/init/"
    body = {
        "post_info": post_info,
        "source_info": {
            "source": "PULL_FROM_URL",
            "photo_cover_index": cover_idx,
            "photo_images": photo_urls,
        },
        "post_mode": post_mode,
        "media_type": "PHOTO",
    }
    if dry_run:
      print(f"[DRY-RUN] TikTok Photo Mode ({mode} / {post_mode})")
      print(f"Endpoint: POST {TT_API}{endpoint}")
      print(f"Slides ({len(slides)}): {[p.name for p in slides]}")
      if upload_cmd:
        print(f"Upload cmd (skipped in dry-run): {upload_cmd}")
      print("Payload:\n" + json.dumps(body, indent=2, ensure_ascii=False))
      return
    if upload_cmd:
      print(f"Uploading {len(slides)} photo slide(s) via photo_upload_cmd...")
      subprocess.run(upload_cmd, shell=True, check=True)
    token = tiktok_token(cfg)
    if mode == "direct":
      info = _tt_json("POST", "/post/publish/creator_info/query/", token)
      allowed = info.get("privacy_level_options", [])
      if body["post_info"]["privacy_level"] not in allowed:
        print(f"! privacy {body['post_info']['privacy_level']} not allowed for this account/app {allowed}; using SELF_ONLY")
        body["post_info"]["privacy_level"] = "SELF_ONLY"
    data = _tt_json("POST", endpoint, token, body)
    pub_id = data["publish_id"]
    print(f"TikTok Photo Mode publish_id {pub_id} ({len(slides)} slides, {post_mode})")
    status = _poll_tiktok_status(token, pub_id)
    state_file.write_text(json.dumps({
        "publish_id": pub_id,
        "mode": mode,
        "post_mode": post_mode,
        "media_type": "PHOTO",
        "style": style_slug,
        "slides": [p.name for p in slides],
        "photo_images": photo_urls,
        "status": status,
        "at": time.strftime("%Y-%m-%d %H:%M"),
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"TikTok Photos: {status}" + ("  -> open the TikTok app inbox to post your carousel draft" if mode == "inbox" else ""))
    return

  # Video mode (default)
  video = spath.parent / f"{stem}.mp4"
  if not video.exists():
    sys.exit(f"{video} not built yet. Run make/build first.")
  state_file = spath.parent / "tiktok.json"
  if state_file.exists() and not args.force and not dry_run:
    print(f"Already sent to TikTok ({state_file}). Use --force to send again.")
    return
  caption = caption_full[:2200]
  size = video.stat().st_size
  chunk = size if size <= 64 * 1024 * 1024 else 32 * 1024 * 1024
  count = max(1, size // chunk)
  source = {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": chunk, "total_chunk_count": count}
  if mode == "direct":
    privacy = getattr(args, "privacy", None) or tk.get("privacy", "PUBLIC_TO_EVERYONE")
    endpoint = "/post/publish/video/init/"
    body = {"post_info": {"title": caption, "privacy_level": privacy, "disable_duet": False,
                          "disable_comment": False, "disable_stitch": False},
            "source_info": source}
  else:
    endpoint = "/post/publish/inbox/video/init/"
    body = {"source_info": source}

  if dry_run:
    print(f"[DRY-RUN] TikTok Video Mode ({mode})")
    print(f"Endpoint: POST {TT_API}{endpoint}")
    print(f"Video: {video} ({size / 1e6:.2f} MB, {count} chunk(s))")
    print("Payload:\n" + json.dumps(body, indent=2, ensure_ascii=False))
    return

  token = tiktok_token(cfg)
  if mode == "direct":
    info = _tt_json("POST", "/post/publish/creator_info/query/", token)
    allowed = info.get("privacy_level_options", [])
    if body["post_info"]["privacy_level"] not in allowed:
      print(f"! privacy {body['post_info']['privacy_level']} not allowed for this account/app {allowed}; using SELF_ONLY")
      body["post_info"]["privacy_level"] = "SELF_ONLY"
  data = _tt_json("POST", endpoint, token, body)
  pub_id, url = data["publish_id"], data["upload_url"]
  print(f"publish_id {pub_id}, uploading {size / 1e6:.1f} MB in {count} chunk(s)")
  with open(video, "rb") as f:
    for i in range(count):
      start = i * chunk
      end = size - 1 if i == count - 1 else start + chunk - 1
      f.seek(start)
      part = f.read(end - start + 1)
      http("PUT", url, {"Content-Type": "video/mp4", "Content-Length": str(len(part)),
                        "Content-Range": f"bytes {start}-{end}/{size}"}, part)
  status = _poll_tiktok_status(token, pub_id)
  state_file.write_text(json.dumps({
      "publish_id": pub_id,
      "mode": mode,
      "media_type": "VIDEO",
      "style": style_slug,
      "video": video.name,
      "status": status,
      "at": time.strftime("%Y-%m-%d %H:%M"),
  }, indent=2, ensure_ascii=False), encoding="utf-8")
  print(f"TikTok: {status}" + ("  -> open the TikTok app inbox to post it" if mode == "inbox" else ""))

# ---------------------------------------------------------------- main

def cmd_voicetest(args):
  """Same Tunisian test sentence with several voices/models, to compare accents."""
  cfg = load_config()
  if not cfg["elevenlabs_api_key"]:
    sys.exit("Set ELEVENLABS_API_KEY first.")
  text = args.text or ("شنوّة أحوالك؟ اليوم باش نحكيولك على حاجة برشا مهمّة في الدار: "
                       "الديجونكتور. توّا نفسّرلك علاش يطيّح الضو، و كيفاش تعرف وين المشكل.")
  out = ROOT / "voice_tests"
  out.mkdir(exist_ok=True)
  models = args.models or [cfg["voice"].get("model_id", "eleven_multilingual_v2")]
  for vid in args.voice_ids:
    for m in models:
      c = dict(cfg, voice=dict(cfg["voice"], voice_id=vid, model_id=m))
      f = out / f"{vid}_{m}.mp3"
      print(f"{vid} / {m} ...")
      try:
        tts_elevenlabs(c, text, f)
      except SystemExit as e:
        print("   failed:", e)
        continue
      print("   ->", f)
  print(f"\nListen to the files in {out} and keep the best voice_id (and model) in config.json.")


def _should_auto_push_tiktok(cfg, args):
  if getattr(args, "no_tiktok", False) or _is_fake(args):
    return False
  if getattr(args, "tiktok", False):
    return True
  return bool(((cfg or {}).get("tiktok") or {}).get("auto_push", False))


def cmd_make(args):
  cfg = load_config(required=False)
  spath, script, _ = load_script(args.script)
  fmt = resolve_output_format(cfg, script, args)
  if not getattr(args, "skip_derja", False):
    run_derja_check(script, script_path=spath, cfg=cfg, label=spath.parent.name,
                    write_report=True, block_on_errors=True)
  args._derja_checked = True
  if fmt == "frames":
    cmd_frames(args)
  else:
    cmd_animate(args)
    cmd_voice(args)
    if cmd_plan(args):
      sys.exit("Stopping: fill the missing clips, then run `build`.")
    cmd_build(args)
    cfg = load_config(required=False)
    spath, script, _ = load_script(args.script)
    style_slug = resolve_video_style(cfg, script, args)
    if any(s.get("hook") for s in script.get("scenes", [])):
      try:
        args.at = getattr(args, "at", 1.0)
        tall, square = cmd_cover(args)
      except (subprocess.CalledProcessError, OSError) as e:
        print(f"  ! cover failed ({e}); the video itself is fine")
      else:
        if getattr(args, "out", None):
          stem = output_stem(spath, script, style_slug)
          shutil.copy2(tall, Path(args.out) / f"{stem}_cover.png")
          shutil.copy2(square, Path(args.out) / f"{stem}_cover_square.png")
  if _should_auto_push_tiktok(cfg, args):
    tk = (cfg or {}).get("tiktok") or {}
    tt_args = argparse.Namespace(
        script=args.script,
        media="photos" if fmt == "frames" else "video",
        style=getattr(args, "style", None),
        mode=tk.get("mode", "inbox") or "inbox",
        privacy=None,
        dry_run=bool(getattr(args, "tiktok_dry_run", False)),
        force=False,
    )
    cmd_tiktok(tt_args)


def cmd_batch(args):
  """`make` for several videos in a row; keeps going if one fails."""
  ok, failed = [], []
  for s in args.scripts:
    print(f"\n===== {s} =====")
    args.script = s
    args._derja_checked = False
    try:
      cmd_make(args)
      ok.append(s)
    except SystemExit as e:
      print(f"!! {s} stopped: {e}")
      failed.append(s)
  print(f"\nDone: {len(ok)} item(s). Failed: {len(failed)}")
  for s in failed:
    print("  ", s)
  if failed:
    sys.exit(1)


def main():
  for tool in ("ffmpeg", "ffprobe"):
    if not shutil.which(tool):
      sys.exit(f"{tool} not found on PATH.")
  ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
  sub = ap.add_subparsers(dest="cmd", required=True)
  for name, fn in [("voice", cmd_voice), ("plan", cmd_plan), ("fetch", cmd_fetch),
                   ("build", cmd_build), ("upload", cmd_upload), ("make", cmd_make),
                   ("animate", cmd_animate), ("preview", cmd_preview)]:
    p = sub.add_parser(name)
    p.add_argument("script")
    p.set_defaults(fn=fn)
    if name in ("voice", "make"):
      p.add_argument("--fake", action="store_true", help="offline placeholder voice")
      p.add_argument("--force", action="store_true", help="redo existing voice files")
      p.add_argument("--tts", choices=["elevenlabs", "google"], help="TTS provider (overrides config.json tts.order)")
      p.add_argument("--skip-derja", action="store_true", help="bypass the mandatory Tunisian Derja lint gate")
    if name == "make":
      p.add_argument("--format", choices=["video", "frames"], help="output format (default: config.json output_format)")
      p.add_argument("--slides", type=int, help="number of carousel slides when --format frames (default: 4)")
      p.add_argument("--include-outro", action="store_true", help="append outro_bg.jpg contact slide in frames mode")
      p.add_argument("--tiktok", action="store_true", help="push to TikTok in draft mode at end of pipeline")
      p.add_argument("--no-tiktok", action="store_true", help="disable TikTok auto-push even if tiktok.auto_push=true")
      p.add_argument("--tiktok-dry-run", action="store_true", help="dry-run the end-of-pipeline TikTok push")
    if name in ("voice", "animate"):
      p.add_argument("--scenes", help="0-based scene indices to process only (e.g. 0, 0,2, 1-3, or outro)")
    if name in ("make", "build"):
      p.add_argument("--out", help="also copy the final mp4 (or frames folder) into this folder")
    if name in ("animate", "preview", "plan", "build", "make"):
      p.add_argument("--style", help="visual style slug or alias (e.g. 3b1b, swiss-poster, blueprint-schematic)")
    if name == "fetch":
      p.add_argument("-n", type=int, default=3, help="candidates per scene")
      p.add_argument("--max-len", type=int, default=90, help="max source length (s)")
    if name == "upload":
      p.add_argument("--publish", action="store_true", help="publish now instead of draft")
  p = sub.add_parser("frames", help="render swipeable 9:16 JPEG photo carousel slides (zero TTS credits)")
  p.add_argument("script")
  p.add_argument("--style", help="carousel style (bold-meme, chalk-cafe, soft-pastel-card, photo-overlay, or anim styles)")
  p.add_argument("--slides", type=int, help="number of slides (default: config.json frames.count or 4)")
  p.add_argument("--include-outro", action="store_true", help="include outro_bg.jpg contact slide as final frame")
  p.add_argument("--photo-dir", help="optional folder of slide_01..0N photos (auto-detected from <video>/photos/ if present)")
  p.add_argument("--out", help="also copy slide_*.jpg + frames_preview.png into <out>/<stem>_frames/")
  p.add_argument("--skip-derja", action="store_true", help="bypass the mandatory Tunisian Derja lint gate")
  p.set_defaults(fn=cmd_frames)
  p = sub.add_parser("batch", help="make several videos/carousels: batch videos/*_3b1b/script.json")
  p.add_argument("scripts", nargs="+")
  p.add_argument("--format", choices=["video", "frames"], help="output format (default: config.json output_format)")
  p.add_argument("--slides", type=int, help="number of carousel slides when --format frames")
  p.add_argument("--include-outro", action="store_true", help="append outro slide in frames mode")
  p.add_argument("--tiktok", action="store_true", help="push each built item to TikTok draft mode")
  p.add_argument("--no-tiktok", action="store_true", help="disable TikTok auto-push even if tiktok.auto_push=true")
  p.add_argument("--tiktok-dry-run", action="store_true", help="dry-run the TikTok push")
  p.add_argument("--fake", action="store_true")
  p.add_argument("--force", action="store_true")
  p.add_argument("--tts", choices=["elevenlabs", "google"], help="TTS provider (overrides config.json tts.order)")
  p.add_argument("--skip-derja", action="store_true", help="bypass the mandatory Tunisian Derja lint gate")
  p.add_argument("--style", help="visual style slug or alias (overrides script/config)")
  p.add_argument("--out", help="also copy every final mp4 (or frames folder) into this folder (e.g. output/2026-12-02)")
  p.set_defaults(fn=cmd_batch)
  p = sub.add_parser("voicetest", help="compare voices: voicetest ID1 ID2 --models eleven_multilingual_v2 eleven_v3")
  p.add_argument("voice_ids", nargs="+")
  p.add_argument("--models", nargs="*")
  p.add_argument("--text")
  p.set_defaults(fn=cmd_voicetest)
  p = sub.add_parser("trends", help="trending electrical shorts -> trends/<date>.json (needs internet)")
  p.add_argument("--out", help="default: trends/<today>.json")
  p.add_argument("--sources", help="comma list, default: youtube,tiktok")
  p.add_argument("--limit", type=int, default=30)
  p.add_argument("--timeout", type=int, default=600, help="give up after this many seconds")
  p.set_defaults(fn=cmd_trends)
  p = sub.add_parser("check", help="cross-check Tunisian Derja, STEG rule, outro, and hook openers")
  p.add_argument("script")
  p.add_argument("--fix", action="store_true", help="apply deterministic Tunisian Derja auto-fixes in place")
  p.add_argument("--strict", action="store_true", help="exit non-zero on any warning or error")
  p.add_argument("--report", action="store_true", help="write derja_report.md next to script.json")
  p.set_defaults(fn=cmd_check)
  p = sub.add_parser("hooks", help="propose attention hooks; --pick [N] applies pattern_interrupt (default) or option N")
  p.add_argument("script")
  p.add_argument("--trends", help="trends JSON (default: newest trends/*.json, if any)")
  p.add_argument("--pick", nargs="?", const="default", default=None,
                 help="1-based option to insert as scene 1 (omit number to auto-pick pattern_interrupt)")
  p.add_argument("--n", type=int, default=3, help="number of options")
  p.add_argument("--language", choices=LANGUAGES, help='default: config.json "language"')
  p.add_argument("--refresh", action="store_true", help="new options even if hooks.json exists")
  p.set_defaults(fn=cmd_hooks)
  p = sub.add_parser("inspire", help="analyze reference videos (yt-dlp + whisper + ffmpeg) -> brief.md")
  p.add_argument("urls", nargs="*")
  p.add_argument("--list", help="txt file with one URL/path per line")
  p.add_argument("--out")
  p.add_argument("--whisper-model", default="small")
  p.set_defaults(fn=cmd_inspire)
  p = sub.add_parser("trim", help="cut dead air from a built video (script.json or mp4)")
  p.add_argument("target")
  p.add_argument("--style", help="visual style slug when target is a script.json")
  p.add_argument("--replace", action="store_true", help="overwrite the video instead of writing *_trim.mp4")
  p.add_argument("--min-silence", type=float, default=0.45)
  p.add_argument("--noise", default="-38dB")
  p.add_argument("--pad", type=float, default=0.12)
  p.add_argument("--mode", choices=["silence", "both"], default="silence")
  p.add_argument("--keep-start", type=float, help="never cut the first N s (default 3 if the video has a hook)")
  p.add_argument("--keep-end", type=float, default=0.0)
  p.add_argument("--dry-run", action="store_true")
  p.set_defaults(fn=cmd_trim)
  p = sub.add_parser("timeline", help="export timeline.json for Remotion / HyperFrames renders")
  p.add_argument("script")
  p.add_argument("--style", help="visual style slug or alias")
  p.set_defaults(fn=cmd_timeline)
  p = sub.add_parser("tiktok", help="send built video or photo carousel to TikTok (inbox draft by default)")
  p.add_argument("script")
  p.add_argument("--media", choices=["auto", "video", "photos"], help="media type (default: config.json tiktok.media_type or auto)")
  p.add_argument("--style", help="visual style slug or alias (to select styled mp4 or frames/<style>/)")
  p.add_argument("--mode", choices=["inbox", "direct"], help="inbox = draft mode (default), direct = publish")
  p.add_argument("--privacy", help="direct mode: PUBLIC_TO_EVERYONE | MUTUAL_FOLLOW_FRIENDS | SELF_ONLY")
  p.add_argument("--dry-run", action="store_true", help="print exact endpoint + JSON payload without sending")
  p.add_argument("--force", action="store_true", help="send again even if tiktok.json / tiktok_photos.json exists")
  p.set_defaults(fn=cmd_tiktok)
  p = sub.add_parser("tiktok-auth", help="one-time TikTok OAuth login using config.json tiktok.scopes")
  p.add_argument("--code")
  p.add_argument("--scopes", help="comma-separated OAuth scopes override (e.g. user.info.basic,video.upload)")
  p.set_defaults(fn=cmd_tiktok_auth)
  p = sub.add_parser("cover", help="cover.png + cover_square.png from the hook scene")
  p.add_argument("script")
  p.add_argument("--at", type=float, default=1.0, help="animation time of the frame (s)")
  p.add_argument("--style", help="visual style slug or alias")
  p.set_defaults(fn=cmd_cover)
  args = ap.parse_args()
  args.fn(args)


if __name__ == "__main__":
  main()

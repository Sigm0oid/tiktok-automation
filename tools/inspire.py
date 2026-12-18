#!/usr/bin/env python3
"""Inspiration from reference videos: download, transcribe, measure, and write a brief.

The brief tells you (or the agent) WHAT works in the reference videos: hook type and length,
pacing (shot length, cuts per minute), speech rate, silence, structure, so a NEW original video
can borrow the ideas. Never reuse their footage, voice or exact words: transcripts stay local and
the brief only keeps short excerpts for analysis.

Usage:
  python3 tools/inspire.py URL [URL ...] [--list videos.txt] [--out inspire/<date>] [--whisper-model small]
  (URLs: YouTube / TikTok / Instagram / Facebook, anything yt-dlp supports, or local video files.)

Outputs in --out:
  <id>/video.mp4, <id>/info.json, <id>/transcript.json, <id>/contact.png (6 frames), <id>/analysis.json
  brief.json   machine-readable summary for the agent
  brief.md     human-readable brief

Tools (each optional, falls back gracefully):
  yt-dlp            download + subtitles
  faster-whisper    transcription with word timings (pip install faster-whisper), else
  openai-whisper    the `whisper` CLI (pip install openai-whisper), else
  subtitles         the platform's auto-subs downloaded by yt-dlp, else no transcript
  ffmpeg/ffprobe    scene cuts, silences, frozen frames, contact sheet
"""

import argparse
import datetime as dt
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

try:  # reuse the hook-pattern rules from the trends collector
  import trends as _trends
  HOOK_RULES = _trends.HOOK_RULES
except Exception:  # pragma: no cover
  HOOK_RULES = []


def sh(cmd, timeout=600):
  r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, timeout=timeout)
  return r.returncode, r.stdout, r.stderr


def log(*a):
  print(*a, file=sys.stderr, flush=True)


# ---------------------------------------------------------------- inputs

def read_inputs(urls, list_file):
  items = list(urls or [])
  if list_file:
    for line in Path(list_file).read_text(encoding="utf-8").splitlines():
      line = line.strip()
      if line and not line.startswith("#"):
        items.append(line)
  seen, out = set(), []
  for i in items:
    if i not in seen:
      seen.add(i)
      out.append(i)
  return out


def slug_for(item):
  if Path(item).exists():
    return re.sub(r"[^\w-]", "_", Path(item).stem)[:40]
  m = re.search(r"(?:v=|shorts/|video/|reel/|youtu\.be/)([\w-]{6,})", item)
  if m:
    return m.group(1)
  return re.sub(r"[^\w-]", "_", item.split("//")[-1])[-40:]


# ---------------------------------------------------------------- download

def download(item, d):
  d.mkdir(parents=True, exist_ok=True)
  if Path(item).exists():
    shutil.copy2(item, d / "video.mp4")
    return {"source": "local", "title": Path(item).stem}
  if not shutil.which("yt-dlp"):
    raise RuntimeError("yt-dlp not installed (pip install -U yt-dlp)")
  code, out, err = sh(["yt-dlp", "--no-playlist", "--no-update",
                       "-f", "bv*[height<=720]+ba/b[height<=720]/b", "--merge-output-format", "mp4",
                       "-o", str(d / "video.%(ext)s"), "--write-info-json",
                       "--write-auto-subs", "--write-subs", "--sub-langs", "ar.*,fr.*,en.*",
                       "--sub-format", "vtt", item], timeout=900)
  vids = [p for p in d.glob("video.*") if p.suffix in (".mp4", ".mkv", ".webm")]
  if not vids:
    last = [l for l in err.splitlines() if "ERROR" in l][-1:] or err.splitlines()[-1:]
    raise RuntimeError(f"download failed: {' '.join(last)[:300]}")
  if vids[0].name != "video.mp4":
    sh(["ffmpeg", "-y", "-loglevel", "error", "-i", vids[0], "-c", "copy", d / "video.mp4"])
  info = {}
  for f in d.glob("video*.info.json"):
    j = json.loads(f.read_text(encoding="utf-8"))
    info = {k: j.get(k) for k in ("title", "description", "uploader", "uploader_url", "channel_url",
                                   "view_count", "like_count", "upload_date", "duration", "webpage_url", "tags")}
    (d / "info.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    f.unlink()
  info["source"] = "web"
  return info


# ---------------------------------------------------------------- transcription

def parse_vtt(path):
  words, last = [], ""
  t0 = None
  for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
    m = re.match(r"(\d+):(\d+):(\d+\.\d+) -->", line) or re.match(r"(\d+):(\d+\.\d+) -->", line)
    if m:
      g = m.groups()
      t0 = (int(g[0]) * 3600 + int(g[1]) * 60 + float(g[2])) if len(g) == 3 else int(g[0]) * 60 + float(g[1])
      continue
    txt = re.sub(r"<[^>]+>", "", line).strip()
    if t0 is None or not txt or txt == last or "-->" in txt or txt.isdigit() or txt.startswith(("WEBVTT", "Kind:", "Language:")):
      continue
    last = txt
    for w in txt.split():
      words.append({"w": w, "s": round(t0, 2), "e": round(t0, 2)})
  return words


def transcribe(d, model_name):
  video = d / "video.mp4"
  try:
    from faster_whisper import WhisperModel  # type: ignore
    model = WhisperModel(model_name, device="auto", compute_type="auto")
    segs, info = model.transcribe(str(video), word_timestamps=True, vad_filter=True)
    words = [{"w": w.word.strip(), "s": round(w.start, 2), "e": round(w.end, 2)}
             for s in segs for w in (s.words or [])]
    return {"engine": f"faster-whisper:{model_name}", "language": info.language, "words": words}
  except ImportError:
    pass
  except Exception as e:  # model download / runtime error: try the next engine
    log(f"  faster-whisper failed: {e}")
  if shutil.which("whisper"):
    code, _, err = sh(["whisper", video, "--model", model_name, "--output_format", "json",
                       "--word_timestamps", "True", "--output_dir", d], timeout=1800)
    j = d / "video.json"
    if code == 0 and j.exists():
      data = json.loads(j.read_text(encoding="utf-8"))
      words = [{"w": w["word"].strip(), "s": round(w["start"], 2), "e": round(w["end"], 2)}
               for s in data.get("segments", []) for w in s.get("words", [])]
      return {"engine": f"whisper:{model_name}", "language": data.get("language"), "words": words}
    log(f"  whisper CLI failed: {err.splitlines()[-1:] if err else code}")
  subs = sorted(d.glob("video*.vtt"))
  if subs:
    return {"engine": f"subtitles:{subs[0].name}", "language": subs[0].name.split(".")[-2], "words": parse_vtt(subs[0])}
  return {"engine": "none", "language": None, "words": []}


# ---------------------------------------------------------------- ffmpeg measurements

def probe_duration(v):
  _, out, _ = sh(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", v])
  try:
    return float(out.strip())
  except ValueError:
    return 0.0


def scene_cuts(v, thr=0.35):
  _, _, err = sh(["ffmpeg", "-hide_banner", "-i", v, "-vf", f"select='gt(scene,{thr})',showinfo",
                  "-an", "-f", "null", "-"])
  return [round(float(x), 2) for x in re.findall(r"pts_time:([\d.]+)", err)]


def silences(v, noise="-35dB", d=0.4):
  _, _, err = sh(["ffmpeg", "-hide_banner", "-i", v, "-af", f"silencedetect=n={noise}:d={d}",
                  "-vn", "-f", "null", "-"])
  starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", err)]
  ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", err)]
  return [(round(max(0, s), 2), round(e, 2)) for s, e in zip(starts, ends)]


def freezes(v, d=1.0):
  _, _, err = sh(["ffmpeg", "-hide_banner", "-i", v, "-vf", f"freezedetect=n=-60dB:d={d}",
                  "-an", "-f", "null", "-"])
  starts = [float(x) for x in re.findall(r"freeze_start: ([\d.]+)", err)]
  ends = [float(x) for x in re.findall(r"freeze_end: ([\d.]+)", err)]
  return [(round(s, 2), round(e, 2)) for s, e in zip(starts, ends)]


def contact_sheet(v, out, duration, n=6):
  if duration <= 0:
    return
  step = duration / (n + 1)
  sh(["ffmpeg", "-y", "-loglevel", "error", "-i", v, "-vf",
      f"fps=1/{max(step, 0.5):.3f},scale=240:-2,tile={n}x1", "-frames:v", "1", out])


def classify_hook(text):
  hits = []
  for rule in HOOK_RULES:
    try:
      pid, label, rx = rule[0], rule[1], rule[2]
      if re.search(rx, text or "", re.I):
        hits.append(pid)
    except Exception:
      continue
  return hits


def analyze(d, info, tr):
  v = d / "video.mp4"
  dur = probe_duration(v)
  cuts = scene_cuts(v)
  sil = silences(v)
  frz = freezes(v)
  words = tr["words"]
  speech_s = (words[-1]["e"] - words[0]["s"]) if len(words) > 1 else 0
  hook_words = [w["w"] for w in words if w["s"] < 3.0]
  first_sentence = " ".join(w["w"] for w in words[:25])
  silent = sum(e - s for s, e in sil)
  a = {
      "title": info.get("title"), "url": info.get("webpage_url"), "uploader": info.get("uploader"),
      "views": info.get("view_count"), "duration": round(dur, 1),
      "cuts": len(cuts), "cut_times": cuts[:60], "cuts_per_min": round(len(cuts) / dur * 60, 1) if dur else 0,
      "avg_shot_s": round(dur / (len(cuts) + 1), 2) if dur else 0,
      "first_cut_s": cuts[0] if cuts else None,
      "silence_ratio": round(silent / dur, 2) if dur else 0,
      "silences_over_0_4s": len(sil), "frozen_segments": len(frz),
      "words": len(words), "wpm": round(len(words) / speech_s * 60) if speech_s > 5 else None,
      "hook_excerpt": " ".join(hook_words)[:160],
      "hook_patterns": classify_hook(f"{info.get('title') or ''} {first_sentence}"),
      "transcript_engine": tr["engine"], "language": tr["language"],
      "contact_sheet": str(d / "contact.png"),
  }
  contact_sheet(v, d / "contact.png", dur)
  return a


# ---------------------------------------------------------------- brief

def median(xs):
  xs = sorted(x for x in xs if isinstance(x, (int, float)))
  return xs[len(xs) // 2] if xs else None


def write_brief(out, analyses, failures):
  ok = [a for a in analyses if a]
  pats = {}
  for a in ok:
    for p in a["hook_patterns"]:
      pats[p] = pats.get(p, 0) + 1
  agg = {
      "videos": len(ok), "failed": failures,
      "median_duration_s": median([a["duration"] for a in ok]),
      "median_avg_shot_s": median([a["avg_shot_s"] for a in ok if a["cuts"]]),
      "median_cuts_per_min": median([a["cuts_per_min"] for a in ok if a["cuts"]]),
      "median_wpm": median([a["wpm"] for a in ok]),
      "median_first_cut_s": median([a["first_cut_s"] for a in ok]),
      "hook_patterns": sorted(pats.items(), key=lambda kv: -kv[1]),
  }
  rec = []
  if not any(a["cuts"] for a in ok) and ok:
    rec.append("No hard cuts detected (single shot or low-contrast animation): pace scenes on the voice instead, one idea per 3-6 s.")
  if agg["median_avg_shot_s"]:
    rec.append(f"Change the visual every ~{agg['median_avg_shot_s']:.1f} s (median shot length of the references).")
  if agg["median_first_cut_s"] is not None:
    rec.append(f"First visual change by {agg['median_first_cut_s']:.1f} s: the hook must move immediately.")
  if agg["median_wpm"]:
    rec.append(f"Speech pace around {agg['median_wpm']} words/min.")
  if agg["median_duration_s"]:
    rec.append(f"Target length ~{agg['median_duration_s']:.0f} s.")
  if agg["hook_patterns"]:
    rec.append("Hook styles that recur: " + ", ".join(f"{p} ({n})" for p, n in agg["hook_patterns"][:4])
               + " → pick the matching style in `shorts.py hooks`.")
  rec.append("Cut dead air: run `shorts.py trim` on the final video.")
  brief = {"generated": dt.datetime.now().isoformat(timespec="seconds"), "aggregate": agg,
           "recommendations": rec, "videos": ok,
           "rules": ["Take ideas, structure and pacing only.",
                     "Never reuse footage, audio, voice, or full sentences from the references.",
                     "Write original Tunisian Derja/MSA text and our own 3b1b animations (AGENTS.md)."]}
  (out / "brief.json").write_text(json.dumps(brief, ensure_ascii=False, indent=1), encoding="utf-8")
  md = [f"# Inspiration brief ({brief['generated']})", "", "## What to borrow (ideas only, never content)"]
  md += [f"- {r}" for r in rec]
  md += ["", "## Reference videos", "", "| # | Title | Dur | Shot s | Cuts/min | WPM | Silence | Hook |",
         "|---|---|---|---|---|---|---|---|"]
  for i, a in enumerate(ok, 1):
    md.append(f"| {i} | {(a['title'] or '')[:50]} | {a['duration']} | {a['avg_shot_s']} | {a['cuts_per_min']} | "
              f"{a['wpm'] or '-'} | {int(a['silence_ratio'] * 100)}% | {', '.join(a['hook_patterns']) or '-'} |")
  if failures:
    md += ["", "## Failed", ""] + [f"- {k}: {v}" for k, v in failures.items()]
  md += ["", "Contact sheets: `<id>/contact.png`. Transcripts stay local (`<id>/transcript.json`), for analysis only."]
  (out / "brief.md").write_text("\n".join(md) + "\n", encoding="utf-8")
  return brief


def run(items, out, whisper_model="small"):
  out.mkdir(parents=True, exist_ok=True)
  analyses, failures = [], {}
  for item in items:
    sid = slug_for(item)
    d = out / sid
    log(f"[{sid}] {item}")
    try:
      info = download(item, d) if not (d / "video.mp4").exists() else (
          json.loads((d / "info.json").read_text(encoding="utf-8")) if (d / "info.json").exists() else {})
      tj = d / "transcript.json"
      tr = json.loads(tj.read_text(encoding="utf-8")) if tj.exists() else transcribe(d, whisper_model)
      tj.write_text(json.dumps(tr, ensure_ascii=False), encoding="utf-8")
      a = analyze(d, info, tr)
      a["id"] = sid
      (d / "analysis.json").write_text(json.dumps(a, ensure_ascii=False, indent=1), encoding="utf-8")
      analyses.append(a)
      log(f"  {a['duration']}s, {a['cuts']} cuts, transcript={a['transcript_engine']}")
    except Exception as e:
      failures[item] = str(e)
      log(f"  FAILED: {e}")
  return write_brief(out, analyses, failures)


def main():
  ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
  ap.add_argument("urls", nargs="*")
  ap.add_argument("--list", help="text file, one URL or path per line (# comments ok)")
  ap.add_argument("--out", default=str(ROOT / "inspire" / dt.date.today().isoformat()))
  ap.add_argument("--whisper-model", default="small")
  a = ap.parse_args()
  items = read_inputs(a.urls, a.list)
  if not items:
    sys.exit("Give video URLs/paths or --list file.txt")
  brief = run(items, Path(a.out), a.whisper_model)
  print(f"\nBrief: {Path(a.out) / 'brief.md'}  ({brief['aggregate']['videos']} ok, "
        f"{len(brief['aggregate']['failed'])} failed)")


if __name__ == "__main__":
  main()

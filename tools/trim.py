#!/usr/bin/env python3
"""Cut empty time out of a video with ffmpeg (jump-cut style), keeping audio and video in sync.

"Empty" = audio silence longer than --min-silence (default 0.45 s). With --mode both, a stretch is
only cut when the picture is ALSO frozen (safer for animations that keep moving during pauses).
A small --pad of the silence is kept on each side so words don't get clipped.
The first --keep-start seconds (the hook) and the last --keep-end seconds (the outro) are never cut.

Usage:
  python3 tools/trim.py in.mp4 [-o out.mp4] [--min-silence 0.45] [--noise -38dB] [--pad 0.12]
                        [--mode silence|both] [--keep-start 0] [--keep-end 0] [--dry-run]
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path


def _detect(cmd, start_key, end_key):
  err = subprocess.run(cmd, capture_output=True, text=True).stderr
  starts = [max(0.0, float(x)) for x in re.findall(start_key + r"\s*(-?[\d.]+)", err)]
  ends = [float(x) for x in re.findall(end_key + r"\s*([\d.]+)", err)]
  return list(zip(starts, ends))


def duration(path):
  out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                        str(path)], capture_output=True, text=True).stdout.strip()
  return float(out or 0)


def overlap(a, b):
  s, e = max(a[0], b[0]), min(a[1], b[1])
  return (s, e) if e > s else None


def plan_cuts(path, min_silence=0.45, noise="-38dB", pad=0.12, mode="silence", keep_start=0.0, keep_end=0.0):
  dur = duration(path)
  sil = _detect(["ffmpeg", "-hide_banner", "-i", str(path), "-af", f"silencedetect=n={noise}:d={min_silence}",
                 "-vn", "-f", "null", "-"], "silence_start:", "silence_end:")
  if mode == "both":
    frz = _detect(["ffmpeg", "-hide_banner", "-i", str(path), "-vf", f"freezedetect=n=-55dB:d={min_silence}",
                   "-an", "-f", "null", "-"], "freeze_start:", "freeze_end:")
    sil = [o for s in sil for f in frz if (o := overlap(s, f))]
  lo, hi = keep_start, dur - keep_end
  cuts = []
  for s, e in sil:
    s, e = max(s + pad, lo), min(e - pad, hi)
    if e - s >= 0.15:
      cuts.append((round(s, 3), round(e, 3)))
  keep, t = [], 0.0
  for s, e in cuts:
    if s > t:
      keep.append((t, s))
    t = e
  if t < dur:
    keep.append((t, dur))
  return dur, cuts, keep


def trim(path, out=None, dry_run=False, **kw):
  path = Path(path)
  out = Path(out) if out else path.with_name(path.stem + "_trim.mp4")
  dur, cuts, keep = plan_cuts(path, **kw)
  removed = sum(e - s for s, e in cuts)
  report = {"input": str(path), "output": str(out), "duration": round(dur, 2), "cuts": cuts,
            "removed_s": round(removed, 2), "new_duration": round(dur - removed, 2)}
  if dry_run or not cuts:
    if not cuts:
      print(f"No empty stretch found in {path.name} (nothing to cut).")
    return report
  expr = "+".join(f"between(t,{s:.3f},{e:.3f})" for s, e in keep)
  cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(path),
         "-vf", f"select='{expr}',setpts=N/FRAME_RATE/TB",
         "-af", f"aselect='{expr}',asetpts=N/SR/TB",
         "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-c:a", "aac", "-b:a", "192k",
         "-movflags", "+faststart", str(out)]
  subprocess.run(cmd, check=True)
  report["new_duration"] = round(duration(out), 2)
  return report


def main():
  ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
  ap.add_argument("video")
  ap.add_argument("-o", "--out")
  ap.add_argument("--min-silence", type=float, default=0.45)
  ap.add_argument("--noise", default="-38dB")
  ap.add_argument("--pad", type=float, default=0.12)
  ap.add_argument("--mode", choices=["silence", "both"], default="silence")
  ap.add_argument("--keep-start", type=float, default=0.0)
  ap.add_argument("--keep-end", type=float, default=0.0)
  ap.add_argument("--dry-run", action="store_true")
  a = ap.parse_args()
  r = trim(a.video, a.out, a.dry_run, min_silence=a.min_silence, noise=a.noise, pad=a.pad, mode=a.mode,
           keep_start=a.keep_start, keep_end=a.keep_end)
  print(json.dumps({k: v for k, v in r.items() if k != "cuts"}, ensure_ascii=False))
  print(f"{len(r['cuts'])} cut(s), removed {r['removed_s']} s: {r['duration']} s -> {r['new_duration']} s")


if __name__ == "__main__":
  main()

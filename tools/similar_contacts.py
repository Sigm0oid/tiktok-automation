import json, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

IDS = sys.argv[2:]
OUT = sys.argv[1]

def ytdlp(args):
  return subprocess.run(["yt-dlp", "--no-update", "--no-warnings", *args], capture_output=True, text=True).stdout

chan_cache = {}
def chan_desc(url):
  if url not in chan_cache:
    try:
      chan_cache[url] = json.loads(ytdlp(["--flat-playlist", "--playlist-items", "0", "-J", url])).get("description") or ""
    except Exception:
      chan_cache[url] = ""
  return chan_cache[url]

def detail(vid):
  try:
    j = json.loads(ytdlp(["-J", "--skip-download", f"https://www.youtube.com/watch?v={vid}"]))
  except Exception:
    return {"id": vid, "error": True}
  v = {"id": vid, "title": j.get("title"), "views": j.get("view_count"), "duration": j.get("duration"),
       "upload_date": j.get("upload_date"), "channel": j.get("channel"),
       "followers": j.get("channel_follower_count"), "uploader_url": j.get("uploader_url"),
       "channel_url": j.get("channel_url")}
  v["url"] = (f"https://www.youtube.com/shorts/{vid}" if (v["duration"] or 999) <= 180
              else f"https://www.youtube.com/watch?v={vid}")
  text = (j.get("description") or "") + "\n" + chan_desc(v["channel_url"])
  v["emails"] = sorted(set(e.rstrip(".") for e in re.findall(r"[\w.+-]+@[\w-]+\.[\w.]+", text)))
  links = sorted(set(u.rstrip(".,)") for u in re.findall(r"https?://\S+", text)))
  v["social"] = [l for l in links if re.search(r"facebook|instagram|tiktok|wa\.me|whatsapp|linkedin|twitter|x\.com|t\.me", l)][:5]
  v["phones"] = sorted(set(re.findall(r"(?:\+|00)\d[\d \-]{8,15}\d", text)))[:3]
  return v

with ThreadPoolExecutor(6) as ex:
  res = list(ex.map(detail, IDS))
json.dump(res, open(OUT, "w"), ensure_ascii=False, indent=1)
for v in res:
  print(v.get("views"), v.get("channel"), "|", (v.get("title") or "")[:60], "|", v.get("emails"), v.get("social"), v.get("phones"))

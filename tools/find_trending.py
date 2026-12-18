import json, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

OUT = sys.argv[1]
QUERIES = [
    "electrician tips #shorts", "electrical mistakes home #shorts", "electrician hacks #shorts",
    "circuit breaker tripping #shorts", "astuce electricien #shorts", "erreur installation electrique #shorts",
    "electricien tunisie", "كهرباء المنزل نصائح #shorts", "كهربائي اخطاء التركيب", "تمديدات كهربائية #shorts",
    "electrician shorts 2026", "electrical fails #shorts", "electrician life #shorts", "wiring tips #shorts",
    "electricien astuce 2026", "tableau electrique erreur", "كهربائي #shorts", "قاطع كهربائي يفصل",
    "kahraba tounes", "electricite batiment tunisie", "differential breaker test #shorts", "electrician pov #shorts",
]

def ytdlp(args):
  r = subprocess.run(["yt-dlp", "--no-update", "--no-warnings", *args], capture_output=True, text=True)
  return r.stdout

videos = {}
def search(q):
  out = ytdlp(["--flat-playlist", "-J", f"ytsearch40:{q}"])
  try:
    return q, json.loads(out).get("entries", [])
  except Exception:
    return q, []

with ThreadPoolExecutor(5) as ex:
  for q, entries in ex.map(search, QUERIES):
    for e in entries:
      d = e.get("duration") or 0
      if not e.get("view_count") or d > 180 or "news" in (e.get("channel") or "").lower():
        continue
      v = videos.setdefault(e["id"], {
          "id": e["id"], "title": e.get("title"), "url": f"https://www.youtube.com/shorts/{e['id']}",
          "views": e["view_count"], "duration": d, "channel": e.get("channel"),
          "channel_id": e.get("channel_id"), "channel_url": e.get("channel_url"), "queries": []})
      v["queries"].append(q)

top = sorted(videos.values(), key=lambda v: -v["views"])
# Keep a mix: top 20 overall plus top 5 from French/Arabic queries.
non_en = [v for v in top if any(not q.startswith(("electrician", "electrical", "circuit")) for q in v["queries"])]
pick = {v["id"]: v for v in top[:25]}
for v in non_en[:12]:
  pick.setdefault(v["id"], v)
pick = sorted(pick.values(), key=lambda v: -v["views"])

def detail(v):
  out = ytdlp(["-J", "--skip-download", v["url"]])
  try:
    j = json.loads(out)
    v["upload_date"] = j.get("upload_date")
    v["channel_followers"] = j.get("channel_follower_count")
    v["uploader_url"] = j.get("uploader_url")
    v["video_description"] = (j.get("description") or "")[:1500]
  except Exception:
    pass
  ch = ytdlp(["--flat-playlist", "--playlist-items", "0", "-J", v["channel_url"]]) if v.get("channel_url") else ""
  try:
    v["channel_description"] = (json.loads(ch).get("description") or "")[:2000]
  except Exception:
    v["channel_description"] = ""
  text = v.get("video_description", "") + "\n" + v.get("channel_description", "")
  v["emails"] = sorted(set(re.findall(r"[\w.+-]+@[\w-]+\.[\w.]+", text)))
  v["links"] = sorted(set(u.rstrip(".,)") for u in re.findall(r"https?://\S+", text)
                         if not re.search(r"amzn|amazon|bit\.ly/.{0,3}$", u)))[:12]
  return v

with ThreadPoolExecutor(6) as ex:
  pick = list(ex.map(detail, pick))
json.dump(pick, open(OUT, "w"), ensure_ascii=False, indent=1)
print(len(videos), "candidates,", len(pick), "picked")

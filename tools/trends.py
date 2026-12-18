#!/usr/bin/env python3
"""What is trending in electricity / home-renovation short videos (YouTube Shorts + TikTok).

Feeds the daily topic choice and the attention hooks. Stdlib + the yt-dlp binary only.

CLI:
  python3 tools/trends.py --out trends/<YYYY-MM-DD>.json [--sources youtube,tiktok] [--limit 30]
                          [--queries-file FILE] [--tiktok-users a,b] [--tiktok-regions FR,EG]

Python:
  from tools.trends import collect      # or: sys.path.insert(0, "tools"); import trends
  data = collect(sources=("youtube", "tiktok"), limit=30, queries=None)

Output dict (the JSON file has the same shape):
  date              "YYYY-MM-DD" (local date of the run)
  sources_ok        ["youtube", ...]            sources that returned at least one item
  sources_failed    {"tiktok": "error text"}   a source that returned nothing, with the reason
  warnings          ["tiktok:creative_center: HTTP 403", ...]  partial failures (extra key)
  videos            [{platform, url, title, views, likes, published, duration, author, author_url,
                      contact: {emails[], socials[]}, hashtags[], views_per_day, views_per_day_estimated}]
                    sorted by views_per_day (then views). `published` is "YYYY-MM-DD" or null; when it is
                    null, views_per_day is a guess and views_per_day_estimated is true (extra keys).
                    `contact` only holds emails / social links written in the public video (and, for
                    YouTube, channel) description. Nothing is guessed.
  hashtags          [{tag, count, platforms[], sample_views}]  electrical/home tags only, lower-case with "#";
                    count = number of collected videos using it (TikTok Creative Center tags count 1),
                    sample_views = highest view count seen for it.
  hook_patterns     [{pattern_id, label, example_titles[], count}]  regex rules for ar/fr/en/derja.
  topic_suggestions [{topic_ar, topic_fr, why, source_urls[], already_done}]  electrical home topics
                    ranked by the views/day of matching videos. Unsafe/illegal subjects (meter
                    tampering, "meter savers", wiring / sharing / installing a meter (STEG-only or
                    illegal), bypassing the RCD...) are dropped; the meter topic is framed as "what to ask STEG".
                    already_done = a keyword of the topic appears in TOPICS.md (extra key).

Never raises because one source fails: the error goes to sources_failed and the rest continues.

YouTube (TESTED on 2026-12-04 from a cloudtop with yt-dlp 2026.07.04):
  for every query, `ytsearchN:<q>` (relevance, has view counts) and the YouTube results page filtered on
  "this month" (recent uploads). Shorts (<= 180 s) about electricity are kept, the best candidates get a
  full `yt-dlp -J` for upload date / likes / full description, then ranked by views per day.
  News, kids, school-physics and car videos are filtered out (NOISE regex).
  After many calls YouTube may answer "Sign in to confirm you're not a bot" on video pages. The module
  does not try to get around it: it stops the detail calls at the first one, adds a warning, and keeps the
  search metadata (published / likes = null, views_per_day then assumes ~15 days for "this month" results
  and ~2000 days otherwise). On your own laptop you may set TRENDS_YTDLP_ARGS (extra yt-dlp options,
  e.g. "--cookies-from-browser firefox") if you want the full data.

TikTok (UNTESTED: TikTok is unreachable from the machine where this was written, only the graceful
failure path was exercised; run it on the laptop and check `sources_failed` / `warnings`):
  1. TikTok Creative Center "popular hashtags" (public, no login):
     https://ads.tiktok.com/business/creativecenter/inspiration/popular/hashtag/pc/en
     We first try its JSON endpoint (creative_radar_api/v1/popular_trend/hashtag/list) and then the HTML
     page's __NEXT_DATA__. TikTok often signs these requests (anti-bot headers), so either can return
     403 / empty data at any time. Only hashtags that look electrical / home-related are kept. Tunisia is
     not a Creative Center region, so --tiktok-regions defaults to FR,MA,EG,SA,AE.
  2. yt-dlp `tiktok:user` (marked working in yt-dlp) on seed accounts: --tiktok-users, plus TikTok
     handles found in the YouTube descriptions collected above, plus TIKTOK_SEED_USERS below.
     Gives real videos with views / likes / hashtags. Rate limits or an IP block show up as warnings.
  3. Best effort: yt-dlp `tiktok:tag` pages (yt-dlp marks this extractor CURRENTLY BROKEN; kept with a
     short timeout in case it is fixed upstream).
  Keyword search on TikTok needs a logged-in, signed session, so it is not attempted.
"""
import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import threading
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DEFAULT_QUERIES = [
    "electricien tunisie", "كهرباء الدار", "كهرباء المنزل نصائح #shorts", "تونس كهربائي",
    "tableau electrique", "disjoncteur qui saute", "prise electrique erreur", "differentiel 30mA",
    "astuce electricien #shorts", "erreur installation electrique", "electrician tips #shorts",
    "wiring mistakes #shorts", "electrical mistakes home #shorts", "كهربائي اخطاء التركيب",
    "تمديدات كهربائية #shorts", "renovation electricite maison",
]
TIKTOK_SEED_USERS = ["ssrrr22"]  # from contact.md; add more with --tiktok-users
TIKTOK_TAGS = ["electricien", "electrician", "كهرباء", "electricite"]
TIKTOK_REGIONS = ["FR", "MA", "EG", "SA", "AE"]
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/126.0 Safari/537.36")

# Words that make a video "about electricity / home wiring" (lower-case, substring match).
ELEC_WORDS = [
    "electri", "électri", "elec ", "wiring", "wire", "breaker", "disjoncteur", "differentiel",
    "différentiel", "rcd", "gfci", "socket", "outlet", "prise", "tableau", "panel", "cable", "câble",
    "volt", "amp", "lumi", "lampe", "led", "switch", "interrupteur", "fusible", "fuse", "terre",
    "ground", "كهرب", "كهرباء", "ضو", "بريز", "ديجونكتور", "طابلو", "خيوط", "اسلاك", "أسلاك", "قاطع",
    "سلك", "تيار", "مقبس", "ابريز", "إلكتريسيان", "الكتريسيان", "لمبة", "steg", "solaire", "solar",
    "chauffe", "climatis", "سخان", "كليماتيزور", "renovation", "rénovation", "maison", "home",
]
# Hashtag words that make a TikTok Creative Center tag relevant.
TAG_WORDS = ["electr", "élec", "wiring", "diy", "renov", "rénov", "maison", "home", "house", "bricol",
             "construction", "batiment", "bâtiment", "solar", "solaire", "كهرب", "بناء", "ديكور",
             "tunis", "تونس", "handyman", "tools", "outil", "led", "light"]
# Off-topic results that keyword search drags in: news / politics about outages, kids content, school
# physics lessons, cars. Checked on title + channel + hashtags.
NOISE = re.compile(
    r"\bnews\b|\bnewsroom|\btv\b|télé|\bpress\b|journal|\bjt\b|france\s*24|فرانس|africanews|euronews|"
    r"al\s*jazeera|الجزيرة|العربي|المشهد|medi1|chouf|hespress|هسبريس|achkayen|أخبار|اخبار|نشرة|الحكومة|"
    r"وزير|وزارة|government|minist|manifest|protest|احتجاج|الوالي|والي|بلدية|"
    r"\bkids?\b|\bbaby\b|nursery|cartoon|طيور الجنة|أطفال|اطفال|أناشيد|"
    r"فيزياء|physique-chimie|physics|السنة الأولى|السنة الاولى|متوسط|lycée|\bbac\b|"
    r"\binfo\b|tv5|gouvernance|\bdc\s*motor|محرك تيار مستمر|sound effect|\bcpu\b|"
    r"دراجة|موتور|موتو|سيارة|سيارات|véhicule|vehicule|vehicle|peugeot|renault|toyota|\bauto\b(?!-)|"
    r"\bcar\b|\bcars\b|voiture|automotive|wiring harness|\bscotty\b|\bmoto\b", re.I)

UNSAFE = re.compile(
    r"compteur\s*(trafiqu|bloqu|arr[eê]t)|bloquer\s+(le\s+)?compteur|meter\s*(bypass|hack|tamper|stop)|"
    r"(stop|slow)\s+(the\s+)?meter|free\s+electricity|[ée]lectricit[ée]\s+gratuite|magnet.{0,15}meter|"
    r"bypass\s+(the\s+)?(rcd|gfci|breaker|differentiel)|shunt(er)?\s+(le\s+)?diff|"
    r"سرقة\s*(ال)?كهرباء|ايقاف\s*(ال)?عداد|إيقاف\s*(ال)?عداد|توقيف\s*(ال)?عداد|كهرباء\s*مجانية|"
    r"تعطيل\s*(ال)?عداد|الكونتور\s*يوقف|meter\s*saver|power\s*saver|electricity\s*saver|"
    r"[ée]conomiseur\s+d'?[ée]nergie\s+magique|compteur\s+(tourne|ralenti)|"
    r"عداد.{0,25}(ببطئ|ببطء|يتحرك ببط|يوقف|يحبس|يرجع)|(يبطئ|يوقف|تبطئ|توقف).{0,15}(ال)?عداد|"
    r"(ال)?كونتور.{0,20}(يوقف|يحبس|يرجع لتالي|ما يحسبش)|"
    # meter work is STEG-only, and sharing / tapping a supply is illegal
    r"(عداد|كونتور|ميزانية|compteur|\bmeter)[^|\n]{0,40}(اشتراك|إشتراك|ربط|تركيب|تركب|نركب|بدون ستاغ|بلا ستاغ|"
    r"brancher|branchement|raccord|install|wir(e|ing)|connect|hook\s*up|soi-m[eê]me|yourself|وحدك)|"
    r"(اشتراك|إشتراك|ربط|تركيب|تركب|كيفاش تركب|brancher|branchement|raccorder|install(er)?|wir(e|ing)|connect)"
    r"[^|\n]{0,40}(عداد|كونتور|ميزانية|compteur|\bmeter)|"
    r"(من|مع)\s*(ال)?جار|chez\s+le\s+voisin|from\s+(the\s+)?neighbou?r|"
    r"(شقتين|دارين|زوز ديار).{0,20}(عداد|كونتور)|(عداد|كونتور).{0,20}(شقتين|دارين|زوز ديار)", re.I)

HOOK_RULES = [  # pattern_id, label, regex (checked on title + caption)
    ("number_list", "N things / N mistakes (3 أخطاء, 5 astuces)",
     r"(^|\D)([2-9]|10)\s*(things|tips|mistakes|signs|reasons|ways|erreurs?|astuces?|choses|conseils|"
     r"r[eè]gles|signes|أخطاء|اخطاء|غلطات|حاجات|نصائح|اسرار|أسرار|علامات|حوايج)|"
     r"(ثلاث|ثلاثة|ثلاثه|خمس|خمسة|اربع|أربع|زوز)\s*(أخطاء|اخطاء|غلطات|حاجات|نصائح|حوايج)"),
    ("stop_doing", "Stop doing X / never do X",
     r"\bstop\b|\bnever\b|don'?t\s|do not\s|arr[eê]te[zr]?\b|ne (faites|fais) (jamais|pas)|jamais\b|"
     r"ما\s*(تعمل|تعملش|تحط|تحطش|تستعمل)|لا\s*(تستعمل|تفعل|تضع)|حاشاك|توقف|بطّل|بطل"),
    ("myth_vs_fact", "Myth vs fact / true or false",
     r"\bmyth|\bfact\b|true or false|vrai ou faux|id[ée]e re[çc]ue|mythe|on vous ment|"
     r"خرافة|صحيح ام خطأ|صحيح أم خطأ|صح ولا غالط|غالطين|كذبة"),
    ("did_you_know", "Did you know / secret / few people know",
     r"did you know|nobody (tells|knows)|secret|hack|trick|saviez|astuce|peu de gens|personne ne|"
     r"تعرف|هل تعلم|سر\b|أسرار|اسرار|ما يعرفوهاش|حيلة|فكرة"),
    ("spot_the_mistake", "Spot the mistake / what is wrong here",
     r"spot the|what'?s wrong|find the (mistake|error)|wrong|fail|qu'?est-ce qui (ne va pas|cloche)|"
     r"trouve[zr]? l'?erreur|erreur|cherche l'?erreur|وين الغلطة|شنوة الغالط|غلطة|خطأ|غالط"),
    ("before_after", "Before / after",
     r"before\s*(and|&|/|vs\.?)?\s*after|avant\s*(et|/|-)?\s*apr[eè]s|قبل\s*(و|/)\s*بعد|transformation"),
    ("price_shock", "Price / cost shock",
     r"\bprice|\bcost|how much|combien|prix|co[uû]t|cher\b|\$\d|\d+\s*(dt|tnd|dinars?|€|euros?|dh)\b|"
     r"بقداش|قداش|سوم|ثمن|أثمنة|اثمنة|تكلفة|دينار|غالي"),
    ("danger_warning", "Danger / warning / risk",
     r"danger|warning|deadly|risk|fire|shock|electrocut|attention|incendie|risque|mortel|choc|"
     r"خطر|خطير|انتبه|حريق|يقتل|تحذير|رد بالك|ردّ بالك|صعقة|ضربة ضو"),
    ("question", "Question hook (why / how / which?)",
     r"\?|؟|^(why|how|what|which|can|should|is)\b|^(pourquoi|comment|quel|quelle|faut-il|est-ce)\b|"
     r"علاش|كيفاش|شنوة|شنو|واش|هل\b|لماذا|كيف"),
]

TOPICS = [  # topic_ar, topic_fr, keywords (lower-case substrings), TOPICS.md keywords
    ("طابلو الضو: البلاصة والعلو والقدّ", "Tableau électrique : emplacement, hauteur, taille",
     ["tableau", "panel", "طابلو", "breaker box", "consumer unit", "coffret"], ["طابلو"]),
    ("الديجونكتور: علاش يطيح وكيفاش تختارو", "Disjoncteur qui saute : causes et calibre",
     ["disjoncteur", "breaker", "tripping", "ديجونكتور", "قاطع", "يطيح", "يفصل"], ["ديجونكتور"]),
    ("الديفرنسيال 30mA", "Différentiel 30 mA", ["differentiel", "différentiel", "rcd", "gfci", "ديفرنسيال"],
     ["ديفرنسيال"]),
    ("البريزات: العدد والعلو والغلطات", "Prises : nombre, hauteur, erreurs",
     ["prise", "socket", "outlet", "بريز", "مقبس", "receptacle"], ["بريز"]),
    ("الأرض في الدار", "La mise à la terre", ["terre", "ground", "earth", "الأرض", "الارض", "piquet"], ["الأرض"]),
    ("الخيوط: القطر والألوان", "Câbles : section et couleurs",
     ["cable", "câble", "wire gauge", "section", "fil ", "خيوط", "اسلاك", "أسلاك", "سلك"], ["الخيوط"]),
    ("السخان الكهربائي", "Chauffe-eau électrique", ["chauffe", "water heater", "سخان", "cumulus"], ["السخان"]),
    ("الكليماتيزور", "Climatiseur : ligne dédiée", ["climatis", "air condition", "clim", "كليماتيزور", "مكيف"],
     ["كليماتيزور"]),
    ("الضو و الإضاءة LED", "Éclairage et LED", ["lumi", "led", "lampe", "light", "ضو", "لمبة"], []),
    ("الفا-إي-فيان والبوطونات", "Interrupteurs et va-et-vient",
     ["va-et-vient", "va et vient", "interrupteur", "switch", "3-way", "بوطون"], []),
    ("البرق والسورتونسيون (parafoudre)", "Surtension et parafoudre",
     ["parafoudre", "surge", "surtension", "lightning", "foudre", "برق", "صاعقة"], []),
    ("الطاقة الشمسية في الدار", "Solaire photovoltaïque à la maison",
     ["solaire", "solar", "photovolta", "شمسي", "ألواح", "الواح"], []),
    ("شارجور الكرهبة الكهربائية", "Borne de recharge voiture électrique",
     ["borne", "ev charger", "wallbox", "recharge", "voiture électrique", "شارجور"], []),
    ("الكوجينة: الخطوط اللي لازمها", "Cuisine : circuits spécialisés",
     ["cuisine", "kitchen", "oven", "plaque", "كوجينة", "مطبخ"], ["الكوجينة", "الكوزينة"]),
    ("بيت البانو: الكهرباء و الماء", "Salle de bain : volumes et sécurité",
     ["salle de bain", "bathroom", "douche", "shower", "بيت البانو", "حمام"], ["بيت البانو"]),
    ("قطعان الضو: شنوة تعمل", "Coupure de courant : que faire",
     ["coupure", "power outage", "blackout", "قطع الضو", "انقطاع"], []),
    ("الفاتورة: كيفاش تنقص الاستهلاك", "Facture : réduire la consommation (légalement)",
     ["facture", "bill", "consommation", "économi", "save energy", "فاتورة", "استهلاك", "steg"], []),
    ("الميلتيبريز والرالونج", "Multiprises et rallonges", ["multipri", "rallonge", "extension", "power strip",
                                                          "ميلتيبريز"], ["الميلتيبريز"]),
    ("الكورسيكوي: علاش يصير", "Court-circuit : causes", ["court-circuit", "short circuit", "كورسيكوي",
                                                         "شرارة", "spark"], []),
    ("الكونتور والقوة: شنوة تطلب من الستاغ (مونو/تري)",
     "Compteur : quelle puissance demander à la STEG (mono/tri)",
     ["compteur", "meter", "triphas", "monophas", "kva", "كونتور", "عداد"], ["الكونتور"]),
    ("الغين و البواطات", "Gaines et boîtes de dérivation",
     ["gaine", "conduit", "boîte de dérivation", "junction box", "غين", "بواط"], ["الغين"]),
    ("الدار الذكية والكاميرات", "Maison connectée et caméras", ["smart home", "domoti", "connecté", "camera",
                                                                "caméra", "wifi", "كاميرا"], []),
    ("التجديد: كهرباء الدار القديمة", "Rénovation de l'installation ancienne",
     ["renovation", "rénovation", "old wiring", "ancienne", "تجديد", "قديمة"], []),
]


def log(*a):
  print("[trends]", *a, file=sys.stderr)


def ytdlp(args, timeout=90, quiet=True):
  """Runs yt-dlp, returns parsed JSON or raises RuntimeError with a short reason.
  Extra yt-dlp options can come from $TRENDS_YTDLP_ARGS (e.g. the user's own cookies on the laptop)."""
  extra = os.environ.get("TRENDS_YTDLP_ARGS", "").split()
  try:
    r = subprocess.run(["yt-dlp", "--no-update", *(["--no-warnings"] if quiet else []), *extra, *args], capture_output=True, text=True,
                       timeout=timeout)
  except FileNotFoundError:
    raise RuntimeError("yt-dlp not installed")
  except subprocess.TimeoutExpired:
    raise RuntimeError(f"yt-dlp timeout after {timeout}s")
  lines = r.stderr.strip().splitlines() or ["no output"]
  err = ([l for l in lines if l.startswith("ERROR")] or lines)[-1][:300]
  if not r.stdout.strip():
    raise RuntimeError(err)
  try:
    out = json.loads(r.stdout)
  except ValueError as e:
    raise RuntimeError(f"bad JSON from yt-dlp: {e}")
  if not isinstance(out, dict):  # yt-dlp prints "null" when the extraction failed
    raise RuntimeError(err)
  if not quiet and "entries" in out and not [e for e in out.get("entries") or [] if e]:
    raise RuntimeError("empty result; yt-dlp said: " + err)
  return out


BOT_CHECK = re.compile(r"not a bot|sign in to confirm|captcha|HTTP Error 429|too many requests", re.I)


def with_deadline(fn, seconds, *args):
  """Runs fn(*args) in a daemon thread; raises TimeoutError after `seconds` wall-clock time.
  (urllib's timeout is per socket operation and per resolved IP, so a blackholed host with many
  IPs can otherwise hang for many minutes.)"""
  box = {}

  def run():
    try:
      box["v"] = fn(*args)
    except BaseException as e:  # noqa: BLE001
      box["e"] = e
  t = threading.Thread(target=run, daemon=True)
  t.start()
  t.join(seconds)
  if t.is_alive():
    raise TimeoutError(f"no answer after {seconds}s")
  if "e" in box:
    raise box["e"]
  return box["v"]


def http_get(url, timeout=20, headers=None):
  return with_deadline(_http_get, timeout + 5, url, timeout, headers)


def _http_get(url, timeout=20, headers=None):
  req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9",
                                             **(headers or {})})
  with urllib.request.urlopen(req, timeout=timeout) as r:
    return r.read().decode("utf-8", "replace")


def hashtags_of(text):
  return sorted({"#" + t.lower() for t in re.findall(r"#(\w[\w\u0600-\u06FF]*)", text or "")
                 if not t.isdigit() and t.lower() != "shorts"})


EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[A-Za-z][\w.]*")
SOCIAL_RE = re.compile(r"facebook\.com|fb\.com|instagram\.com|tiktok\.com|wa\.me|whatsapp|linkedin\.com|"
                       r"twitter\.com|x\.com/|t\.me/|youtube\.com/@|snapchat")


def contacts_of(text):
  text = text or ""
  emails = sorted({e.rstrip(".") for e in EMAIL_RE.findall(text)
                   if not re.search(r"\.(png|jpe?g|gif|webp)$", e, re.I)})
  links = {u.rstrip(".,);]\"'") for u in re.findall(r"https?://\S+", text)}
  return {"emails": emails[:5], "socials": sorted(l for l in links if SOCIAL_RE.search(l))[:8]}


def kw_in(k, text):
  """Substring match; short Latin keywords must be whole words ("led" must not match "called")."""
  if k.isascii() and len(k.strip()) <= 5:
    return re.search(r"(?<![a-z])" + re.escape(k.strip()) + r"(?![a-z])", text) is not None
  return k in text


def is_electrical(text):
  t = (text or "").lower()
  return any(kw_in(w, t) for w in ELEC_WORDS)


def ymd(s):
  """'20261201' / timestamp -> '2026-12-01' or None."""
  if not s:
    return None
  try:
    if isinstance(s, (int, float)):
      return dt.datetime.fromtimestamp(s, dt.timezone.utc).strftime("%Y-%m-%d")
    s = str(s)
    if re.fullmatch(r"\d{8}", s):
      return f"{s[:4]}-{s[4:6]}-{s[6:]}"
  except (ValueError, OSError, OverflowError):
    pass
  return None


def views_per_day(v, today):
  if not v.get("views"):
    return 0.0
  if not v.get("published"):
    # unknown age: found by the "this month" search -> assume ~15 days, else assume old (~2000 days)
    return round(v["views"] / (15.0 if v.get("_recent") else 2000.0), 1)
  try:
    age = (today - dt.date.fromisoformat(v["published"])).days
  except ValueError:
    return round(v["views"] / 2000.0, 1)
  return round(v["views"] / max(age, 1), 1)


# ---------------------------------------------------------------- YouTube

def youtube(queries, limit, today, warnings):
  def search(q):
    out, recent = [], set()
    sq = q if "#shorts" in q.lower() else q + " #shorts"
    urls = [f"ytsearch20:{sq}",
            "https://www.youtube.com/results?" + urllib.parse.urlencode({"search_query": q, "sp": "EgIIBA=="})]
    for i, u in enumerate(urls):  # relevance, then "uploaded this month"
      try:
        got = [e for e in ytdlp(["--flat-playlist", "--playlist-items", "1:20", "-J", u],
                                timeout=60, quiet=False).get("entries") or [] if isinstance(e, dict)]
        out += got
        if i == 1:
          recent.update(e.get("id") for e in got)
      except RuntimeError as e:
        warnings.append(f"youtube search '{q}': {e}")
    return out, recent

  cands = {}
  with ThreadPoolExecutor(6) as ex:
    for entries, recent in ex.map(search, queries):
      for e in entries:
        if not isinstance(e, dict):
          continue
        vid, d = e.get("id"), e.get("duration")
        if not vid or (d and d > 180):
          continue
        txt = f"{e.get('title')} {e.get('description')}"
        if not is_electrical(txt) or NOISE.search(f"{e.get('title')} {e.get('channel')}") \
            or UNSAFE.search(txt):
          continue
        c = cands.setdefault(vid, {"id": vid, "views": e.get("view_count") or 0, "hits": 0, "e": e})
        c["hits"] += 1
        c["views"] = max(c["views"], e.get("view_count") or 0)
        if vid in recent:
          c["recent"] = True
  if not cands:
    raise RuntimeError("no YouTube results (" + ("; ".join(warnings[-2:]) or "empty") + ")")
  # Detail the best candidates: top by views + some with unknown views (recent shorts lockups show 0).
  ranked = sorted(cands.values(), key=lambda c: (-c["views"], -c["hits"]))
  known = [c for c in ranked if c["views"]][: limit + limit // 2]
  unknown = [c for c in ranked if not c["views"]][: limit // 2]
  chan_cache = {}
  blocked = []  # set once YouTube asks for a bot check: then stop calling it and keep search metadata

  def chan_desc(url):
    if blocked:
      return ""
    if url and url not in chan_cache:
      try:
        chan_cache[url] = ytdlp(["--flat-playlist", "--playlist-items", "0", "-J", url],
                                timeout=40).get("description") or ""
      except RuntimeError:
        chan_cache[url] = ""
    return chan_cache.get(url, "")

  def detail(c):
    e = c["e"]
    j = {}
    if not blocked:
      try:
        j = ytdlp(["-J", "--skip-download", f"https://www.youtube.com/watch?v={c['id']}"], timeout=60)
      except RuntimeError as err:
        if BOT_CHECK.search(str(err)):
          if not blocked:
            warnings.append("youtube: bot check / rate limit on video pages; kept search metadata only "
                            "(no dates, likes, full descriptions). Not retried. " + str(err)[:120])
          blocked.append(1)
        else:
          warnings.append(f"youtube detail {c['id']}: {err}")
    if not isinstance(j, dict):
      j = {}
    d = j.get("duration") or e.get("duration")
    if d and d > 180:
      return None
    desc = j.get("description") or e.get("description") or ""
    title = j.get("title") or e.get("title") or ""
    tags = hashtags_of(title + " " + desc)
    if NOISE.search(f"{title} {j.get('channel') or e.get('channel')} {' '.join(tags)}") \
        or UNSAFE.search(f"{title} {desc}"):
      return None
    return {
        "platform": "youtube", "url": f"https://www.youtube.com/shorts/{c['id']}", "title": title,
        "views": j.get("view_count") or e.get("view_count") or 0, "likes": j.get("like_count"),
        "published": ymd(j.get("upload_date")) or ymd(j.get("timestamp")), "duration": d,
        "_recent": c.get("recent", False),
        "author": j.get("channel") or e.get("channel"),
        "author_url": j.get("uploader_url") or e.get("uploader_url") or e.get("channel_url"),
        "_desc": desc, "_channel_url": j.get("channel_url") or e.get("channel_url"),
        "hashtags": tags,
    }

  with ThreadPoolExecutor(4) as ex:
    vids = [v for v in ex.map(detail, known + unknown) if v]
  for v in vids:
    v["views_per_day"] = views_per_day(v, today)
    v["views_per_day_estimated"] = not v.get("published")
  vids.sort(key=lambda v: (-v["views_per_day"], -(v["views"] or 0)))
  vids = vids[:limit]
  with ThreadPoolExecutor(6) as ex:
    descs = list(ex.map(lambda v: chan_desc(v["_channel_url"]), vids))
  for v, cd in zip(vids, descs):
    v["contact"] = contacts_of(v["_desc"] + "\n" + cd)
  return vids


# ---------------------------------------------------------------- TikTok (UNTESTED, see docstring)

def _find_hashtag_dicts(obj, out):
  if isinstance(obj, dict):
    if "hashtagName" in obj or "hashtag_name" in obj:
      out.append(obj)
    for v in obj.values():
      _find_hashtag_dicts(v, out)
  elif isinstance(obj, list):
    for v in obj:
      _find_hashtag_dicts(v, out)


def tiktok_creative_center(regions, warnings):
  """Returns [{tag, views, region}] for electrical/home tags. Raises if every region failed."""
  found, errors = [], []

  def one(region):
    items, errs = [], []
    api = ("https://ads.tiktok.com/creative_radar_api/v1/popular_trend/hashtag/list?" + urllib.parse.urlencode(
        {"page": 1, "limit": 50, "period": 7, "country_code": region, "sort_by": "popular"}))
    page = ("https://ads.tiktok.com/business/creativecenter/inspiration/popular/hashtag/pc/en?"
            + urllib.parse.urlencode({"region": region, "period": 7}))
    try:
      data = json.loads(http_get(api, timeout=12, headers={
          "Referer": page, "Accept": "application/json, text/plain, */*"}))
      _find_hashtag_dicts(data, items)
    except Exception as e:  # noqa: BLE001 - anything from the network must not crash the run
      errs.append(f"{region} api: {type(e).__name__}: {e}"[:200])
    if not items:
      try:
        html = http_get(page, timeout=12)
        m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
        if m:
          _find_hashtag_dicts(json.loads(m.group(1)), items)
        else:
          errs.append(f"{region} page: no __NEXT_DATA__")
      except Exception as e:  # noqa: BLE001
        errs.append(f"{region} page: {type(e).__name__}: {e}"[:200])
    return region, items, errs

  with ThreadPoolExecutor(max(1, len(regions))) as ex:
    results = list(ex.map(one, regions))
  for region, items, errs in results:
    errors.extend(errs)
    for it in items:
      name = (it.get("hashtagName") or it.get("hashtag_name") or "").strip().lstrip("#").lower()
      if name and any(w in name for w in TAG_WORDS):
        found.append({"tag": "#" + name, "views": it.get("videoViews") or it.get("video_views") or 0,
                      "region": region})
    if items and not any(f["region"] == region for f in found):
      warnings.append(f"tiktok:creative_center {region}: {len(items)} trending tags, none electrical/home")
  warnings.extend("tiktok:creative_center " + e for e in errors)
  if not found and len(errors) >= len(regions):
    raise RuntimeError("creative center unreachable: " + "; ".join(errors[:3]))
  return found


def tiktok_videos(users, tags, per_page, warnings):
  urls = [f"https://www.tiktok.com/@{u.lstrip('@')}" for u in users] + \
         [f"https://www.tiktok.com/tag/{urllib.parse.quote(t)}" for t in tags]

  def fetch(url):
    try:
      j = ytdlp(["-J", "--skip-download", "--ignore-errors", "--socket-timeout", "15", "--retries", "1",
                 "--extractor-retries", "1", "--playlist-items", f"1:{per_page}", url],
                timeout=90 if "/@" in url else 30)
      return j.get("entries") or ([j] if j.get("id") else [])
    except RuntimeError as e:
      warnings.append(f"tiktok {url}: {e}")
      return []

  vids = []
  with ThreadPoolExecutor(4) as ex:
    for entries in ex.map(fetch, urls):
      for e in entries or []:
        if not e or not e.get("id"):
          continue
        desc = e.get("description") or e.get("title") or ""
        if not is_electrical(desc + " " + (e.get("uploader") or "")) or UNSAFE.search(desc) \
            or NOISE.search(f"{desc} {e.get('uploader')}"):
          continue
        author = e.get("uploader") or e.get("channel")
        vids.append({
            "platform": "tiktok", "url": e.get("webpage_url") or e.get("url"),
            "title": (e.get("title") or desc)[:200], "views": e.get("view_count") or 0,
            "likes": e.get("like_count"), "published": ymd(e.get("upload_date")) or ymd(e.get("timestamp")),
            "duration": e.get("duration"), "author": author,
            "author_url": e.get("uploader_url") or (f"https://www.tiktok.com/@{author}" if author else None),
            "contact": contacts_of(desc), "hashtags": hashtags_of(desc),
        })
  return vids


# ---------------------------------------------------------------- analysis

def hook_patterns(videos):
  out = []
  for pid, label, rx in HOOK_RULES:
    r = re.compile(rx, re.I | re.M)
    hits = [v for v in videos if r.search(v.get("title") or "")]
    if hits:
      hits.sort(key=lambda v: -(v.get("views_per_day") or 0))
      out.append({"pattern_id": pid, "label": label, "count": len(hits),
                  "example_titles": [v["title"] for v in hits[:5]]})
  out.sort(key=lambda p: -p["count"])
  return out


def topic_suggestions(videos, cc_tags):
  try:
    done_text = open(os.path.join(ROOT, "TOPICS.md"), encoding="utf-8").read()
  except OSError:
    done_text = ""
  scored = []
  for ar, fr, keys, done_keys in TOPICS:
    hits = []
    for v in videos:
      text = f"{v.get('title')} {' '.join(v.get('hashtags') or [])}".lower()
      if UNSAFE.search(text):
        continue
      if any(kw_in(k, text) for k in keys):
        hits.append(v)
    tag_hits = [t for t in cc_tags if any(k.strip() in t["tag"] for k in keys)]
    if not hits and not tag_hits:
      continue
    score = sum(v.get("views_per_day") or 0 for v in hits) + sum(t["views"] or 0 for t in tag_hits) / 1e4
    hits.sort(key=lambda v: -(v.get("views_per_day") or 0))
    plats = sorted({v["platform"] for v in hits} | ({"tiktok"} if tag_hits else set()))
    why = f"{len(hits)} trending short(s) on {', '.join(plats)}"
    if hits:
      est = " (est.: no upload date)" if hits[0].get("views_per_day_estimated") else ""
      why += (f", best ≈{int(hits[0].get('views_per_day') or 0)} views/day{est}: "
              f"\"{(hits[0]['title'] or '')[:80]}\"")
    if "compteur" in fr.lower():
      why = "STEG only: explain what to ask STEG, never DIY meter work. " + why
    if tag_hits:
      why += f"; TikTok trending tags {', '.join(t['tag'] for t in tag_hits[:3])}"
    scored.append((score, {"topic_ar": ar, "topic_fr": fr, "why": why,
                           "source_urls": [v["url"] for v in hits[:5]],
                           "already_done": any(k in done_text for k in done_keys)}))
  scored.sort(key=lambda s: -s[0])
  return [s[1] for s in scored]


def hashtag_stats(videos, cc_tags):
  agg = {}
  for v in videos:
    for t in v.get("hashtags") or []:
      a = agg.setdefault(t, {"tag": t, "count": 0, "platforms": set(), "sample_views": 0})
      a["count"] += 1
      a["platforms"].add(v["platform"])
      a["sample_views"] = max(a["sample_views"], v.get("views") or 0)
  for t in cc_tags:
    a = agg.setdefault(t["tag"], {"tag": t["tag"], "count": 0, "platforms": set(), "sample_views": 0})
    a["count"] += 1
    a["platforms"].add("tiktok")
    a["sample_views"] = max(a["sample_views"], t["views"] or 0)
  out = [{**a, "platforms": sorted(a["platforms"])} for a in agg.values()]
  # electrical / home tags first, then the rest (channel names, football...), each by count then views
  def relevant(tag):
    return is_electrical(tag.replace("_", " ")) or any(w in tag for w in TAG_WORDS)
  out = [a for a in out if relevant(a["tag"])]  # drop channel names, football, ...
  out.sort(key=lambda a: (-a["count"], -a["sample_views"]))
  return out[:60]


def collect(sources=("youtube", "tiktok"), limit=30, queries=None, tiktok_users=None,
            tiktok_regions=None):
  today = dt.date.today()
  queries = list(queries or DEFAULT_QUERIES)
  res = {"date": today.isoformat(), "sources_ok": [], "sources_failed": {}, "warnings": [],
         "videos": [], "hashtags": [], "hook_patterns": [], "topic_suggestions": []}
  warnings = res["warnings"]
  cc_tags = []
  for src in sources:
    if src not in ("youtube", "tiktok"):
      res["sources_failed"][src] = "unknown source (supported: youtube, tiktok)"
  if "youtube" in sources:
    try:
      yt = youtube(queries, limit, today, warnings)
      res["videos"] += yt
      res["sources_ok"].append("youtube")
      log(f"youtube: {len(yt)} videos")
    except Exception as e:  # noqa: BLE001
      res["sources_failed"]["youtube"] = f"{type(e).__name__}: {e}"[:500]
      log("youtube failed:", e)
  if "tiktok" in sources:
    errs = []
    try:
      cc_tags = tiktok_creative_center(tiktok_regions or TIKTOK_REGIONS, warnings)
    except Exception as e:  # noqa: BLE001
      errs.append(f"creative_center: {e}")
    users = list(tiktok_users or []) + TIKTOK_SEED_USERS
    for v in res["videos"]:  # TikTok handles that YouTube creators publish in their descriptions
      for s in v.get("contact", {}).get("socials", []):
        m = re.search(r"tiktok\.com/@([\w.]+)", s)
        if m:
          users.append(m.group(1))
    users = list(dict.fromkeys(u.lstrip("@") for u in users))[:12]
    try:
      tt = tiktok_videos(users, TIKTOK_TAGS, 15, warnings)
    except Exception as e:  # noqa: BLE001
      tt = []
      errs.append(f"videos: {e}")
    for v in tt:
      v["views_per_day"] = views_per_day(v, today)
      v["views_per_day_estimated"] = not v.get("published")
    tt.sort(key=lambda v: (-v["views_per_day"], -(v["views"] or 0)))
    res["videos"] += tt[:limit]
    if tt or cc_tags:
      res["sources_ok"].append("tiktok")
      log(f"tiktok: {len(tt)} videos, {len(cc_tags)} creative-center tags")
    else:
      tw = [w for w in warnings if w.startswith("tiktok")]
      res["sources_failed"]["tiktok"] = "; ".join(errs + [w for w in tw if "creative_center" not in w][:4])[:800] or "no TikTok data"
      log("tiktok failed:", res["sources_failed"]["tiktok"][:200])
  for v in res["videos"]:
    v.pop("_desc", None)
    v.pop("_channel_url", None)
    v.pop("_recent", None)
    v.setdefault("contact", {"emails": [], "socials": []})
    v.setdefault("views_per_day_estimated", not v.get("published"))
  res["videos"].sort(key=lambda v: (-(v.get("views_per_day") or 0), -(v.get("views") or 0)))
  safe = [v for v in res["videos"] if not UNSAFE.search(f"{v.get('title')} {' '.join(v['hashtags'])}")]
  res["hashtags"] = hashtag_stats(safe, cc_tags)
  res["hook_patterns"] = hook_patterns(safe)
  res["topic_suggestions"] = topic_suggestions(safe, cc_tags)
  return res


def main():
  ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
  ap.add_argument("--out", required=True, help="output JSON, e.g. trends/2026-12-04.json")
  ap.add_argument("--sources", default="youtube,tiktok")
  ap.add_argument("--limit", type=int, default=30, help="max videos per source")
  ap.add_argument("--queries-file", help="one search query per line (# comments allowed)")
  ap.add_argument("--tiktok-users", default="", help="comma-separated TikTok handles to scan")
  ap.add_argument("--tiktok-regions", default=",".join(TIKTOK_REGIONS),
                  help="Creative Center region codes")
  a = ap.parse_args()
  queries = None
  if a.queries_file:
    with open(a.queries_file, encoding="utf-8") as f:
      queries = [l.strip() for l in f if l.strip() and not l.lstrip().startswith("#")]
  res = collect(sources=tuple(s.strip() for s in a.sources.split(",") if s.strip()), limit=a.limit,
                queries=queries, tiktok_users=[u for u in a.tiktok_users.split(",") if u.strip()],
                tiktok_regions=[r.strip().upper() for r in a.tiktok_regions.split(",") if r.strip()])
  os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
  with open(a.out, "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=1)
  print(f"{a.out}: {len(res['videos'])} videos, ok={res['sources_ok']}, "
        f"failed={list(res['sources_failed'])}, {len(res['topic_suggestions'])} topic suggestions")


if __name__ == "__main__":
  main()

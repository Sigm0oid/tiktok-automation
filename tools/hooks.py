#!/usr/bin/env python3
"""Attention hooks: the 1.5-2.5 s "snapshot" scene that opens every video and stops the scroll.

A hook is scene 0 of script.json:
  {"hook": true, "hook_style": "danger_warning", "voice": "<spoken, <= 7 words>",
   "hook_text": "<big on-screen Arabic, <= 5 words>", "anim": [<anim_dsl elements>],
   "sfx": "scratch" | "glitch" | "cinematic_hit" | "zap" | "whoosh" | "pop" | "alarm" | null, "anim_seconds": 4, "duration": 2.0,
   "hook_i18n": {"hook_text": {"derja": .., "msa": ..}, "voice": {"derja": .., "msa": ..}}}
shorts.py renders "anim" (inside y 380..1280), burns "hook_text" big in the caption band,
mixes the sfx at the scene start and holds the scene for max(voice length, duration).

Styles: pattern_interrupt (default #1), stop_doing, danger_warning, myth_vs_fact,
spot_the_mistake, did_you_know, price_shock, question, countdown_3. The texts are generic on purpose: they promise nothing
the video body does not deliver (no invented numbers, prices or facts). Pick a style that
matches the body: myth_vs_fact needs a myth in the video, countdown_3 needs 3 points, etc.

Python:
  propose(topic_ar, trends=None, n=3, language="derja", script=None) -> list of proposals
      {id, style, why, score, language, hook_text{derja,msa}, voice{derja,msa}, anim[...],
       duration, sfx}. trends = dict from tools/trends.py (uses hook_patterns[{pattern_id,
      count}] and hashtags[{tag, count}]) to rank styles by what is trending. script = the
      script.json dict: then countdown_3 is offered only if the body has exactly 3 point
      scenes ("الأولى: ..." titles) and myth_vs_fact only if script.json has "myth": true.
  apply(script_path, proposal, language="derja") -> script dict; writes the hook as scene 0
      (replaces an existing hook scene, so it is idempotent).

CLI (run from the project root):
  python3 tools/hooks.py propose "<topic_ar>" [--trends trends/DATE.json] [--script script.json] [--n 3]
          [--json] [--out hooks.json]
  python3 tools/hooks.py apply videos/DATE/slug/script.json [--pick 1] [--from hooks.json]
          [--trends trends/DATE.json] [--language derja|msa]
  --pick is 1-based. `propose --json` prints a JSON list (hooks.json is that list verbatim).
  Without --from, apply proposes from the script's "topic" (filtered by the script body) first. --language defaults to
  config.json "language", else "derja".
"""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

STYLES = ("pattern_interrupt", "stop_doing", "danger_warning", "myth_vs_fact", "spot_the_mistake",
          "did_you_know", "price_shock", "question", "countdown_3")
DEFAULT_STYLE = "pattern_interrupt"
SFX = ("scratch", "glitch", "cinematic_hit", "zap", "whoosh", "pop", "alarm")
MAX_HOOK_WORDS, MAX_VOICE_WORDS = 5, 7  # 7 spoken words ~ 2.5-3 s

# Prior when there is no trend data: pattern_interrupt is always the #1 default first scene.
PRIOR = {"pattern_interrupt": 3.00, "danger_warning": 0.50, "stop_doing": 0.46, "spot_the_mistake": 0.40,
         "myth_vs_fact": 0.36, "countdown_3": 0.34, "did_you_know": 0.30, "question": 0.28, "price_shock": 0.24}

# trends.py hook pattern_id -> style weights.
PATTERN_TO_STYLE = {
    "pattern_interrupt": {"pattern_interrupt": 1.0},
    "stop_doing": {"stop_doing": 1.0},
    "danger_warning": {"danger_warning": 1.0},
    "myth_vs_fact": {"myth_vs_fact": 1.0},
    "spot_the_mistake": {"spot_the_mistake": 1.0},
    "did_you_know": {"did_you_know": 1.0},
    "price_shock": {"price_shock": 1.0},
    "question": {"question": 1.0},
    "number_list": {"countdown_3": 1.0},
    "before_after": {"myth_vs_fact": 0.6, "spot_the_mistake": 0.4},
}
# Fallback for unknown pattern ids and for hashtags: substring -> style.
KEYWORD_TO_STYLE = [
    (("stop", "dont", "don't", "arret", "حبس", "ما تعملش"), "stop_doing"),
    (("danger", "warning", "risk", "خطر", "خطير", "انتبه", "attention"), "danger_warning"),
    (("myth", "fact", "vrai", "faux", "صحيح", "غالط", "خرافة", "before", "after"), "myth_vs_fact"),
    (("mistake", "erreur", "faute", "fail", "غلطة", "أخطاء", "خطأ"), "spot_the_mistake"),
    (("didyouknow", "did_you_know", "know", "astuce", "tip", "hack", "تعرف", "secret"), "did_you_know"),
    (("price", "prix", "cost", "money", "facture", "bill", "فلوس", "فاتورة", "سوم", "steg"), "price_shock"),
    (("question", "why", "how", "pourquoi", "comment", "علاش", "كيفاش", "؟", "?"), "question"),
    (("number", "list", "top", "count", "3 ", "حاجات"), "countdown_3"),
]

# Topic keyword -> (icon, Derja noun phrase with French tech terms in Arabic letters, MSA noun phrase). First match wins.
TOPIC_TABLE = [
    (("بارافودر", "parafoudre", "سورتونسيون", "surtension", "رعد", "صاعقة", "برق"), "breaker", "البارافودر", "مانع الصواعق"),
    (("ديفرنسيال", "différentiel", "differentiel", "تفاضلي"), "breaker", "الديفرنسيال", "القاطع التفاضلي"),
    (("ديجونكتور", "disjoncteur", "قاطع"), "breaker", "الديجونكتور", "القاطع الكهربائي"),
    (("بانو", "panneaux", "solaire", "شمسية"), "panel", "البانوات", "الألواح الشمسية"),
    (("ستاغ", "ستيغ", "steg"), "panel", "الستاغ", "شركة الكهرباء"),
    (("كونتور", "compteur", "puissance", "monophasé", "triphasé"), "panel", "الكونتور", "العدّاد الكهربائي"),
    (("طابلو", "tableau", "لوحة"), "panel", "الطابلو", "لوحة الكهرباء"),
    (("دوش", "حمام", "حمّام", "بيت البانو", "douche", "salle de bain"), "shower", "بيت البانو", "الحمّام"),
    (("جردة", "جنينة", "لبّرة", "برة", "خارجي", "jardin", "extérieur", "exterieur"), "socket", "بريزات الجنينة", "المقابس الخارجية"),
    (("سخان", "سخّان", "شوفو", "chauffe"), "heater", "السخّان", "سخّان الماء"),
    (("كليماتيزور", "كليم", "climatiseur", "مكيف", "مكيّف"), "ac", "الكليماتيزور", "المكيّف"),
    (("فريجيدار", "فريجو", "frigo", "ثلاجة"), "panel", "الفريجيدار", "الثلاجة"),
    (("مشترك", "ميلتيبريز", "multiprise", "رالونج", "rallonge"), "multiplug", "الميلتيبريز", "المقبس المتعدّد"),
    (("بريز", "prise", "مقبس", "مقابس"), "socket", "البريز", "المقابس"),
    (("تأريض", "الأرض", "terre"), "ground", "الأرض", "التأريض"),
    (("كوجينة", "مطبخ", "cuisine"), "sink", "الكوجينة", "المطبخ"),
    (("ماكينة", "غسالة", "غسّالة", "machine", "lave-linge"), "washer", "الماكينة", "الغسّالة"),
    (("غين", "بواط", "gaine", "boîte", "boite"), "spark", "الغين", "المواسير والعلب"),
    (("خيوط", "خيط", "كابل", "câble", "cable", "fil"), "spark", "الكابلات", "الأسلاك"),
    (("بناي", "بنّاي", "بناء", "حيوط", "تلبيس", "installation"), "panel", "الانستالاسيون", "التمديدات الكهربائية"),
    (("électricien", "electricien", "تريسيان", "إلكتريسيان"), "breaker", "الإلكتريسيان", "الفني الكهربائي"),
    (("ليد", "led", "بولة", "ضو", "ضوء", "إنارة", "lampe", "ampoule", "couloir", "va-et-vient", "minuterie", "détecteur"),
     "bulb", "الليد", "الإنارة"),
]

DANGER_WORDS = ("بانو", "دوش", "ماء", "خطر", "أرض", "ديفرنسيال", "سخان", "سخّان", "مشترك", "حريق", "ضربة", "رعد", "بارافودر", "parafoudre", "جردة", "جنينة")
MONEY_WORDS = ("فلوس", "فاتورة", "سوم", "اقتصاد", "steg", "ستاغ", "رخيص", "غالي", "compteur", "كونتور")
PREP_WORDS = ("أسئلة", "تختار", "تحضّر", "تحضر", "مستقبل", "قبل ما تبدا", "قبل ما تسكّر", "قبل التلبيس", "قبل ما تشري")

_DIAC_RE = re.compile(r"[\u064B-\u065F\u0670]")
_PUNCT_RE = re.compile(r"^[\s!؟?.,،؛:\"'«»()\[\]{}…\-–—]+|[\s!؟?.,،؛:\"'«»()\[\]{}…\-–—]+$")


def _norm_opener(text):
  s = str(text or "").strip()
  if not s:
    return ""
  tok = _PUNCT_RE.sub("", s.split()[0])
  tok = _DIAC_RE.sub("", tok).replace("\u0640", "")
  return tok.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")


def used_openers_in_day(script_path):
  """Collect normalized hook openers already used by sibling scripts in the same date folder."""
  if not script_path:
    return set()
  sp = Path(script_path).resolve()
  date_dir = sp.parent.parent
  if not date_dir.is_dir():
    return set()
  used = set()
  for sib in sorted(date_dir.glob("*/script.json")):
    if sib.resolve() == sp:
      continue
    try:
      sd = json.loads(sib.read_text(encoding="utf-8"))
    except (OSError, ValueError):
      continue
    sh = next((sc for sc in sd.get("scenes", []) if isinstance(sc, dict) and sc.get("hook")), None)
    if sh:
      op = _norm_opener(sh.get("hook_text", ""))
      if op:
        used.add(op)
  return used


# ------------------------------------------------------------------ topic analysis

def words(s):
  return len(s.split())


def topic_info(topic_ar, used_openers=None):
  low = (topic_ar or "").lower()
  is_prep = any(w in low for w in PREP_WORDS)
  seed = int(hashlib.sha1((topic_ar or "").encode("utf-8")).hexdigest()[:8], 16)
  extra = {"is_prep": is_prep, "topic": topic_ar or "", "seed": seed, "used_openers": set(used_openers or ())}
  # Special check: "بيت البانو" is bathroom (shower), whereas standalone "بانو/بانوات" solar is panels.
  if any(k in low for k in ("بيت البانو", "دوش", "حمام", "حمّام", "douche", "salle de bain")):
    return {"icon": "shower", "derja": "بيت البانو", "msa": "الحمّام", **extra}
  for keys, icon, derja, msa in TOPIC_TABLE:
    if any(k.lower() in low for k in keys):
      return {"icon": icon, "derja": derja, "msa": msa, **extra}
  short = topic_ar.strip() if topic_ar and words(topic_ar) <= 3 else None
  return {"icon": "bulb", "derja": short or "الكهرباء", "msa": "الكهرباء", **extra}


FIXED_SIZE = {"shower": 55, "breaker": 70, "ground": 55}  # icons drawn at a fixed size: nominal "size"


def topic_visual(icon, x, y, size=60, color="white", at=0.0, **mods):
  """DSL elements drawing the topic's icon centered on (x, y)."""
  if icon == "panel":
    w, h = size * 1.3, size * 1.6
    e = {"type": "panel", "x0": x - w, "y0": y - h, "x1": x + w, "y1": y + h, "at": -3, "rows": 2, "cols": 4,
         "filled": 8}
  elif icon == "multiplug":
    e = {"type": "icon", "name": "multiplug", "x": x - 130, "y": y - 35, "at": at, "scale": size / 80}
  elif icon in FIXED_SIZE:
    e = {"type": "icon", "name": icon, "x": x, "y": y, "color": color, "at": at, "scale": size / FIXED_SIZE[icon]}
  elif icon == "ac":
    e = {"type": "icon", "name": "ac", "x": x, "y": y, "size": size * 0.55, "at": at, "air": False}
  elif icon == "bulb":
    e = {"type": "icon", "name": "bulb", "x": x, "y": y - size * 0.2, "size": size, "color": color, "at": at}
  elif icon == "spark":
    e = {"type": "icon", "name": "spark", "x": x - size * 0.5, "y": y + size * 0.55, "size": size * 1.1, "at": at}
  else:
    e = {"type": "icon", "name": icon, "x": x, "y": y, "size": size, "color": color, "at": at}
  e.update(mods)
  if mods and "anchor" not in e:
    e["anchor"] = [x, y]
  return [e]


def _fit(*options, limit):
  """First option within the word limit (the last one is the safe fallback)."""
  for o in options:
    if o and words(o) <= limit:
      return o
  return options[-1]


def _texts(hook_d, hook_m, voice_d, voice_m):
  return ({"derja": _fit(*hook_d, limit=MAX_HOOK_WORDS), "msa": _fit(*hook_m, limit=MAX_HOOK_WORDS)},
          {"derja": _fit(*voice_d, limit=MAX_VOICE_WORDS), "msa": _fit(*voice_m, limit=MAX_VOICE_WORDS)})


# ------------------------------------------------------------------ styles
# Each builder returns (hook_text, voice, anim, duration, sfx, why).

def s_pattern_interrupt(ti):
  d, m = ti["derja"], ti["msa"]
  used = ti.get("used_openers") or set()
  # Rich bank of varied authentic Tunisian Derja pattern-interrupt hooks (never default everything to "وقّف!").
  # Every candidate has a distinct opener, <= 5 hook_text words, <= 7 voice words, French tech in Arabic letters,
  # light shadda only (no full Tashkeel spam), and الستاغ (never STEG).
  if ti.get("is_prep"):
    bank = [
        (["قبل ما تبدا، ثبّت هذي"], [f"قبل ما تبدا، ثبّت {d} مليح.", "قبل ما تبدا، ثبّت مليح يا خويا."], "scratch"),
        (["شوف هذي قبل ما تخلّص"], [f"شوف {d} قبل ما تخلّص غالي.", "شوف مليح قبل ما تخلّص غالي."], "glitch"),
        (["بالله ثبّت قبل ما تخدم"], [f"بالله ثبّت {d} قبل ما تخدم.", "بالله ثبّت مليح قبل ما تخدم."], "scratch"),
        (["خويا، اسألو قبل ما تبدا"], [f"يا خويا، ثبّت {d} قبل ما تبدا.", "يا خويا، اسألو قبل ما تبدا."], "glitch"),
        (["توّا تثبّت ولا تندم غدوة؟"], [f"توّا ثبّت {d} قبل ما تندم.", "توّا تثبّت ولا تندم غدوة يا خويا؟"], "scratch"),
        (["تي استنّى قبل ما تقرّر!"], [f"تي استنّى، ثبّت {d} قبل.", "تي استنّى، ثبّت مليح قبل ما تقرّر."], "glitch"),
        (["يزّي من الغلطة هذي!"], [f"يزّي، {d} ما يتخدمش هكّا!", "يزّي، الضو ما يتخدمش هكّا!"], "scratch"),
        (["ردّ بالك قبل ما تبدا"], [f"ردّ بالك في {d} قبل ما تبدا.", "ردّ بالك، الضو مش لعب!"], "glitch"),
        (["حبّس! ثبّت قبل ما تبدا"], [f"حبّس! ثبّت {d} قبل ما تبدا.", "حبّس! ثبّت مليح قبل ما تبدا."], "scratch"),
        (["وقّف! ثبّت قبل ما تبدا"], [f"وقّف! ثبّت {d} قبل ما تبدا.", "وقّف! ثبّت مليح قبل ما تبدا."], "scratch"),
    ]
    msa_ht = ["توقّف! تأكّد قبل أن تبدأ"]
    msa_vo = [f"توقّف! تأكّد من {m} قبل البدء.", "توقّف! تأكّد جيّداً قبل أن تبدأ."]
  else:
    bank = [
        (["تي هكّا غالط برشا!"], [f"تي هكّا في {d} موش باهي!", "تي هكّا في الضو موش باهي!"], "scratch"),
        (["يزّي من الغلطة هذي!"], [f"يزّي، {d} ما يتخدمش هكّا!", "يزّي، الضو ما يتخدمش هكّا!"], "glitch"),
        (["خويا، الغلطة هذي تتكلف!"], [f"يا خويا، {d} موش لعبة!", "يا خويا، الضو موش لعبة!"], "scratch"),
        (["شوف الغلطة قبل ما تخلّص"], [f"شوف {d} قبل ما تخلّص غالي.", "شوف مليح قبل ما تخلّص غالي."], "glitch"),
        (["بالله ثبّت في الدار!"], [f"بالله ثبّت {d} قبل ما تندم.", "بالله ثبّت في دارك قبل ما تندم."], "scratch"),
        (["توّا تصلّحها ولا تندم غدوة؟"], [f"توّا ثبّت {d} قبل ما تندم.", "توّا تصلّحها ولا تندم غدوة؟"], "glitch"),
        (["ردّ بالك، الضو مش لعب!"], [f"ردّ بالك، {d} مش لعب!", "ردّ بالك، الضو مش لعب!"], "scratch"),
        (["حبّس! ما تخدمش هكّا"], [f"حبّس! {d} عندو قاعدة واضحة.", "حبّس! الضو عندو قاعدة واضحة."], "glitch"),
        (["قبل ما تندم، شوف هذي"], [f"قبل ما تندم، ثبّت {d} مليح.", "قبل ما تندم، شوف الغلطة هذي."], "scratch"),
        (["وقّف! اللّي تعمل فيه غالط"], ["وقّف! اللّي تعمل فيه غالط."], "scratch"),
    ]
    if "الستاغ" in d or any(k in ti.get("topic", "").lower() for k in ("steg", "ستاغ", "ستيغ")):
      bank.insert(0, (["الستاغ قصّت… وشنوّة يصير؟"], ["الستاغ قصّت، ردّ بالك عالفريجيدار!"], "glitch"))
    msa_ht = ["توقّف! ما تفعله خاطئ"]
    msa_vo = ["توقّف! ما تفعله خاطئ تماماً."]

  start = ti.get("seed", 0) % len(bank)
  rotated = bank[start:] + bank[:start]
  chosen = next((item for item in rotated if _norm_opener(item[0][0]) not in used), rotated[0])
  ht_d, vo_d, sfx = chosen

  ht, vo = _texts(ht_d, msa_ht, vo_d, msa_vo)
  anim = topic_visual(ti["icon"], 540, 1020, 82, "red", 0.0, zoom_punch=1.45, shake=0.5)
  anim += [
      {"type": "cross", "x": 540, "y": 1020, "size": 95, "at": 0.25, "dur": 0.22, "zoom_punch": 1.5},
      {"type": "rgb_split", "x": 540, "y": 640, "text": "STOP !", "size": 124, "dx": 16, "dy": 4,
       "at": 0.0, "dur": 0.45, "color": "white", "box": True, "icon": None, "hold": True},
      {"type": "freeze_frame", "at": 0.25, "dur": 0.35, "label": "PAUSE", "badge": "REC",
       "color": "red", "dim": 0.32, "x0": 80, "y0": 380, "x1": 1000, "y1": 1280,
       "scratch": True, "hold_dur": None},
      {"type": "glitch", "at": 0.0, "dur": 0.42, "intensity": 0.9, "color": "yellow",
       "bars": 12, "x0": 80, "y0": 380, "x1": 1000, "y1": 1280, "every": None},
  ]
  return ht, vo, anim, 2.0, sfx, "Pattern interrupt: hard 0.5 s glitch + RGB split + freeze-frame record scratch stops the scroll immediately."


def s_stop_doing(ti):
  d, m = ti["derja"], ti["msa"]
  ht, vo = _texts(["حبّس! ما تعملش هكّا"], ["توقّف! لا تفعل هذا"],
                  [f"حبّس! برشا ناس يغلطو في {d}.", "حبّس! برشا ناس يعملو الغلطة هذي."],
                  [f"توقّف! كثيرون يخطئون في {m}.", "توقّف! كثيرون يرتكبون هذا الخطأ."])
  anim = [{"type": "spark_burst", "cx": 540, "cy": 700, "r": 320, "at": 0.0, "dur": 0.45}]
  anim += [{"type": "stop", "x": 540, "y": 700, "size": 240, "at": 0.0, "dur": 0.3, "zoom_punch": 1.6, "shake": 0.5}]
  anim += topic_visual(ti["icon"], 540, 1120, 75, "grey", 0.25)
  anim += [{"type": "cross", "x": 540, "y": 1120, "size": 80, "at": 0.4, "dur": 0.25},
           {"type": "flash", "at": 0.0, "dur": 0.3, "peak": 0.7}]
  return ht, vo, anim, 2.0, "zap", "Big red STOP sign plus a crossed-out object: the viewer wants to know what not to do."


def s_danger_warning(ti):
  d, m = ti["derja"], ti["msa"]
  ht, vo = _texts(["ردّ بالك! هذي خطيرة"], ["انتبه! هذا خطير"],
                  [f"ردّ بالك! غلطة في {d} تنجّم تضرّك.", "ردّ بالك! الغلطة هذي تنجّم تضرّك."],
                  [f"انتبه! خطأ في {m} قد يؤذيك.", "انتبه! هذا الخطأ قد يؤذيك."])
  anim = [{"type": "spark_burst", "cx": 540, "cy": 760, "r": 370, "r0": 280, "at": 0.0, "dur": 0.5,
           "every": 0.9},
          {"type": "warning", "x": 540, "y": 760, "size": 260, "at": 0.0, "dur": 0.35, "zoom_punch": True,
           "shake": 0.7}]
  anim += topic_visual(ti["icon"], 540, 1150, 72, "red", 0.35, shake=0.3, shake_loop=True)
  anim += [{"type": "flash", "color": "red", "at": 0.0, "dur": 0.3, "peak": 0.5}]
  return ht, vo, anim, 2.2, "alarm", "Glowing warning triangle that shakes: safety risk is the strongest real reason to keep watching."


def _split_icon(icon):
  if icon in ("panel", "ac", "spark"):
    return "socket"
  if icon == "multiplug":
    return {"name": icon, "scale": 1.3}
  if icon in FIXED_SIZE:
    return {"name": icon, "scale": 90 / FIXED_SIZE[icon]}
  return icon


def s_myth_vs_fact(ti):
  d, m = ti["derja"], ti["msa"]
  ht, vo = _texts(["صحيح ولا غالط؟"], ["حقيقة أم خرافة؟"],
                  [f"{d}: صحيح ولا غالط؟", "صحيح ولا غالط؟ خمّم قبل ما تجاوب."],
                  [f"{m}: حقيقة أم خرافة؟", "حقيقة أم خرافة؟ فكّر قبل أن تجيب."])
  ic = _split_icon(ti["icon"])
  anim = [{"type": "split_compare", "x0": 100, "y0": 420, "x1": 980, "y1": 1240, "left_label": "FAUX",
           "right_label": "VRAI", "left_icon": ic, "right_icon": ic, "at": 0.0, "dur": 0.3},
          {"type": "flash", "at": 0.0, "dur": 0.25, "peak": 0.45}]
  return ht, vo, anim, 2.2, "whoosh", "Myth vs fact split screen: viewers stay to see which side they were on. Use only if the body debunks a real myth."


def s_spot_the_mistake(ti):
  d, m = ti["derja"], ti["msa"]
  ht, vo = _texts(["وين الغلطة؟"], ["أين الخطأ؟"],
                  [f"شوف مليح: وين الغلطة في {d}؟", "شوف مليح، تنجّم تلقى الغلطة؟"],
                  [f"انظر جيّداً: أين الخطأ في {m}؟", "انظر جيّداً، هل تجد الخطأ؟"])
  anim = topic_visual(ti["icon"], 520, 820, 110, "white", -0.15, zoom_punch=1.3)
  anim += [{"type": "circle", "cx": 540, "cy": 800, "r": 200, "color": "yellow", "width": 8, "at": 0.1, "dur": 0.35},
           {"type": "wire", "points": [[682, 942], [800, 1060]], "color": "yellow", "width": 16, "at": 0.4,
            "dur": 0.15},
           {"type": "question", "x": 830, "y": 520, "size": 200, "color": "red", "at": 0.35, "dur": 0.2,
            "zoom_punch": 1.8, "bob": True},
           {"type": "flash", "at": 0.0, "dur": 0.3, "peak": 0.6}]
  return ht, vo, anim, 2.0, "pop", "Magnifier over the object: a puzzle makes the viewer look closely (show the mistake right after)."


def s_did_you_know(ti):
  d, m = ti["derja"], ti["msa"]
  ht, vo = _texts(["تعرفها هذي؟"], ["هل كنت تعلم؟"],
                  [f"حاجة صغيرة في {d} تفرّق برشا.", "حاجة صغيرة في الكهرباء تفرّق برشا."],
                  [f"تفصيل صغير في {m} يصنع فرقاً.", "تفصيل صغير يصنع فرقاً كبيراً."])
  anim = [{"type": "spark_burst", "cx": 540, "cy": 740, "r": 330, "at": 0.1, "dur": 0.5, "every": 1.0},
          {"type": "circle", "cx": 540, "cy": 740, "r": 140, "color": "yellow", "fill": 0.18, "width": 3,
           "at": 0.15, "dur": 0.2},
          {"type": "icon", "name": "bulb", "x": 540, "y": 740, "size": 140, "color": "yellow", "at": -0.15,
           "dur": 0.25, "zoom_punch": True}]
  if ti["icon"] != "bulb":
    anim += topic_visual(ti["icon"], 540, 1140, 70, "white", 0.35)
  anim += [{"type": "flash", "color": "yellow", "at": 0.0, "dur": 0.35, "peak": 0.6}]
  return ht, vo, anim, 2.0, "pop", "Light bulb switching on: promises a useful tip, good for non-danger topics."


def s_price_shock(ti):
  d, m = ti["derja"], ti["msa"]
  ht, vo = _texts(["غلطة رخيصة، تخلّصها غالية"], ["خطأ رخيص، ثمن باهظ"],
                  ["توفّر شويّة فلوس اليوم، وتخلّص أكثر غدوة."],
                  ["توفّر قليلاً اليوم وتدفع أكثر غداً."])
  anim = [{"type": "spark_burst", "cx": 540, "cy": 700, "r": 380, "at": 0.05, "dur": 0.45},
          {"type": "price_tag", "x": 540, "y": 700, "s": "??? DT", "size": 120, "at": -0.15, "dur": 0.3,
           "zoom_punch": 1.6, "shake": 0.4},
          {"type": "wire", "points": [[220, 1210], [420, 1080], [580, 1130], [830, 940]], "color": "red",
           "at": 0.25, "dur": 0.3},
          {"type": "line", "points": [[760, 940], [830, 940], [830, 1010]], "color": "red", "width": 8,
           "at": 0.55, "dur": 0.1},
          {"type": "flash", "at": 0.0, "dur": 0.3, "peak": 0.6}]
  return ht, vo, anim, 2.0, "pop", "Price tag with a rising red arrow: cost hits everyone. No real price is shown (??? DT), so nothing is invented."


def s_question(ti):
  d, m = ti["derja"], ti["msa"]
  ht, vo = _texts(["تعرف الجواب؟"], ["هل تعرف الجواب؟"],
                  [f"سؤال على {d}: تعرف الجواب؟", "سؤال بسيط: تعرف الجواب؟ استنّى للآخر."],
                  [f"سؤال عن {m}: هل تعرف الجواب؟", "سؤال بسيط: هل تعرف الجواب؟"])
  anim = [{"type": "spark_burst", "cx": 540, "cy": 760, "r": 380, "r0": 250, "at": 0.05, "dur": 0.45},
          {"type": "question", "x": 540, "y": 760, "size": 520, "at": 0.0, "dur": 0.3, "zoom_punch": 1.6}]
  anim += topic_visual(ti["icon"], 540, 1150, 70, "white", 0.3)
  anim += [{"type": "flash", "at": 0.0, "dur": 0.25, "peak": 0.45}]
  return ht, vo, anim, 2.0, "whoosh", "Huge glowing question mark: an open question keeps viewers until the answer."


def s_countdown_3(ti):
  d, m = ti["derja"], ti["msa"]
  ht, vo = _texts(["ثلاثة حاجات لازم تعرفهم"], ["ثلاثة أشياء يجب أن تعرفها"],
                  [f"ثلاثة حاجات على {d} لازم تعرفهم.", "ثلاثة حاجات لازم تعرفهم."],
                  [f"ثلاثة أشياء عن {m} يجب معرفتها.", "ثلاثة أشياء يجب أن تعرفها."])
  anim = [{"type": "spark_burst", "cx": 540, "cy": 760, "r": 380, "r0": 260, "at": 0.0, "dur": 0.35,
           "every": 0.45},
          {"type": "countdown", "x": 540, "y": 760, "from": 3, "step": 0.45, "size": 380, "at": 0.0}]
  anim += topic_visual(ti["icon"], 540, 1160, 70, "white", 0.2)
  return ht, vo, anim, 1.8, "pop", "Fast 3-2-1 countdown: matches the '3 things' format and promises a short list."


BUILDERS = {"pattern_interrupt": s_pattern_interrupt, "stop_doing": s_stop_doing,
            "danger_warning": s_danger_warning, "myth_vs_fact": s_myth_vs_fact,
            "spot_the_mistake": s_spot_the_mistake, "did_you_know": s_did_you_know, "price_shock": s_price_shock,
            "question": s_question, "countdown_3": s_countdown_3}


# ------------------------------------------------------------------ ranking

def _styles_for_keyword(s):
  s = str(s).lower()
  return [st for keys, st in KEYWORD_TO_STYLE if any(k in s for k in keys)]


def _count(v):
  try:
    c = float(v or 0)
  except (TypeError, ValueError):
    return 0.0
  return c if c > 0 and c == c and c != float("inf") else 0.0


def _dicts(v):
  return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


def trend_scores(trends):
  """style -> (score 0..1, short explanation) from a trends.py dict (bad input = no trends)."""
  out = {s: [0.0, []] for s in STYLES}
  if not isinstance(trends, dict):
    return out
  pats = _dicts(trends.get("hook_patterns"))
  total = sum(_count(p.get("count")) for p in pats)
  for p in pats:
    cnt = _count(p.get("count"))
    if not cnt or not total:
      continue
    pid = str(p.get("pattern_id") or "")
    weights = PATTERN_TO_STYLE.get(pid) or {s: 1.0 for s in _styles_for_keyword(pid)}
    for st, w in weights.items():
      out[st][0] += w * cnt / total
      out[st][1].append(f"{pid} x{cnt:g}")
  tags = _dicts(trends.get("hashtags"))
  ttotal = sum(_count(h.get("count")) for h in tags)
  for h in tags:
    cnt = _count(h.get("count"))
    if not cnt or not ttotal:
      continue
    for st in _styles_for_keyword(h.get("tag", "")):
      out[st][0] += 0.3 * cnt / ttotal
      out[st][1].append(f"{h.get('tag')} x{cnt:g}")
  return out


def rank_styles(topic_ar, trends=None):
  low = (topic_ar or "").lower()
  ts = trend_scores(trends)
  ranked = []
  for st in STYLES:
    score = PRIOR[st]
    notes = []
    if st == "danger_warning" and any(w in low for w in DANGER_WORDS):
      score += 0.15
      notes.append("topic is a safety risk")
    if st == "price_shock" and any(w in low for w in MONEY_WORDS):
      score += 0.25
      notes.append("topic is about money")
    tscore, tnotes = ts[st]
    score += 1.5 * tscore
    if tnotes:
      notes.append("trending: " + ", ".join(tnotes[:3]))
    ranked.append((round(score, 3), st, notes))
  ranked.sort(key=lambda r: -r[0])
  return ranked


def build(style, topic_ar, used_openers=None):
  if style not in BUILDERS:
    raise ValueError(f"unknown hook style {style!r}; choose from {', '.join(STYLES)}")
  ht, vo, anim, duration, sfx, why = BUILDERS[style](topic_info(topic_ar, used_openers=used_openers))
  return {"style": style, "why": why, "hook_text": ht, "voice": vo, "anim": anim, "duration": duration,
          "sfx": sfx}


ORDINALS = ("الأولى", "الثانية", "الثالثة", "الرابعة", "الخامسة", "الأول", "الثاني", "الثالث", "الرابع", "الخامس")


def body_points(script):
  """Number of point scenes ("الأولى: ...", "الثانية: ...") in the script body (hook excluded)."""
  body = [sc for sc in (script or {}).get("scenes", []) if isinstance(sc, dict) and not sc.get("hook")]
  return sum(1 for sc in body if str(sc.get("title", "")).strip().startswith(ORDINALS))


def allowed_styles(script):
  """Styles whose promise the script body keeps. Without a script every style is allowed.
  countdown_3 needs exactly 3 point scenes; myth_vs_fact needs "myth": true in script.json."""
  if not isinstance(script, dict):
    return set(STYLES)
  ok = set(STYLES)
  if body_points(script) != 3:
    ok.discard("countdown_3")
  if not script.get("myth"):
    ok.discard("myth_vs_fact")
  return ok


def propose(topic_ar, trends=None, n=3, language="derja", script=None, script_path=None):
  """Top-n hook proposals for an Arabic topic, ranked by trends (if given) and topic fit.
  Pass the script dict to drop styles the body cannot back (see allowed_styles), and
  script_path to avoid repeating a same-day sibling video's hook opener."""
  if language not in ("derja", "msa"):
    raise ValueError("language must be 'derja' or 'msa'")
  ok = allowed_styles(script)
  used = used_openers_in_day(script_path)
  ranked = [r for r in rank_styles(topic_ar, trends) if r[1] in ok]
  out = []
  for score, st, notes in ranked[:max(1, min(n, len(ranked)))]:
    p = build(st, topic_ar, used_openers=used)
    p["id"] = len(out) + 1
    p["score"] = score
    p["language"] = language
    if notes:
      p["why"] += " (" + "; ".join(notes) + ")"
    out.append(p)
  return out


# ------------------------------------------------------------------ apply

def _project_language(script_path):
  for d in Path(script_path).resolve().parents:
    cfg = d / "config.json"
    if cfg.exists() or (d / "shorts.py").exists():
      try:
        return json.loads(cfg.read_text()).get("language") or "derja"
      except (OSError, ValueError):
        return "derja"
  return "derja"


def hook_scene(proposal, language="derja"):
  lang = language if language in ("derja", "msa") else "derja"

  def pick(v):
    if isinstance(v, dict):
      return v.get(lang) or v.get("derja") or v.get("msa") or ""
    return v or ""

  sfx = proposal.get("sfx")
  return {"hook": True, "hook_style": proposal.get("style"), "voice": pick(proposal.get("voice")),
          "hook_text": pick(proposal.get("hook_text")), "anim": proposal.get("anim") or [],
          "sfx": sfx if sfx in SFX else None, "anim_seconds": 4,
          "duration": float(proposal.get("duration") or 2.0),
          "hook_i18n": {"hook_text": proposal.get("hook_text"), "voice": proposal.get("voice")}}


def pick_proposal(props, pick=None):
  """Select a proposal by 1-based int, style name, or default ('pattern_interrupt' else first)."""
  if not props:
    raise ValueError("no hook proposals available")
  if pick is None or str(pick).strip().lower() == "default":
    for p in props:
      if p.get("style") == DEFAULT_STYLE:
        return p
    return props[0]
  if isinstance(pick, int) or (isinstance(pick, str) and pick.strip().isdigit()):
    idx = int(pick)
    if not 1 <= idx <= len(props):
      raise ValueError(f"--pick {idx} out of range 1..{len(props)}")
    return props[idx - 1]
  name = str(pick).strip().lower()
  for p in props:
    if str(p.get("style", "")).lower() == name:
      return p
  raise ValueError(f"unknown hook pick {pick!r}; pass 1..{len(props)}, 'default', or a style name")


def apply(script_path, proposal, language="derja"):
  """Writes proposal as scene 0 of script.json (replacing any existing hook scene)."""
  path = Path(script_path)
  script = json.loads(path.read_text(encoding="utf-8"))
  scenes = [s for s in script.get("scenes", []) if not s.get("hook")]
  script["scenes"] = [hook_scene(proposal, language)] + scenes
  path.write_text(json.dumps(script, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
  return script


# ------------------------------------------------------------------ CLI

def _load_trends(p):
  if not p:
    return None
  try:
    data = json.loads(Path(p).read_text(encoding="utf-8"))
  except (OSError, ValueError) as e:
    print(f"warning: cannot read trends {p}: {e}; ranking without trends", file=sys.stderr)
    return None
  if not isinstance(data, dict):
    print(f"warning: trends {p} is not a JSON object; ranking without trends", file=sys.stderr)
    return None
  return data


def _load_script(p):
  try:
    data = json.loads(Path(p).read_text(encoding="utf-8"))
  except (OSError, ValueError) as e:
    sys.exit(f"cannot read script {p}: {e}")
  if not isinstance(data, dict):
    sys.exit(f"{p}: not a script.json object")
  return data


def _print_human(props, language):
  for p in props:
    print(f"[{p['id']}] {p['style']}  score={p['score']}  {p['duration']}s  sfx={p['sfx']}")
    print(f"    on screen: {p['hook_text'][language]}")
    print(f"    voice:     {p['voice'][language]}")
    print(f"    why:       {p['why']}")


def main(argv=None):
  ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
  sub = ap.add_subparsers(dest="cmd", required=True)
  pp = sub.add_parser("propose", help="print hook proposals for a topic")
  pp.add_argument("topic")
  pp.add_argument("--trends")
  pp.add_argument("--script", help="script.json: drops styles its body cannot back")
  pp.add_argument("--n", type=int, default=3)
  pp.add_argument("--language", choices=("derja", "msa"), default="derja")
  pp.add_argument("--json", action="store_true", help="print a JSON list")
  pp.add_argument("--out", help="also write the JSON list here (e.g. videos/.../hooks.json)")
  pa = sub.add_parser("apply", help="insert a hook as scene 0 of script.json")
  pa.add_argument("script")
  pa.add_argument("--pick", default="default", help="1-based proposal number, style name, or 'default' (pattern_interrupt)")
  pa.add_argument("--from", dest="src", help="hooks.json written by propose")
  pa.add_argument("--trends")
  pa.add_argument("--n", type=int, default=3)
  pa.add_argument("--language", choices=("derja", "msa"))
  a = ap.parse_args(argv)

  if a.cmd == "propose":
    props = propose(a.topic, _load_trends(a.trends), a.n, a.language,
                    _load_script(a.script) if a.script else None, script_path=a.script)
    if a.out:
      Path(a.out).write_text(json.dumps(props, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if a.json:
      print(json.dumps(props, ensure_ascii=False, indent=2))
    else:
      _print_human(props, a.language)
    return 0

  script = _load_script(a.script)
  lang = a.language or _project_language(a.script)
  if a.src:
    try:
      data = json.loads(Path(a.src).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
      sys.exit(f"cannot read {a.src}: {e}")
    props = data.get("proposals", []) if isinstance(data, dict) else data
    if not isinstance(props, list):
      sys.exit(f"{a.src}: expected a JSON list of proposals")
  else:
    want_n = max(a.n, int(a.pick) if str(a.pick).isdigit() else len(STYLES))
    props = propose(script.get("topic", ""), _load_trends(a.trends), want_n, lang, script, script_path=a.script)
  try:
    p = pick_proposal(props, a.pick)
  except ValueError as e:
    sys.exit(str(e))
  apply(a.script, p, lang)
  print(f"{a.script}: hook '{p['style']}' ({lang}) set as scene 1")
  return 0


if __name__ == "__main__":
  sys.exit(main())

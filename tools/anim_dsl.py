#!/usr/bin/env python3
"""Data-driven 3Blue1Brown-style scenes: describe a scene in JSON, get a 9:16 clip.

This lets an agent create new videos without writing drawing code. A scene's "anim"
field is a list of elements; each element appears at time "at" and draws over "dur" s.

Canvas: 1080 x 1920. Keep drawings inside y 380..1280 (title above, captions below).
Colors: blue, green, red, yellow, white, grey, copper, alu (or [r, g, b] 0..1).

Element types (all coordinates in px; at/dur in seconds; optional keys in brackets):
  panel     x0 y0 x1 y1 [rows=2 cols=5 filled=10 highlight=None empty_glow=0]
  wire      points=[[x,y],...] color [width=7 flow=false earth=false]
  line      points color [width=5 dashed=false]           (no glow, no flow)
  rect      x0 y0 x1 y1 color [fill=0 radius=12 width=5]
  circle    cx cy r color [fill=0 width=5]
  disk      cx cy r color                                  (filled, grows in)
  text      s x y [size=60 color=white bold=false italic=true]   French Latin only (no English)
  formula   parts=[["I",false],["1",true],[" = I",false],["2",true]] x y [size color]
  check     x y [size=45]
  cross     x y [size=45]
  dimension x y0 y1 label [color=red label_side=left]     vertical arrow from y0 up to y1
  pulse     cx cy [color=green]                            expanding rings (loops)
  icon      name x y [size color]  name in: bulb socket plate washer shower person
            ground ac breaker breaker_off multiplug spark sink cupboard heater
  big       s x y [size=110 color=yellow]                  big bold number/word (French Latin)

Hook ("snapshot") elements, for the 1.5-2.5 s attention scene that opens a video. Here x/y
is the CENTER of the drawing. All are fully visible by ~0.6 s (defaults):
  flash     [color=white at dur=0.35 peak=0.85]                full-frame flash that fades out
                                                               (put it LAST so it covers everything)
  warning   x y [size=230 color=yellow pulse=true]             glowing triangle with "!"
  stop      x y [size=210 text="STOP" text_size]               red octagon with a Latin word
  question  x y [size=460 color=yellow s="?" bob=true italic=false]  huge glowing "?"
  countdown x y [from=3 step=0.5 size=320 color=yellow end=None]     3-2-1 numerals with a sweeping
                                                               ring; after 1 shows "end" (Latin) or holds 1
  split_compare [x0=100 y0=420 x1=980 y1=1240 left_label right_label left_icon right_icon
            label_size=66 vs=true]                             left red panel with a cross, right green
                                                               panel with a check; *_icon = icon name or
                                                               {"name":..,"size":..,"color":..,"scale":..}
  spark_burst cx cy [r=280 n=16 r0 color=yellow dur=0.5 every=None]  radial sparks (every = repeat period)
  price_tag x y [s="999 DT" size=96 color=yellow text_color=white angle=-8 strike=false]
  bolt      x y [size=220 color=yellow]                        glowing lightning bolt (flickers)
  glitch    [at=0.0 dur=0.45 intensity=0.85 color=yellow bars=12 x0=80 y0=380 x1=1000 y1=1280 every=None]
                                                               hard digital glitch bars, scanline tear &
                                                               clipped stage flash (never touches hook band)
  rgb_split x y [text="" size=120 dx=14 dy=3 at=0.0 dur=0.5 color=white box=true icon=None hold=true]
                                                               chromatic cyan/red split offset label/box/icon;
                                                               shakes during at..at+dur, locks when hold=true
  freeze_frame [at=0.25 dur=0.4 label="PAUSE" badge="REC" color=red dim=0.35 x0=80 y0=380 x1=1000 y1=1280
                scratch=true hold_dur=None]                    sudden record-scratch visual lock with dimmed
                                                               freeze wash, corner reticle & diagonal needle pulse

Modifier keys, usable on ANY element (old ones too):
  shake       0.0-1.0       jitter (translate + small rotation), decays over shake_dur (0.8 s);
                            "shake_loop": true keeps a light tremble afterwards
  zoom_punch  true | 1.6    scales from 1.4 (or the given number) to 1.0 with ease-out over
                            punch_dur (0.35 s), starting at "at"
  scale       1.8           static scale around the anchor (e.g. to enlarge fixed-size icons
                            like shower, breaker, ground, multiplug)
  anchor      [x, y]        center for shake/zoom (default: the element's x/y, cx/cy, box center
                            or points mean)

Arabic text never goes here: titles and captions are added by shorts.py.
Technical labels MUST be in French (never English), matching Tunisian usage (e.g. FRIGO, FOUR,
PLAQUE, INSTALLATION, GAINE, BOÎTE, DÉTECTEUR, MINUTERIE, VA-ET-VIENT, 1 LIGNE, 3 LIGNES).
Common English technical terms are automatically normalized to French at render time.
"""

import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import anim_3b1b as A  # noqa: E402
import anim_styles as S  # noqa: E402
import anim_topics as T  # noqa: E402

COLORS = {"blue": A.BLUE, "green": A.GREEN, "red": A.RED, "yellow": A.YELLOW, "white": A.WHITE,
          "grey": A.GREY, "gray": A.GREY, "copper": T.COPPER, "alu": T.ALU}

# Multi-word phrases first, then single words: Tunisian viewers expect French technical labels.
FRENCH_TERMS = [
    ("tape in wall", "scotch dans mur"),
    ("water heater", "chauffe-eau"),
    ("washing machine", "lave-linge"),
    ("circuit breaker", "disjoncteur"),
    ("junction box", "boîte"),
    ("power panel", "tableau"),
    ("earth wire", "terre"),
    ("space ok", "espace ok"),
    ("auto on / off", "auto"),
    ("on / off", "marche / arrêt"),
    ("2-way", "va-et-vient"),
    ("in wall", "dans mur"),
    ("refrigerator", "frigo"),
    ("fridge", "frigo"),
    ("cooktop", "plaque"),
    ("cooker", "plaque"),
    ("stove", "plaque"),
    ("oven", "four"),
    ("washer", "lave-linge"),
    ("conduits", "gaines"),
    ("conduit", "gaine"),
    ("boxes", "boîtes"),
    ("box", "boîte"),
    ("sensor", "détecteur"),
    ("detector", "détecteur"),
    ("timer", "minuterie"),
    ("switch", "inter"),
    ("push", "poussoir"),
    ("breaker", "disjoncteur"),
    ("panel", "tableau"),
    ("sockets", "prises"),
    ("socket", "prise"),
    ("outlets", "prises"),
    ("outlet", "prise"),
    ("plug", "prise"),
    ("multiplug", "multiprise"),
    ("wires", "câbles"),
    ("wire", "câble"),
    ("cable", "câble"),
    ("ground", "terre"),
    ("earth", "terre"),
    ("heater", "chauffe-eau"),
    ("bathroom", "salle de bain"),
    ("shower", "douche"),
    ("kitchen", "cuisine"),
    ("lines", "lignes"),
    ("line", "ligne"),
    ("wall", "mur"),
    ("tape", "scotch"),
    ("buried", "cachée"),
    ("hidden", "cachée"),
    ("access", "accès"),
    ("full", "pleine"),
    ("space", "espace"),
    ("myth", "faux"),
    ("fact", "vrai"),
    ("wrong", "faux"),
    ("right", "vrai"),
    ("safe", "sûr"),
    ("light", "lumière"),
    ("bulb", "ampoule"),
    ("stairs", "escalier"),
    ("hallway", "couloir"),
    ("meter", "compteur"),
    ("solar", "solaire"),
    ("install", "installation"),
    ("on", "marche"),
    ("off", "arrêt"),
    ("sw", "int"),
]

_FRENCH_PATTERNS = [
    (re.compile(r"(?<![A-Za-zÀ-ÿ0-9])" + re.escape(src) + r"(?![A-Za-zÀ-ÿ0-9])", re.IGNORECASE), dst)
    for src, dst in FRENCH_TERMS
]


def _match_case(sample, replacement):
  if sample.isupper():
    return replacement.upper()
  if sample[:1].isupper() and sample[1:].islower():
    return replacement[:1].upper() + replacement[1:]
  return replacement


def to_french_label(s):
  """Normalize English technical animation labels to French while preserving case."""
  out = str(s)
  for pat, dst in _FRENCH_PATTERNS:
    out = pat.sub(lambda m, d=dst: _match_case(m.group(0), d), out)
  return out


def check_english_labels(elements):
  """Return list of (original, french) pairs for any anim labels normalized to French."""
  found = []
  for e in elements or []:
    for key in ("s", "label", "text", "left_label", "right_label"):
      val = e.get(key)
      if isinstance(val, str) and val.strip():
        fr = to_french_label(val)
        if fr != val:
          found.append((val, fr))
  return found


def col(c, default="white"):
  c = c if c is not None else default
  if isinstance(c, (list, tuple)):
    return tuple(c)
  return COLORS.get(str(c).lower(), A.WHITE)


def pts(p):
  return [tuple(x) for x in p]


def _sink(cv, x, y, s, color, a):
  cv.stroke(A.arc_pts(x, y, s, 0, 180), color, 5, a)
  cv.stroke([(x - s, y), (x + s, y)], color, 5, a)
  cv.stroke([(x + s * 0.6, y), (x + s * 0.6, y - s * 0.8), (x + s * 0.1, y - s * 0.8)], color, 5, a)


def _cupboard(cv, x, y, s, color, a):
  cv.stroke(A.rect_pts(x - s, y - s * 0.9, x + s, y + s * 0.9, 8), color, 5, a)
  cv.stroke([(x, y - s * 0.9), (x, y + s * 0.9)], color, 4, a)
  cv.stroke(A.rect_pts(x - s * 0.2, y, x + s * 0.2, y + s * 0.3, 4), A.YELLOW, 4, a)


def _heater(cv, x, y, s, color, a):
  cv.stroke(A.rect_pts(x - s * 0.6, y - s, x + s * 0.6, y + s, s * 0.4), color, 6, a)
  T.circle(cv, x, y - s * 0.1, s * 0.3, color, 4, a, glow=False)


def draw_icon(cv, t, e, a):
  n, x, y = e["name"], e["x"], e["y"]
  s = e.get("size", 60)
  c = col(e.get("color"))
  if n == "bulb":
    T.bulb(cv, x, y, s, c, a)
  elif n == "socket":
    T.socket_icon(cv, x, y, s, c, a)
  elif n == "plate":
    T.plate(cv, x, y, s, c, a)
  elif n == "washer":
    T.washer(cv, x, y, s, c, a)
  elif n == "shower":
    T.shower(cv, x, y, a, t)
  elif n == "person":
    T.person(cv, x, y, s, c, a)
  elif n == "ground":
    T.ground_sym(cv, x, y, c, a)
  elif n == "ac":
    T.ac_unit(cv, x, y, s * 6, a, t, air=e.get("air", True))
  elif n in ("breaker", "breaker_off"):
    T.breaker(cv, x, y, n == "breaker_off", c, a)
  elif n == "multiplug":
    T.multiplug(cv, x, y, a, hot=e.get("hot", 0), t=t)
  elif n == "spark":
    T.spark(cv, x, y, s, a, t)
  elif n == "sink":
    _sink(cv, x, y, s, c, a)
  elif n == "cupboard":
    _cupboard(cv, x, y, s, c, a)
  elif n == "heater":
    _heater(cv, x, y, s, c, a)
  else:
    raise ValueError(f"unknown icon {n}")


# ------------------------------------------------------------------ hook ("snapshot") elements
# Punchy elements for the 1.5-2.5 s attention hook that opens every video. Their x/y is the
# CENTER of the drawing (unlike "text"/"big" where y is the baseline).

HOOK_TYPES = ("flash", "warning", "stop", "question", "countdown", "split_compare",
              "spark_burst", "price_tag", "bolt", "glitch", "rgb_split", "freeze_frame")
SELF_TIMED = ("pulse", "flash", "countdown", "spark_burst", "glitch", "rgb_split", "freeze_frame")


def ease_out(x):
  x = max(0.0, min(1.0, x))
  return 1 - (1 - x) ** 3


def _hash01(k, salt=0.0):
  v = math.sin(k * 12.9898 + salt * 78.233) * 43758.5453
  return v - math.floor(v)


def anchor(e):
  """Center used by shake / zoom_punch (override with "anchor": [x, y])."""
  if "anchor" in e:
    return tuple(e["anchor"])
  if "x" in e and "y" in e:
    if e.get("type") == "icon" and e.get("name") == "multiplug":
      return (e["x"] + 130, e["y"] + 35)
    return (e["x"], e["y"])
  if "cx" in e and "cy" in e:
    return (e["cx"], e["cy"])
  if all(k in e for k in ("x0", "y0", "x1", "y1")):
    return ((e["x0"] + e["x1"]) / 2, (e["y0"] + e["y1"]) / 2)
  if e.get("points"):
    P = e["points"]
    return (sum(p[0] for p in P) / len(P), sum(p[1] for p in P) / len(P))
  return (A.W / 2, 830)


def _transform(cv, t, e):
  """Applies the "shake" / "zoom_punch" / "scale" modifiers. Returns True if a transform was pushed."""
  at = e.get("at", 0.0)
  sh, zp = e.get("shake", 0) or 0, e.get("zoom_punch", False)
  base = float(e.get("scale", 1.0) or 1.0)
  if (not sh and not zp and base == 1.0) or (t < at and base == 1.0):
    return False
  ax, ay = anchor(e)
  dx = dy = rot = 0.0
  scale = base
  if sh and t >= at:
    u = t - at
    sd = e.get("shake_dur", 0.8)
    decay = max(0.0, 1 - u / sd) if sd > 0 else 1.0
    decay = max(decay, 0.25 if e.get("shake_loop") else 0.0)
    amp = 26 * float(sh) * decay
    dx = amp * (math.sin(t * 61.0) * 0.7 + math.sin(t * 97.0 + 1.3) * 0.3)
    dy = amp * (math.sin(t * 73.0 + 0.7) * 0.7 + math.sin(t * 89.0 + 2.1) * 0.3)
    rot = math.radians(3.0 * float(sh) * decay * math.sin(t * 53.0))
  if zp and t >= at:
    z0 = 1.4 if zp is True else float(zp)
    scale *= z0 + (1 - z0) * ease_out((t - at) / e.get("punch_dur", 0.35))
  if not dx and not dy and not rot and scale == 1.0:
    return False
  c = cv.c
  c.save()
  c.translate(ax + dx, ay + dy)
  c.rotate(rot)
  c.scale(scale, scale)
  c.translate(-ax, -ay)
  return True


def _poly(cx, cy, r, n, a0):
  P = [(cx + r * math.cos(math.radians(a0 + 360 * k / n)), cy + r * math.sin(math.radians(a0 + 360 * k / n)))
       for k in range(n)]
  return P + [P[0]]


def _ctext(cv, s, x, y, size, color, a, bold=True, italic=False, raw_color=False):
  """Text vertically centered on y (cv.text puts y on the baseline)."""
  import cairo
  c = cv.c
  spec = getattr(cv, "spec", {})
  if spec.get("uppercase_labels"):
    s = str(s).upper()
  font = getattr(cv, "font_family", A.SERIF)
  use_italic = False if spec.get("force_upright") else italic
  use_bold = True if getattr(cv, "style_slug", "") in ("swiss-poster", "transit-map", "pixel-quest") else bold
  c.select_font_face(font, cairo.FONT_SLANT_ITALIC if use_italic else cairo.FONT_SLANT_NORMAL,
                     cairo.FONT_WEIGHT_BOLD if use_bold else cairo.FONT_WEIGHT_NORMAL)
  c.set_font_size(size)
  _, yb, _, th, _, _ = c.text_extents(s)
  if hasattr(cv, "map_color"):
    cv.text(s, x, y - yb - th / 2, size, color, a, italic=italic, bold=bold, raw_color=raw_color)
  else:
    cv.text(s, x, y - yb - th / 2, size, color, a, italic=italic, bold=bold)


def _text_width(cv, s, size, bold=True):
  import cairo
  c = cv.c
  spec = getattr(cv, "spec", {})
  if spec.get("uppercase_labels"):
    s = str(s).upper()
  font = getattr(cv, "font_family", A.SERIF)
  use_bold = True if getattr(cv, "style_slug", "") in ("swiss-poster", "transit-map", "pixel-quest") else bold
  c.select_font_face(font, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if use_bold else cairo.FONT_WEIGHT_NORMAL)
  c.set_font_size(size)
  return c.text_extents(s)[2]


def _halo(cv, x, y, r, color, a):
  if hasattr(cv, "halo"):
    cv.halo(x, y, r, color, a)
    return
  import cairo
  g = cairo.RadialGradient(x, y, 0, x, y, r)
  g.add_color_stop_rgba(0, *color, 0.22 * a)
  g.add_color_stop_rgba(1, *color, 0)
  cv.c.set_source(g)
  cv.c.arc(x, y, r, 0, 2 * math.pi)
  cv.c.fill()


def draw_flash(cv, t, e):
  at, dur = e.get("at", 0.0), e.get("dur", 0.35)
  if t < at or t > at + dur:
    return
  a = e.get("peak", 0.85) * (1 - (t - at) / dur) ** 2
  cv.c.rectangle(0, 0, A.W, A.H)
  raw_c = e.get("color")
  fc = (1.0, 1.0, 1.0) if (raw_c is None or str(raw_c).lower() == "white") else (
      cv.map_color(col(raw_c, "white")) if hasattr(cv, "map_color") else col(raw_c, "white"))
  cv.c.set_source_rgba(*fc, a)
  cv.c.fill()


def draw_warning(cv, t, e, p):
  x, y, s = e["x"], e["y"], e.get("size", 230)
  c = col(e.get("color"), "yellow")
  tri = _poly(x, y + s * 0.12, s, 3, -90)
  _halo(cv, x, y, s * 1.5, c, p)
  cv.fill(tri, c, 0.13 * p)
  cv.stroke(tri, c, max(8, s * 0.07), 1.0, p=p)
  a = A.prog(t, e.get("at", 0) + e.get("dur", 0.6) * 0.5, 0.2)
  cv.stroke([(x, y - s * 0.32), (x, y + s * 0.2)], c, max(8, s * 0.1), a)
  cv.dot(x, y + s * 0.42, max(6, s * 0.065), c, a)
  if e.get("pulse", True) and p >= 1:
    ph = ((t - e.get("at", 0)) * 1.2) % 1
    cv.stroke(_poly(x, y + s * 0.12, s * (1.05 + 0.35 * ph), 3, -90), c, 4, (1 - ph) * 0.6, glow=False)


def draw_stop(cv, t, e, p):
  x, y, s = e["x"], e["y"], e.get("size", 210)
  octo = _poly(x, y, s, 8, 22.5)
  _halo(cv, x, y, s * 1.6, A.RED, p)
  cv.fill(octo, A.RED, 0.92 * p)
  cv.stroke(octo, A.RED, 8, 1.0, p=p)
  on_red = getattr(cv, "on_accent_color", A.WHITE)
  if hasattr(cv, "map_color"):
    cv.stroke(_poly(x, y, s * 0.88, 8, 22.5), on_red, max(5, s * 0.035), p, glow=False, raw_color=True)
  else:
    cv.stroke(_poly(x, y, s * 0.88, 8, 22.5), A.WHITE, max(5, s * 0.035), p, glow=False)
  label = to_french_label(e.get("text", "STOP"))
  size = e.get("text_size", s * 0.5)
  w = _text_width(cv, label, size)
  if w > s * 1.45:
    size *= s * 1.45 / w
  _ctext(cv, label, x, y, size, on_red, A.prog(t, e.get("at", 0) + 0.1, 0.25), raw_color=True)


def draw_question(cv, t, e, p):
  x, y, s = e["x"], e["y"], e.get("size", 460)
  c = col(e.get("color"), "yellow")
  bob = 10 * math.sin((t - e.get("at", 0)) * 3.0) if e.get("bob", True) else 0
  _halo(cv, x, y, s * 0.75, c, p)
  _ctext(cv, e.get("s", "?"), x, y + bob, s, c, p, bold=True, italic=e.get("italic", False))


def draw_countdown(cv, t, e):
  at = e.get("at", 0.0)
  if t < at:
    return
  x, y, s = e["x"], e["y"], e.get("size", 320)
  c = col(e.get("color"), "yellow")
  start, step = int(e.get("from", 3)), e.get("step", 0.5)
  idx = int((t - at) / step)
  n = start - idx
  end = e.get("end")
  if n < 1:
    if end is None:
      n, u = 1, 1.0
    else:
      u = min(1.0, (t - at - start * step) / step)
      label = str(end)
      sc = 1.4 - 0.4 * ease_out(u / 0.35)
      cv.c.save(); cv.c.translate(x, y); cv.c.scale(sc, sc); cv.c.translate(-x, -y)
      _ctext(cv, label, x, y, s, c, 1.0)
      cv.c.restore()
      return
  else:
    u = (t - at - idx * step) / step
  r = s * 0.62
  cv.stroke(A.arc_pts(x, y, r, -90, 270, 72), A.GREY, 4, 0.35, glow=False)
  cv.stroke(A.arc_pts(x, y, r, -90, -90 + 360 * u, 72), c, 9, 1.0)
  sc = 1.5 - 0.5 * ease_out(u / 0.3)
  cv.c.save(); cv.c.translate(x, y); cv.c.scale(sc, sc); cv.c.translate(-x, -y)
  _ctext(cv, str(n), x, y, s * 0.8, c, min(1.0, 0.6 + u * 6))
  cv.c.restore()


def draw_split_compare(cv, t, e, p):
  x0, y0, x1, y1 = e.get("x0", 100), e.get("y0", 420), e.get("x1", 980), e.get("y1", 1240)
  at, dur = e.get("at", 0.0), e.get("dur", 0.35)
  gap = 36
  xm = (x0 + x1) / 2
  sides = ((x0, xm - gap / 2, A.RED, -1, "left"), (xm + gap / 2, x1, A.GREEN, 1, "right"))
  for i, (a0, a1, c, sgn, key) in enumerate(sides):
    pp = A.prog(t, at + i * 0.08, dur)
    if pp <= 0:
      continue
    off = sgn * (1 - ease_out(pp)) * 260
    R = A.rect_pts(a0 + off, y0, a1 + off, y1, 22)
    cv.fill(R, c, 0.08 * pp)
    cv.stroke(R, c, 6, pp)
    cx = (a0 + a1) / 2 + off
    mark = A.prog(t, at + dur + i * 0.12, 0.3)
    if key == "left":
      A.red_x(cv, cx, y0 + 115, 55, mark)
    else:
      T.check(cv, cx, y0 + 115, 60, mark)
    icon = e.get(key + "_icon")
    if icon:
      ie = dict(icon) if isinstance(icon, dict) else {"name": icon}
      ie.setdefault("x", cx)
      ie.setdefault("y", (y0 + y1) / 2 + 20)
      ie.setdefault("size", 90)
      ie.setdefault("color", "red" if key == "left" else "green")
      if ie["name"] == "multiplug":
        ie["x"] -= 130
      ie.update({"type": "icon", "at": at + i * 0.08, "dur": dur})
      draw(cv, t, ie)
    label = e.get(key + "_label")
    if label:
      label = to_french_label(label)
      size = e.get("label_size", 66)
      w = _text_width(cv, label, size)
      if w > (a1 - a0) - 40:
        size *= ((a1 - a0) - 40) / w
      _ctext(cv, label, cx, y1 - 80, size, c, mark)
  if e.get("vs", True):
    a = A.prog(t, at + dur, 0.25)
    T.disk(cv, xm, (y0 + y1) / 2, 44, A.BG, a)
    T.circle(cv, xm, (y0 + y1) / 2, 44, A.WHITE, 4, a, glow=False)
    _ctext(cv, "vs", xm, (y0 + y1) / 2 - 4, 48, A.WHITE, a, bold=False, italic=True)


def draw_spark_burst(cv, t, e):
  at, dur = e.get("at", 0.0), e.get("dur", 0.5)
  if t < at:
    return
  every = e.get("every")
  u = (t - at) / dur
  rep = 0
  if every:
    rep = int((t - at) / every)
    u = ((t - at) % every) / dur
  if u > 1:
    return
  x, y, r = e["cx"], e["cy"], e.get("r", 280)
  n = e.get("n", 16)
  c = col(e.get("color"), "yellow")
  head = ease_out(u)
  a = 1 - u
  for k in range(n):
    ang = 2 * math.pi * (k + 0.35 * _hash01(k, rep)) / n
    L = r * (0.65 + 0.35 * _hash01(k, rep + 7))
    r0 = e.get("r0", r * 0.22)
    hr = r0 + (L - r0) * head
    tr = r0 + (L - r0) * max(0.0, head - 0.45)
    ca, sa = math.cos(ang), math.sin(ang)
    cv.stroke([(x + tr * ca, y + tr * sa), (x + hr * ca, y + hr * sa)], c, 6, a)
    cv.dot(x + hr * ca, y + hr * sa, 5, c, a)
  if u < 0.35:
    center_c = c if getattr(cv, "light", False) else A.WHITE
    cv.dot(x, y, r * 0.12 * (1 - u / 0.35), center_c, 1 - u / 0.35)


def draw_price_tag(cv, t, e, p):
  x, y = e["x"], e["y"]
  s = to_french_label(e.get("s", "999 DT"))
  size = e.get("size", 96)
  c = col(e.get("color"), "yellow")
  tw = _text_width(cv, s, size)
  h = size * 1.55
  w = tw + size * 0.9 + h * 0.5
  cc = cv.c
  cc.save()
  cc.translate(x, y)
  cc.rotate(math.radians(e.get("angle", -8)))
  cc.translate(-x, -y)
  xl, xr = x - w / 2, x + w / 2
  body = [(xl, y), (xl + h * 0.5, y - h / 2), (xr, y - h / 2), (xr, y + h / 2), (xl + h * 0.5, y + h / 2), (xl, y)]
  _halo(cv, x, y, w * 0.7, c, p)
  cv.fill(body, c, 0.14 * p)
  cv.stroke(body, c, 7, 1.0, p=p)
  T.circle(cv, xl + h * 0.32, y, h * 0.09, c, 4, p, glow=False)
  cv.stroke([(xl + h * 0.32 - h * 0.09, y), (xl - h * 0.25, y - h * 0.15), (xl - h * 0.55, y - h * 0.6)],
            A.GREY, 3, p, glow=False)
  _ctext(cv, s, x + h * 0.25, y, size, e.get("text_color") and col(e["text_color"]) or A.WHITE,
         A.prog(t, e.get("at", 0) + 0.15, 0.25))
  if e.get("strike"):
    sp = A.prog(t, e.get("at", 0) + e.get("dur", 0.6) + 0.1, 0.25)
    cv.stroke([(xl + h * 0.4, y + h * 0.3), (xr - 10, y - h * 0.3)], A.RED, 10, 1.0, p=sp)
  cc.restore()


BOLT = [(0.05, -1.0), (-0.48, 0.12), (-0.04, 0.12), (-0.22, 1.0), (0.5, -0.2), (0.06, -0.2), (0.4, -1.0), (0.05, -1.0)]


def draw_bolt(cv, t, e, p):
  x, y, s = e["x"], e["y"], e.get("size", 220)
  c = col(e.get("color"), "yellow")
  P = [(x + px * s * 0.62, y + py * s) for px, py in BOLT]
  fl = 0.8 + 0.2 * math.sin(t * 37) * math.sin(t * 13) if p >= 1 else 1.0
  _halo(cv, x, y, s * 1.3, c, p * fl)
  cv.fill(P, c, 0.35 * p * fl)
  cv.stroke(P, c, max(6, s * 0.04), fl, p=p)


def _chromatic_pair(cv):
  if hasattr(cv, "chromatic_colors"):
    return cv.chromatic_colors()
  if getattr(cv, "light", False):
    return ((0.0, 0.47, 0.71), (0.89, 0.14, 0.10))
  return ((0.0, 0.90, 1.0), (1.0, 0.16, 0.29))


def draw_glitch(cv, t, e):
  """Hard digital glitch bars, scanline tear & clipped stage flash burst (safe band only)."""
  at = float(e.get("at", 0.0))
  dur = max(1e-4, float(e.get("dur", 0.45)))
  if t < at:
    return
  every = e.get("every")
  if every:
    rep = int((t - at) / float(every))
    u = ((t - at) % float(every)) / dur
  else:
    rep = 0
    u = (t - at) / dur
  if u > 1.0:
    return

  x0 = float(e.get("x0", 80))
  y0 = float(e.get("y0", 380))
  x1 = float(e.get("x1", 1000))
  y1 = float(e.get("y1", 1280))
  w_box, h_box = x1 - x0, y1 - y0
  intensity = max(0.25, min(1.5, float(e.get("intensity", 0.85))))
  bars = max(3, int(e.get("bars", 12)))
  is_light = getattr(cv, "light", False)
  cyan, red = _chromatic_pair(cv)
  accent = cv.map_color(col(e.get("color"), "yellow")) if hasattr(cv, "map_color") else col(e.get("color"), "yellow")
  ink = getattr(cv, "ink_color", A.WHITE)

  env = (1.0 - u) ** 0.65
  fidx = int(t * 24.0) + rep * 97
  c = cv.c
  c.save()
  c.rectangle(x0, y0, w_box, h_box)
  c.clip()

  # 1. Stage-clipped flash burst in first 35% of dur (never touches hook band y 1330..1610)
  if u < 0.38:
    fa = (1.0 - u / 0.38) ** 1.6 * 0.34 * intensity
    fc = accent if is_light else (0.96, 0.98, 1.0)
    c.set_source_rgba(*fc, fa)
    c.rectangle(x0, y0, w_box, h_box)
    c.fill()

  # 2. Horizontal scanline tear bands
  for b in range(3):
    sy0 = y0 + _hash01(fidx + b * 17, 2.3) * (h_box - 140)
    sh = 70 + _hash01(fidx + b * 29, 4.1) * 110 * intensity
    c.set_source_rgba(*(ink if is_light else (0.95, 0.98, 1.0)), 0.12 * env * intensity)
    for y in range(int(sy0), int(min(y1, sy0 + sh)), 12):
      c.rectangle(x0, y, w_box, 3)
    c.fill()

  # 3. Digital chromatic tear bars + razor scanlines
  for k in range(bars):
    seed = fidx * 31 + k * 13
    by = y0 + _hash01(seed, 1.1) * (h_box - 44)
    bh = (8.0 + 34.0 * _hash01(seed, 2.7)) * intensity
    bx = x0 + _hash01(seed, 3.9) * (w_box * 0.45)
    bw = (160.0 + _hash01(seed, 5.3) * (w_box * 0.58))
    bw = min(bw, x1 - bx)
    sgn = 1.0 if _hash01(seed, 6.7) > 0.5 else -1.0
    off = (12.0 + 26.0 * intensity * env) * sgn
    ba = (0.42 + 0.38 * _hash01(seed, 8.1)) * env

    # Cyan + red offset ghost bars
    c.set_source_rgba(*cyan, ba * 0.85)
    c.rectangle(bx - off, by - 2, bw, bh)
    c.fill()
    c.set_source_rgba(*red, ba * 0.85)
    c.rectangle(bx + off, by + 2, bw, bh)
    c.fill()

    # Core solid tear slice
    core_col = accent if (k % 3 == 0) else (ink if is_light else (0.97, 0.97, 0.99))
    c.set_source_rgba(*core_col, ba * (0.72 if k % 3 == 0 else 0.55))
    c.rectangle(bx, by + bh * 0.22, bw, max(4.0, bh * 0.52))
    c.fill()

    # Full-width razor horizontal tear line on every 3rd bar
    if k % 3 == 0:
      c.set_source_rgba(*(red if k % 2 else cyan), 0.88 * env)
      c.rectangle(x0, by + bh * 0.5, w_box, 3.0)
      c.fill()

  # 4. Edge signal glitch ticks along stage borders
  if u < 0.7:
    c.set_source_rgba(*accent, 0.85 * env)
    for k in range(6):
      ty = y0 + _hash01(fidx + k * 7, 15.1) * (h_box - 30)
      tw = 18 + 38 * _hash01(fidx + k * 11, 17.3)
      c.rectangle(x0, ty, tw, 6)
      c.rectangle(x1 - tw, ty + 14, tw, 6)
    c.fill()

  c.restore()


def draw_rgb_split(cv, t, e):
  """Chromatic cyan/red channel-split offset label/box/icon with active glitch shake + crisp hold."""
  at = float(e.get("at", 0.0))
  dur = max(1e-4, float(e.get("dur", 0.5)))
  if t < at:
    return
  hold = bool(e.get("hold", True))
  u = (t - at) / dur
  if u > 1.0 and not hold:
    return

  x = float(e.get("x", 540))
  y = float(e.get("y", 760))
  dx_base = float(e.get("dx", 14))
  dy_base = float(e.get("dy", 3))
  is_light = getattr(cv, "light", False)
  cyan, red = _chromatic_pair(cv)
  main_c = col(e.get("color"), "white")

  if u <= 1.0:
    fidx = int(t * 28.0)
    burst = 1.0 - ease_out(u)
    jit = 0.65 + 1.25 * burst * (0.45 + 0.55 * _hash01(fidx, 3.1))
    dx = dx_base * jit
    dy = dy_base * (1.0 + 1.4 * burst * (_hash01(fidx, 7.7) - 0.5))
    sx = (16.0 * burst) * (_hash01(fidx, 11.3) - 0.5)
    sy = (9.0 * burst) * (_hash01(fidx, 19.7) - 0.5)
    alpha = min(1.0, u * 6.0)
  else:
    dx = dx_base * 0.65
    dy = dy_base * 0.70
    sx = sy = 0.0
    alpha = 1.0

  cx, cy = x + sx, y + sy
  raw_text = e.get("text") if e.get("text") is not None else e.get("s", "")
  label = to_french_label(raw_text) if raw_text else ""
  size = float(e.get("size", 120))
  if label:
    tw = _text_width(cv, label, size, bold=True)
    if tw > 740:
      size *= 740.0 / tw
      tw = _text_width(cv, label, size, bold=True)
  else:
    tw = 0.0

  icon = e.get("icon")
  ghost_a = (0.72 if is_light else 0.85) * alpha

  # Optional chromatic-split warning frame + flanking glitch offset bars
  if e.get("box", True):
    pad_x = 52.0
    bw = max(320.0, tw + 2 * pad_x)
    bh = max(160.0, size * 1.42 + (130.0 if icon else 0.0))
    bx0 = max(98.0, cx - bw / 2.0)
    bx1 = min(982.0, cx + bw / 2.0)
    by0 = max(398.0, cy - bh / 2.0)
    by1 = min(1262.0, cy + bh / 2.0)

    r_cyan = A.rect_pts(bx0 - dx, by0 - dy, bx1 - dx, by1 - dy, 16)
    r_red = A.rect_pts(bx0 + dx, by0 + dy, bx1 + dx, by1 + dy, 16)
    r_mid = A.rect_pts(bx0, by0, bx1, by1, 16)

    if hasattr(cv, "map_color"):
      cv.stroke(r_cyan, cyan, 6, ghost_a, glow=False, raw_color=True)
      cv.stroke(r_red, red, 6, ghost_a, glow=False, raw_color=True)
    else:
      cv.stroke(r_cyan, cyan, 6, ghost_a, glow=False)
      cv.stroke(r_red, red, 6, ghost_a, glow=False)
    cv.fill(r_mid, main_c, (0.08 if is_light else 0.10) * alpha)
    cv.stroke(r_mid, main_c, 6, alpha, glow=not is_light)

    # Flanking horizontal RGB split accent bars (clamped inside x 84..996)
    c = cv.c
    c.set_source_rgba(*cyan, ghost_a * 0.9)
    c.rectangle(max(84.0, bx0 - dx - 28), by0 + 18, 44, 10)
    c.rectangle(min(996.0 - 52, bx1 - 24), by1 - 28, 52, 8)
    c.fill()
    c.set_source_rgba(*red, ghost_a * 0.9)
    c.rectangle(min(996.0 - 44, bx1 + dx - 16), by0 + 28, 44, 10)
    c.rectangle(max(84.0, bx0 - 24), by1 - 20, 52, 8)
    c.fill()

  # Optional ghosted chromatic icon
  text_y = cy
  if icon:
    ie_base = dict(icon) if isinstance(icon, dict) else {"name": icon}
    ic_y = cy - (size * 0.42 if label else 0.0)
    text_y = cy + (ie_base.get("size", 68) * 0.85 if label else 0.0)
    for ox, oy, ic_col, ia in ((-dx, -dy, cyan, ghost_a), (dx, dy, red, ghost_a), (0.0, 0.0, main_c, alpha)):
      ie = dict(ie_base)
      ie.setdefault("size", 68)
      ie["x"] = cx + ox
      ie["y"] = ic_y + oy
      ie["color"] = ic_col
      if ie["name"] == "multiplug":
        ie["x"] -= 130
      draw_icon(cv, t, ie, ia)

  # Chromatic cyan/red split text + crisp center text
  if label:
    _ctext(cv, label, cx - dx, text_y - dy, size, cyan, ghost_a, bold=True, italic=False, raw_color=True)
    _ctext(cv, label, cx + dx, text_y + dy, size, red, ghost_a, bold=True, italic=False, raw_color=True)
    _ctext(cv, label, cx, text_y, size, main_c, alpha, bold=True, italic=False)


def draw_freeze_frame(cv, t, e):
  """Sudden record-scratch visual lock: freeze wash, corner reticle, [REC]/[PAUSE] & scratch pulse."""
  at = float(e.get("at", 0.25))
  dur = max(1e-4, float(e.get("dur", 0.4)))
  if t < at:
    return
  hold_dur = e.get("hold_dur")
  if hold_dur is not None and t > at + float(hold_dur):
    return

  u = (t - at) / dur
  snap = ease_out(min(1.0, u))
  x0 = float(e.get("x0", 80))
  y0 = float(e.get("y0", 380))
  x1 = float(e.get("x1", 1000))
  y1 = float(e.get("y1", 1280))
  w_box, h_box = x1 - x0, y1 - y0
  mx, my = (x0 + x1) / 2.0, (y0 + y1) / 2.0
  dim = max(0.0, min(0.75, float(e.get("dim", 0.35))))
  is_light = getattr(cv, "light", False)
  accent_c = cv.map_color(col(e.get("color"), "red")) if hasattr(cv, "map_color") else col(e.get("color"), "red")
  ink_c = getattr(cv, "ink_color", A.WHITE)
  on_accent = getattr(cv, "on_accent_color", (0.98, 0.98, 0.98))

  import cairo
  c = cv.c
  c.save()
  c.rectangle(x0, y0, w_box, h_box)
  c.clip()

  # 1. Stark freeze-frame edge-weighted monochrome wash (strictly inside safe band)
  vg = cairo.RadialGradient(mx, my, min(w_box, h_box) * 0.18, mx, my, max(w_box, h_box) * 0.72)
  if is_light:
    vg.add_color_stop_rgba(0, 0.10, 0.12, 0.15, dim * 0.08 * snap)
    vg.add_color_stop_rgba(1, 0.08, 0.10, 0.14, dim * 0.62 * snap)
  else:
    vg.add_color_stop_rgba(0, 0.02, 0.04, 0.07, dim * 0.18 * snap)
    vg.add_color_stop_rgba(1, 0.01, 0.02, 0.04, dim * 1.15 * snap)
  c.set_source(vg)
  c.rectangle(x0, y0, w_box, h_box)
  c.fill()

  # Crisp snap-in lock flash at moment of freeze
  if u < 0.35:
    fa = (1.0 - u / 0.35) ** 1.5 * 0.28
    c.set_source_rgba(*(ink_c if is_light else (0.96, 0.98, 1.0)), fa)
    c.rectangle(x0, y0, w_box, h_box)
    c.fill()

  # 2. Diagonal record-scratch needle streak + vinyl groove arc pulse during snap
  if e.get("scratch", True) and u <= 1.0:
    sa = (1.0 - u) ** 0.75
    sweep = ease_out(min(1.0, u * 1.6))
    # Concentric vinyl groove arcs
    for rr in (190.0 + u * 90.0, 270.0 + u * 110.0):
      c.set_source_rgba(*accent_c, 0.45 * sa)
      c.set_line_width(4.0)
      c.arc(mx, my, rr, math.radians(-38), math.radians(24))
      c.stroke()
      c.arc(mx, my, rr, math.radians(142), math.radians(204))
      c.stroke()
    # Sharp diagonal record-scratch streak
    sx0, sy0 = x0 + 36, y1 - 70
    sx1 = sx0 + (w_box - 72) * sweep
    sy1 = sy0 - (h_box - 140) * sweep
    c.set_source_rgba(*accent_c, 0.92 * sa)
    c.set_line_width(7.0)
    c.move_to(sx0, sy0); c.line_to(sx1, sy1)
    c.stroke()
    c.set_source_rgba(*on_accent, 0.85 * sa)
    c.set_line_width(2.5)
    c.move_to(sx0, sy0); c.line_to(sx1, sy1)
    c.stroke()

  # 3. Viewfinder corner reticle brackets (snap inward onto the safe box)
  inset = 12.0 + (1.0 - snap) * 24.0
  blen = 56.0
  bx0, by0, bx1, by1 = x0 + inset, y0 + inset, x1 - inset, y1 - inset
  c.set_line_width(6.0)
  c.set_line_cap(cairo.LINE_CAP_SQUARE)
  c.set_source_rgba(*ink_c, 0.92 * snap)
  corners = [
      [(bx0, by0 + blen), (bx0, by0), (bx0 + blen, by0)],
      [(bx1 - blen, by0), (bx1, by0), (bx1, by0 + blen)],
      [(bx0, by1 - blen), (bx0, by1), (bx0 + blen, by1)],
      [(bx1 - blen, by1), (bx1, by1), (bx1, by1 - blen)],
  ]
  for pts_c in corners:
    c.move_to(*pts_c[0]); c.line_to(*pts_c[1]); c.line_to(*pts_c[2])
  c.stroke()

  # Subtle hairline inner reticle frame
  c.set_source_rgba(*ink_c, 0.24 * snap)
  c.set_line_width(1.6)
  c.rectangle(bx0 + 6, by0 + 6, (bx1 - bx0) - 12, (by1 - by0) - 12)
  c.stroke()

  # 4. Top-left [REC] badge pill (inside safe band y ~ 410..456)
  badge = str(e.get("badge", "REC") or "").strip()
  if badge:
    badge = to_french_label(badge)
    px, py, ph = bx0 + 20, by0 + 18, 44
    c.select_font_face(getattr(cv, "font_family", A.SERIF), cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    c.set_font_size(24)
    btw = c.text_extents(badge)[2]
    pw = btw + 56
    c.set_source_rgba(*(ink_c if is_light else (0.08, 0.10, 0.14)), 0.88 * snap)
    c.rectangle(px, py, pw, ph)
    c.fill()
    c.set_source_rgba(*accent_c, 0.95 * snap)
    c.set_line_width(2.0)
    c.rectangle(px, py, pw, ph)
    c.stroke()
    # Pulsing REC dot
    dot_a = (0.65 + 0.35 * math.sin((t - at) * 7.0)) * snap
    c.set_source_rgba(*accent_c, dot_a)
    c.arc(px + 20, py + ph / 2.0, 8.0, 0, 2 * math.pi)
    c.fill()
    c.set_source_rgba(*on_accent, snap)
    _, yb, _, th, _, _ = c.text_extents(badge)
    c.move_to(px + 38, py + ph / 2.0 - yb - th / 2.0)
    c.show_text(badge)

  # 5. Top-right [|| PAUSE] / STOP freeze lock pill (high contrast solid accent)
  label = str(e.get("label", "PAUSE") or "").strip()
  if label:
    label = to_french_label(label)
    c.select_font_face(getattr(cv, "font_family", A.SERIF), cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    c.set_font_size(24)
    ltw = c.text_extents(label)[2]
    ph = 44
    pw = ltw + 60
    px, py = bx1 - 20 - pw, by0 + 18
    c.set_source_rgba(*accent_c, 0.94 * snap)
    c.rectangle(px, py, pw, ph)
    c.fill()
    # Two crisp pause bars ||
    c.set_source_rgba(*on_accent, snap)
    c.rectangle(px + 16, py + 11, 6, 22)
    c.rectangle(px + 26, py + 11, 6, 22)
    c.fill()
    _, yb, _, th, _, _ = c.text_extents(label)
    c.move_to(px + 42, py + ph / 2.0 - yb - th / 2.0)
    c.show_text(label)

  # 6. Bottom locked timeline scrub indicator (inside safe band y ~ 1244)
  bar_y = by1 - 26
  bar_x0, bar_x1 = bx0 + 24, bx1 - 24
  c.set_source_rgba(*ink_c, 0.32 * snap)
  c.set_line_width(4.0)
  c.move_to(bar_x0, bar_y); c.line_to(bar_x1, bar_y)
  c.stroke()
  lock_x = bar_x0 + (bar_x1 - bar_x0) * 0.32
  c.set_source_rgba(*accent_c, 0.95 * snap)
  c.set_line_width(5.0)
  c.move_to(bar_x0, bar_y); c.line_to(lock_x, bar_y)
  c.stroke()
  c.rectangle(lock_x - 4, bar_y - 12, 8, 24)
  c.fill()

  c.restore()


def draw_hook(cv, t, e, p):
  typ = e["type"]
  if typ == "flash":
    draw_flash(cv, t, e)
  elif typ == "warning":
    draw_warning(cv, t, e, p)
  elif typ == "stop":
    draw_stop(cv, t, e, p)
  elif typ == "question":
    draw_question(cv, t, e, p)
  elif typ == "countdown":
    draw_countdown(cv, t, e)
  elif typ == "split_compare":
    draw_split_compare(cv, t, e, p)
  elif typ == "spark_burst":
    draw_spark_burst(cv, t, e)
  elif typ == "price_tag":
    draw_price_tag(cv, t, e, p)
  elif typ == "bolt":
    draw_bolt(cv, t, e, p)
  elif typ == "glitch":
    draw_glitch(cv, t, e)
  elif typ == "rgb_split":
    draw_rgb_split(cv, t, e)
  elif typ == "freeze_frame":
    draw_freeze_frame(cv, t, e)


def draw(cv, t, e):
  pushed = _transform(cv, t, e)
  try:
    _draw(cv, t, e)
  finally:
    if pushed:
      cv.c.restore()


def _draw(cv, t, e):
  typ = e["type"]
  at, dur = e.get("at", 0.0), e.get("dur", 0.6)
  p = A.prog(t, at, dur)
  if p <= 0 and typ not in SELF_TIMED:
    return
  if typ in HOOK_TYPES:
    draw_hook(cv, t, e, p)
    return
  c = col(e.get("color"))
  if typ == "panel":
    A.panel(cv, t, e["x0"], e["y0"], e["x1"], e["y1"], start=at, rows=e.get("rows", 2),
            cols=e.get("cols", 5), filled=e.get("filled", 10), highlight=e.get("highlight"),
            empty_glow=A.prog(t, at + 2, 0.5) * e.get("empty_glow", 0))
  elif typ == "wire":
    P = pts(e["points"])
    w = e.get("width", 7)
    cv.stroke(P, c, w, 1.0, p=p)
    if e.get("earth"):
      cv.stroke(P, A.GREEN, w, 1.0, glow=False, p=p, dash=[w * 2.4, w * 2.4])
    if hasattr(cv, "on_route_drawn"):
      cv.on_route_drawn(P, c, w, p)
    if e.get("flow") and p >= 1:
      if e.get("flow_color"):
        fc = col(e["flow_color"])
      elif e.get("earth"):
        fc = A.WHITE
      else:
        fc = c
      cv.flow(P, t, fc, speed=e.get("speed", 220), spacing=e.get("spacing", 80), r=max(5, w))
  elif typ == "line":
    P = pts(e["points"])
    w = e.get("width", 5)
    cv.stroke(P, c, w, 1.0, glow=False, p=p,
              dash=[12, 12] if e.get("dashed") else None)
    if not e.get("dashed") and hasattr(cv, "on_route_drawn"):
      cv.on_route_drawn(P, c, w, p)
  elif typ == "rect":
    R = A.rect_pts(e["x0"], e["y0"], e["x1"], e["y1"], e.get("radius", 12))
    if e.get("fill"):
      cv.fill(R, c, e["fill"] * p)
    cv.stroke(R, c, e.get("width", 5), 1.0, p=p)
  elif typ == "circle":
    if e.get("fill"):
      T.disk(cv, e["cx"], e["cy"], e["r"], c, e["fill"] * p)
    T.circle(cv, e["cx"], e["cy"], e["r"], c, e.get("width", 5), 1.0, p=p)
  elif typ == "disk":
    T.disk(cv, e["cx"], e["cy"], e["r"] * p, c, 0.9)
  elif typ == "text":
    cv.text(to_french_label(e["s"]), e["x"], e["y"], e.get("size", 60), c, p, italic=e.get("italic", True),
            bold=e.get("bold", False))
  elif typ == "formula":
    if hasattr(cv, "rich"):
      cv.rich([tuple(x) for x in e["parts"]], e["x"], e["y"], e.get("size", 60), c, p)
    else:
      T.rich(cv, [tuple(x) for x in e["parts"]], e["x"], e["y"], e.get("size", 60), c, p)
  elif typ == "big":
    cv.text(to_french_label(e["s"]), e["x"], e["y"], e.get("size", 110), col(e.get("color"), "yellow"), p,
            italic=False, bold=True)
  elif typ == "check":
    T.check(cv, e["x"], e["y"], e.get("size", 45), p)
  elif typ == "cross":
    A.red_x(cv, e["x"], e["y"], e.get("size", 45), p)
  elif typ == "dimension":
    x, y0, y1 = e["x"], e["y0"], e["y1"]
    c = col(e.get("color"), "red")
    ytop = y0 - (y0 - y1) * p
    cv.stroke([(x, y0), (x, ytop)], c, 5, 1.0)
    if p >= 0.98:
      cv.stroke([(x - 15, y1 + 22), (x, y1), (x + 15, y1 + 22)], c, 5, 1.0, glow=False)
    side = e.get("label_side", "left")
    lx = x - 20 if side == "left" else x + 20
    cv.text(to_french_label(e["label"]), lx, (y0 + y1) / 2 + 20, e.get("size", 56), c, A.prog(t, at + dur, 0.4),
            align="right" if side == "left" else "left")
  elif typ == "pulse":
    if t < at:
      return
    c = col(e.get("color"), "green")
    for k in range(3):
      ph = ((t - at) * 0.8 + k / 3) % 1
      cv.stroke(A.arc_pts(e["cx"], e["cy"], 40 + ph * 140, 0, 360, 60), c, 3, (1 - ph) * 0.8, glow=False)
  elif typ == "icon":
    draw_icon(cv, t, e, p)
  else:
    raise ValueError(f"unknown element type {typ}")


def scene_fn(elements):
  def fn(cv, t):
    for e in elements:
      draw(cv, t, e)
  return fn


def render_spec(elements, out, seconds=10.0, preview_png=None, preview_t=4.0, style="3b1b"):
  """Render a clip (or one PNG frame at t=preview_t if preview_png is given) in the chosen style."""
  fn = scene_fn(elements)
  S.render_scene_styled(fn, Path(out) if out is not None else None, seconds=seconds,
                        style=style, preview_png=preview_png, preview_t=preview_t)

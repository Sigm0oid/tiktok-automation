#!/usr/bin/env python3
"""Friendly, non-technical Slide 1 cover styles for swipeable 9:16 photo carousels.

Four distinct, everyday-Tunisian-home cover looks (zero schematics/blueprints/grids):
  1. `bold-meme`        — saturated pop-yellow/red comic poster + one big friendly emoji-like icon
  2. `chalk-cafe`       — warm dark wooden-framed café chalkboard + hand-drawn chalk doodles
  3. `soft-pastel-card` — airy pastel gradient + elevated white card + friendly flat home illustration
  4. `photo-overlay`    — warm real-life home backdrop (depth-blurred & graded) + magazine headline

All Arabic text is shaped and burned via `ffmpeg` + `libass` (`Noto Sans Arabic` with
Unicode RTL embedding), never raw PIL/pycairo. Outputs 1080x1920 sRGB JPEG.

Public API:
  render_cover(hook_text, topic, style, out_path, swipe_cta="اسحب لليمين") -> Path

CLI:
  python3 tools/cover_styles.py --hook "صبّت الشتاء وقصّ الضو؟" --topic "علاش الضو يطيح في الشتاء؟" --style bold-meme --out /tmp/cover.jpg
  python3 tools/cover_styles.py --hook "صبّت الشتاء وقصّ الضو؟" --topic "علاش الضو يطيح في الشتاء؟" --all-dir /tmp/covers --gallery /tmp/covers/gallery.png
"""

import argparse
import math
import re
import subprocess
import tempfile
from pathlib import Path

import cairo
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
W, H = 1080, 1920
DEFAULT_SWIPE_CTA = "اسحب لليمين"
DEFAULT_PHONE_CTA = "تحب استشارة؟ كلّم محمد: 55 39 03 51"

COVER_STYLES = (
    "bold-meme",
    "chalk-cafe",
    "soft-pastel-card",
    "photo-overlay",
)

COVER_ALIASES = {
    "bold-meme": "bold-meme",
    "meme": "bold-meme",
    "pop": "bold-meme",
    "chalk-cafe": "chalk-cafe",
    "chalk": "chalk-cafe",
    "chalkboard": "chalk-cafe",
    "cafe": "chalk-cafe",
    "soft-pastel-card": "soft-pastel-card",
    "pastel": "soft-pastel-card",
    "soft-pastel": "soft-pastel-card",
    "pastel-card": "soft-pastel-card",
    "photo-overlay": "photo-overlay",
    "photo": "photo-overlay",
    "magazine": "photo-overlay",
}

_HARAKAT_NO_SHADDA_RE = re.compile(r"[\u064B-\u0650\u0652-\u065F\u0670]")
_TAGS_RE = re.compile(r"<[^>]*>|\[[^\]]*\]")


def resolve_cover_style(name):
  key = str(name or "bold-meme").strip().lower().replace("_", "-")
  if key not in COVER_ALIASES:
    raise ValueError(f"Unknown cover style {name!r}. Valid styles: {', '.join(COVER_STYLES)}")
  return COVER_ALIASES[key]


# ------------------------------------------------------------------ text / ASS helpers

def _clean_text(text):
  s = _TAGS_RE.sub(" ", str(text or ""))
  s = _HARAKAT_NO_SHADDA_RE.sub("", s)
  return re.sub(r"\s+", " ", s).strip()


def _hex_ass(hex_rgb, alpha=0):
  h = hex_rgb.lstrip("#")
  return f"&H{int(alpha):02X}{h[4:6]}{h[2:4]}{h[0:2]}".upper()


def _hex_rgba(hex_rgb, alpha=255):
  h = hex_rgb.lstrip("#")
  return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), int(alpha))


def _hex_rgb_f(hex_rgb):
  h = hex_rgb.lstrip("#")
  return (int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0)


def _fonts_opt():
  fonts = ROOT / "fonts"
  return f":fontsdir='{fonts.as_posix().replace(':', chr(92) + ':')}'" if fonts.is_dir() else ""


def _ass_escape(text):
  return str(text).replace("{", "").replace("}", "").replace("\r", "").replace("\n", "\\N")


def _rtl_ass(text):
  """Wrap Arabic ASS dialogue lines in RLE..PDF; preserve LTR multi-group digits."""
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
      fixed = re.sub(r"(?<!\d)(\d{2,}(?:[ \-]\d{2,})+)(?!\d)", "\u202a\\1\u202c", line)
      parts.append(f"\u202b{fixed}\u202c")
    else:
      parts.append(line)
  return prefix + "\\N".join(parts)


def _visual_len(text):
  """Approximate visual width in Arabic-glyph units (Latin glyphs are ~1.55x wider in Noto Sans Arabic)."""
  return sum(1.55 if ("A" <= c <= "Z" or "a" <= c <= "z" or "0" <= c <= "9") else 1.0 for c in str(text or ""))


def _split_headline(text, max_lines=3):
  """Balanced 1-, 2-, or 3-line break for huge cover Arabic headlines (Latin-width aware)."""
  text = _clean_text(text)
  if not text:
    return ""
  if "\n" in text:
    return "\n".join(l.strip() for l in text.split("\n") if l.strip())
  words = text.split()
  if len(words) <= 1 or (len(words) <= 2 and _visual_len(text) <= 16):
    return text
  if len(words) <= 5 or len(text) <= 30:
    # Prefer breaking right after punctuation (?, !, ،) when near middle
    cut = next(
        (k + 1 for k, w in enumerate(words[:-1])
         if w[-1] in "!?؟:،.,…" and max(k + 1, len(words) - k - 1) <= 4),
        (len(words) + 1) // 2,
    )
    return " ".join(words[:cut]) + "\n" + " ".join(words[cut:])
  # 3 balanced lines for longer hooks
  n = len(words)
  c1 = max(1, round(n / 3))
  c2 = max(c1 + 1, round(2 * n / 3))
  return "\n".join([
      " ".join(words[:c1]),
      " ".join(words[c1:c2]),
      " ".join(words[c2:]),
  ])


def _short_topic(topic):
  t = _clean_text(topic)
  if not t:
    return "نصائح للدار • تونس"
  if len(t) > 44 and ":" in t:
    t = t.split(":", 1)[0].strip()
  if len(t) > 42 and "؟" in t and not t.endswith("؟"):
    t = t.split("؟", 1)[0].strip() + "؟"
  if len(t) > 48:
    t = t[:46].rsplit(" ", 1)[0] + "…"
  return t


def _tokenize_keep_tatweel(text):
  raw = str(text or "").split()
  out = []
  i = 0
  while i < len(raw):
    tok = raw[i]
    if tok.endswith("ـ") and i + 1 < len(raw):
      out.append(tok + " " + raw[i + 1])
      i += 2
    else:
      out.append(tok)
      i += 1
  return out


def _wrap_lines(text, max_vis=34.0, max_lines=3, allow_ellipsis=True):
  """Balanced Latin-width-aware Arabic word wrap keeping `الـ <French>` glued."""
  text = _clean_text(text)
  if not text:
    return ""
  if _visual_len(text) <= max_vis:
    return text
  words = _tokenize_keep_tatweel(text)
  lines, cur = [], []
  used_idx = 0
  for idx, w in enumerate(words):
    cand = " ".join(cur + [w])
    if cur and _visual_len(cand) > max_vis:
      lines.append(" ".join(cur))
      cur = [w]
      if len(lines) == max_lines - 1:
        used_idx = idx
        break
    else:
      cur.append(w)
  else:
    if cur:
      lines.append(" ".join(cur))
    return "\n".join(lines[:max_lines])
  rem = words[used_idx:]
  if rem:
    last = " ".join(rem)
    if allow_ellipsis and _visual_len(last) > max_vis + 14.0:
      while len(rem) > 1 and _visual_len(" ".join(rem)) > max_vis + 10.0:
        rem.pop()
      last = " ".join(rem) + "…"
    lines.append(last)
  return "\n".join(lines[:max_lines])


def _pick_icon(hook_text, topic="", override=None, step_num=None, exclude=None):
  if override:
    return str(override).strip().lower()
  excl = set(exclude or ())
  blob = f"{hook_text or ''} {topic or ''}".lower()
  candidates = []
  # Score all matching everyday-home cues in priority order
  if any(k in blob for k in ("سخّان", "سخان", "chauffage", "شوفاج", "تدفئ", "نار", "يحرق", "يسخن")):
    candidates.append("heater")
  if any(k in blob for k in ("شتاء", "مطر", "تصب", "رطوب", "برّة", "لبرة")):
    candidates.append("rain")
  if any(k in blob for k in ("بني", "بنّاي", "بناي", "تسكير", "حيط", "حيوط", "دار", "كوزين", "شقة")):
    candidates.append("house")
  if any(k in blob for k in ("أمان", "يحميك", "حماية", "صعق", "مسافة", "thermostat", "différentiel", "ديفرنسيال", "غطّي")):
    candidates.append("shield")
  if any(k in blob for k in ("صيانة", "تبديل", "تصليح", "boîte", "بواط", "مفتوح", "électricien", "إلكتريسيان", "عيّط", "افرز")):
    candidates.append("wrench")
  if any(k in blob for k in ("prise", "multiprise", "rallonge", "بريز", "ميلتيبريز", "رالونج")):
    candidates.append("plug")
  if any(k in blob for k in ("ماء", "سبالة", "دوش", "plomberie", "مواسير", "ضغط")):
    candidates.append("water")
  if any(k in blob for k in ("تلفز", "صالون", "wi-fi", "wifi", "hdmi", "fibre", "إنترنت", "انترنت")):
    candidates.append("tv")
  if any(k in blob for k in ("سقف", "دال", "faux plafond", "بلافون", "spots", "led", "سبوت", "ليد", "مصباح", "إنارة")):
    candidates.append("bulb")
  if any(k in blob for k in ("ضو", "خيط", "خيوط", "disjoncteur", "câbles", "كهرب")):
    candidates.append("bolt")

  # Fallback rotation pool so no two slides repeat an icon unnecessarily
  for fb in ("bolt", "house", "plug", "shield", "wrench", "bulb", "water"):
    if fb not in candidates:
      candidates.append(fb)
  for c in candidates:
    if c not in excl:
      return c
  return candidates[0]


def _load_latin_font(size):
  for fp in (
      "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
      "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
  ):
    if Path(fp).exists():
      try:
        return ImageFont.truetype(fp, size)
      except OSError:
        pass
  return ImageFont.load_default()


# ------------------------------------------------------------------ cairo vector helpers

def _surface_to_pil(surf):
  surf.flush()
  w, h = surf.get_width(), surf.get_height()
  buf = np.frombuffer(surf.get_data(), dtype=np.uint8).reshape((h, w, 4))
  # Cairo ARGB32 on little-endian is BGRA premultiplied
  rgba = np.empty((h, w, 4), dtype=np.uint8)
  b, g, r, a = buf[:, :, 0], buf[:, :, 1], buf[:, :, 2], buf[:, :, 3]
  rgba[:, :, 3] = a
  nz = a > 0
  rgba[:, :, 0] = 0
  rgba[:, :, 1] = 0
  rgba[:, :, 2] = 0
  rgba[nz, 0] = np.clip((r[nz].astype(np.uint16) * 255) // a[nz], 0, 255)
  rgba[nz, 1] = np.clip((g[nz].astype(np.uint16) * 255) // a[nz], 0, 255)
  rgba[nz, 2] = np.clip((b[nz].astype(np.uint16) * 255) // a[nz], 0, 255)
  return Image.fromarray(rgba, "RGBA")


def _cairo_rounded_rect(ctx, x, y, w, h, r):
  r = min(r, w / 2.0, h / 2.0)
  ctx.new_sub_path()
  ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0)
  ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
  ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
  ctx.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
  ctx.close_path()


def _cairo_sparkle(ctx, cx, cy, r, fill_rgba):
  ctx.save()
  ctx.set_source_rgba(*fill_rgba)
  ctx.move_to(cx, cy - r)
  ctx.curve_to(cx + r * 0.22, cy - r * 0.22, cx + r * 0.22, cy - r * 0.22, cx + r, cy)
  ctx.curve_to(cx + r * 0.22, cy + r * 0.22, cx + r * 0.22, cy + r * 0.22, cx, cy + r)
  ctx.curve_to(cx - r * 0.22, cy + r * 0.22, cx - r * 0.22, cy + r * 0.22, cx - r, cy)
  ctx.curve_to(cx - r * 0.22, cy - r * 0.22, cx - r * 0.22, cy - r * 0.22, cx, cy - r)
  ctx.close_path()
  ctx.fill()
  ctx.restore()


def _draw_wobbly_polyline(ctx, pts, color_rgba, width=7.0, seed=11, passes=2):
  """Organic hand-drawn chalk stroke along a sequence of (x, y) points."""
  rng = np.random.default_rng(seed)
  ctx.save()
  ctx.set_line_cap(cairo.LINE_CAP_ROUND)
  ctx.set_line_join(cairo.LINE_JOIN_ROUND)
  for p in range(passes):
    al = color_rgba[3] * (0.92 if p == 0 else 0.45)
    ctx.set_source_rgba(color_rgba[0], color_rgba[1], color_rgba[2], al)
    ctx.set_line_width(width * (1.0 if p == 0 else 0.65))
    sub_pts = []
    for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
      dist = math.hypot(x1 - x0, y1 - y0)
      steps = max(2, int(dist / 22))
      for k in range(steps):
        u = k / steps
        jx = float(rng.normal(0, 1.5))
        jy = float(rng.normal(0, 1.5))
        sub_pts.append((x0 + (x1 - x0) * u + jx, y0 + (y1 - y0) * u + jy))
    sub_pts.append((pts[-1][0] + float(rng.normal(0, 1.2)), pts[-1][1] + float(rng.normal(0, 1.2))))
    ctx.move_to(*sub_pts[0])
    for x, y in sub_pts[1:]:
      ctx.line_to(x, y)
    ctx.stroke()
  ctx.restore()


# ------------------------------------------------------------------ friendly non-technical icons

def _draw_friendly_icon(ctx, kind, cx, cy, scale, mode="pop"):
  """Draw ONE big, warm, non-technical everyday-home icon (pop / chalk / pastel).

  No wires, no schematics, no technical text labels!
  """
  ctx.save()
  ctx.translate(cx, cy)
  ctx.scale(scale, scale)
  ctx.set_line_cap(cairo.LINE_CAP_ROUND)
  ctx.set_line_join(cairo.LINE_JOIN_ROUND)

  if mode == "chalk":
    cream = (0.97, 0.95, 0.89, 0.94)
    butter = (1.0, 0.88, 0.48, 0.95)
    coral = (1.0, 0.56, 0.45, 0.92)
    sky = (0.64, 0.87, 0.95, 0.90)

    if kind == "rain":
      # Fluffy chalk cloud (arc approximation) + cute rain drops + friendly lightning bolt
      cloud_pts = []
      for deg in range(180, 361, 15):
        a = math.radians(deg)
        cloud_pts.append((-48 + 46 * math.cos(a), -24 + 44 * math.sin(a)))
      for deg in range(200, 355, 15):
        a = math.radians(deg)
        cloud_pts.append((12 + 54 * math.cos(a), -36 + 52 * math.sin(a)))
      for deg in range(250, 451, 15):
        a = math.radians(deg)
        cloud_pts.append((66 + 40 * math.cos(a), -16 + 38 * math.sin(a)))
      cloud_pts.append((-92, 22))
      cloud_pts.append((-94, -22))
      _draw_wobbly_polyline(ctx, cloud_pts, cream, width=9.0, seed=21)
      # Friendly bolt
      bolt = [(8, 8), (-22, 62), (10, 62), (-14, 120), (42, 46), (10, 46), (34, 8)]
      _draw_wobbly_polyline(ctx, bolt, butter, width=9.5, seed=22)
      # Cozy raindrops
      for dx in (-68, -40, 56, 82):
        _draw_wobbly_polyline(ctx, [(dx, 44), (dx - 10, 74)], sky, width=7.5, seed=abs(dx) + 3)

    elif kind == "house":
      # Cozy Tunisian home with pitched/terrace roof & warm glowing window
      roof = [(-104, -10), (0, -96), (104, -10)]
      walls = [(-82, -10), (-82, 92), (82, 92), (82, -10)]
      door = [(-22, 92), (-22, 26), (22, 26), (22, 92)]
      win = [(-60, 12), (-36, 12), (-36, 40), (-60, 40), (-60, 12)]
      win2 = [(36, 12), (60, 12), (60, 40), (36, 40), (36, 12)]
      _draw_wobbly_polyline(ctx, roof, coral, width=10.0, seed=31)
      _draw_wobbly_polyline(ctx, walls, cream, width=9.0, seed=32)
      _draw_wobbly_polyline(ctx, door, butter, width=8.0, seed=33)
      _draw_wobbly_polyline(ctx, win, butter, width=7.0, seed=34)
      _draw_wobbly_polyline(ctx, win2, butter, width=7.0, seed=35)
      # Warm roof heart/spark above
      _draw_wobbly_polyline(ctx, [(-10, -118), (0, -132), (10, -118)], butter, width=6.0, seed=36)

    elif kind == "heater":
      # Cozy flame inside a rounded warm glow
      flame = [(0, -98), (38, -44), (58, 12), (44, 68), (0, 92), (-44, 68), (-58, 12), (-38, -44), (0, -98)]
      inner = [(0, -28), (22, 16), (16, 56), (0, 70), (-16, 56), (-22, 16), (0, -28)]
      _draw_wobbly_polyline(ctx, flame, coral, width=10.0, seed=41)
      _draw_wobbly_polyline(ctx, inner, butter, width=8.5, seed=42)
      # Wavy heat lines
      for dx in (-82, 82):
        _draw_wobbly_polyline(ctx, [(dx, 46), (dx - 8, 10), (dx + 8, -26), (dx, -62)], cream, width=6.5, seed=abs(dx))

    elif kind == "tv":
      frame = [(-98, -68), (98, -68), (98, 48), (-98, 48), (-98, -68)]
      stand = [(-32, 48), (-44, 82), (44, 82), (32, 48)]
      play = [(-18, -32), (28, -10), (-18, 14), (-18, -32)]
      _draw_wobbly_polyline(ctx, frame, cream, width=9.5, seed=51)
      _draw_wobbly_polyline(ctx, stand, butter, width=8.0, seed=52)
      _draw_wobbly_polyline(ctx, play, coral, width=8.5, seed=53)

    elif kind == "bulb":
      pts = []
      for deg in range(135, 406, 15):
        a = math.radians(deg)
        pts.append((64 * math.cos(a), -24 + 64 * math.sin(a)))
      pts.extend([(32, 54), (-32, 54), (-45, 22)])
      _draw_wobbly_polyline(ctx, pts, butter, width=9.5, seed=61)
      _draw_wobbly_polyline(ctx, [(-28, 70), (28, 70)], cream, width=8.0, seed=62)
      _draw_wobbly_polyline(ctx, [(-20, 88), (20, 88)], cream, width=8.0, seed=63)
      for deg in (-140, -90, -40, 10, 170):
        a = math.radians(deg)
        _draw_wobbly_polyline(
            ctx,
            [(84 * math.cos(a), -24 + 84 * math.sin(a)), (112 * math.cos(a), -24 + 112 * math.sin(a))],
            butter, width=7.0, seed=abs(deg) + 5,
        )

    elif kind == "plug":
      # Cozy minimalist wall socket faceplate (zero wires!)
      plate = [(-76, -76), (76, -76), (76, 76), (-76, 76), (-76, -76)]
      _draw_wobbly_polyline(ctx, plate, cream, width=9.5, seed=81)
      ring = [(46 * math.cos(math.radians(d)), 46 * math.sin(math.radians(d))) for d in range(0, 361, 20)]
      _draw_wobbly_polyline(ctx, ring, butter, width=8.0, seed=82)
      ctx.set_source_rgba(*cream)
      ctx.arc(-18, 0, 9, 0, math.tau)
      ctx.arc(18, 0, 9, 0, math.tau)
      ctx.fill()
      ctx.set_source_rgba(*coral)
      ctx.arc(0, -24, 6, 0, math.tau)
      ctx.fill()

    elif kind == "shield":
      # Friendly safety shield + big checkmark
      sh = [(0, -104), (82, -70), (76, 20), (0, 102), (-76, 20), (-82, -70), (0, -104)]
      _draw_wobbly_polyline(ctx, sh, butter, width=9.5, seed=85)
      chk = [(-32, 4), (-8, 32), (40, -28)]
      _draw_wobbly_polyline(ctx, chk, (0.56, 0.94, 0.72, 0.95), width=10.5, seed=86)

    elif kind == "water":
      # Friendly sparkling water drops
      drop = [(0, -96), (48, -14), (60, 36), (38, 82), (0, 96), (-38, 82), (-60, 36), (-48, -14), (0, -96)]
      _draw_wobbly_polyline(ctx, drop, sky, width=9.5, seed=88)
      shine = [(-22, 14), (-26, 42), (-10, 62)]
      _draw_wobbly_polyline(ctx, shine, cream, width=7.0, seed=89)

    elif kind == "wrench":
      # Friendly artisan key/wrench + sparkle
      handle = [(-68, 68), (22, -22)]
      _draw_wobbly_polyline(ctx, handle, cream, width=13.0, seed=91)
      head = [(16, -68), (58, -74), (74, -46), (44, -24), (72, -6), (52, 26), (14, 14), (2, -26), (16, -68)]
      _draw_wobbly_polyline(ctx, head, butter, width=9.0, seed=92)
      _cairo_sparkle(ctx, -64, -54, 22, coral)

    else:  # bolt
      bolt = [(20, -106), (-56, 8), (2, 8), (-24, 106), (62, -16), (4, -16), (20, -106)]
      _draw_wobbly_polyline(ctx, bolt, butter, width=10.5, seed=71)
      for deg in (20, 155, 210, 335):
        a = math.radians(deg)
        _draw_wobbly_polyline(
            ctx,
            [(86 * math.cos(a), 86 * math.sin(a)), (110 * math.cos(a), 110 * math.sin(a))],
            coral, width=7.0, seed=deg,
        )

    ctx.restore()
    return

  # ---------- POP (bold-meme) & PASTEL (soft-pastel-card) solid flat vector styles ----------
  is_pop = (mode == "pop")
  ink = (0.08, 0.08, 0.08, 1.0) if is_pop else (0.15, 0.21, 0.30, 0.90)
  lw = 10.0 if is_pop else 6.0

  if kind == "rain":
    # Fluffy cloud + bright golden bolt + soft blue raindrops
    cloud_fill = (0.95, 0.97, 1.0, 1.0) if is_pop else (1.0, 1.0, 1.0, 1.0)
    drop_fill = (0.20, 0.65, 0.98, 1.0) if is_pop else (0.30, 0.66, 0.88, 1.0)
    bolt_fill = (1.0, 0.78, 0.08, 1.0) if is_pop else (0.96, 0.66, 0.18, 1.0)

    # Cloud silhouette
    ctx.set_source_rgba(*cloud_fill)
    ctx.arc(-50, -16, 46, 0, math.tau)
    ctx.arc(8, -36, 56, 0, math.tau)
    ctx.arc(62, -12, 42, 0, math.tau)
    ctx.rectangle(-50, -16, 112, 46)
    ctx.fill()
    ctx.set_source_rgba(*(ink if is_pop else (0.28, 0.42, 0.56, 0.55)))
    ctx.set_line_width(lw if is_pop else 5.0)
    ctx.new_sub_path()
    ctx.arc(-50, -16, 46, math.pi * 0.5, math.pi * 1.65)
    ctx.arc(8, -36, 56, math.pi * 1.12, math.pi * 1.92)
    ctx.arc(62, -12, 42, -math.pi * 0.42, math.pi * 0.5)
    ctx.line_to(-50, 30)
    ctx.stroke()

    # Cute teardrops
    for dx, dy in ((-62, 68), (62, 66)):
      ctx.set_source_rgba(*drop_fill)
      ctx.move_to(dx, dy - 22)
      ctx.curve_to(dx + 18, dy + 4, dx + 16, dy + 22, dx, dy + 22)
      ctx.curve_to(dx - 16, dy + 22, dx - 18, dy + 4, dx, dy - 22)
      ctx.close_path()
      ctx.fill_preserve()
      if is_pop:
        ctx.set_source_rgba(*ink)
        ctx.set_line_width(6.5)
        ctx.stroke()
      else:
        ctx.new_path()

    # Friendly bright bolt
    ctx.set_source_rgba(*bolt_fill)
    ctx.move_to(12, 2)
    ctx.line_to(-26, 58)
    ctx.line_to(8, 58)
    ctx.line_to(-14, 116)
    ctx.line_to(44, 42)
    ctx.line_to(10, 42)
    ctx.close_path()
    ctx.fill_preserve()
    ctx.set_source_rgba(*ink)
    ctx.set_line_width(lw * 0.8)
    ctx.stroke()

  elif kind == "house":
    roof_col = (0.90, 0.19, 0.19, 1.0) if is_pop else (0.88, 0.37, 0.29, 1.0)
    wall_col = (1.0, 0.97, 0.90, 1.0) if is_pop else (0.99, 0.95, 0.89, 1.0)
    win_col = (1.0, 0.84, 0.20, 1.0) if is_pop else (0.98, 0.80, 0.34, 1.0)
    door_col = (0.18, 0.55, 0.52, 1.0) if not is_pop else (0.16, 0.45, 0.86, 1.0)

    # Walls
    _cairo_rounded_rect(ctx, -78, -12, 156, 108, 12)
    ctx.set_source_rgba(*wall_col)
    ctx.fill_preserve()
    ctx.set_source_rgba(*ink)
    ctx.set_line_width(lw)
    ctx.stroke()

    # Warm roof
    ctx.move_to(-102, -4)
    ctx.line_to(0, -96)
    ctx.line_to(102, -4)
    ctx.close_path()
    ctx.set_source_rgba(*roof_col)
    ctx.fill_preserve()
    ctx.set_source_rgba(*ink)
    ctx.set_line_width(lw)
    ctx.stroke()

    # Door
    _cairo_rounded_rect(ctx, -20, 34, 40, 62, 16)
    ctx.set_source_rgba(*door_col)
    ctx.fill_preserve()
    ctx.set_source_rgba(*ink)
    ctx.set_line_width(lw * 0.7)
    ctx.stroke()

    # Two warm glowing windows
    for wx in (-58, 30):
      _cairo_rounded_rect(ctx, wx, 14, 28, 30, 6)
      ctx.set_source_rgba(*win_col)
      ctx.fill_preserve()
      ctx.set_source_rgba(*ink)
      ctx.set_line_width(lw * 0.65)
      ctx.stroke()

  elif kind == "heater":
    outer_col = (0.93, 0.24, 0.18, 1.0) if is_pop else (0.90, 0.38, 0.28, 1.0)
    mid_col = (1.0, 0.58, 0.12, 1.0) if is_pop else (0.98, 0.65, 0.26, 1.0)
    core_col = (1.0, 0.88, 0.28, 1.0)
    # Outer flame
    ctx.move_to(0, -104)
    ctx.curve_to(62, -42, 86, 18, 56, 72)
    ctx.curve_to(36, 104, -36, 104, -56, 72)
    ctx.curve_to(-86, 18, -62, -42, 0, -104)
    ctx.close_path()
    ctx.set_source_rgba(*outer_col)
    ctx.fill_preserve()
    ctx.set_source_rgba(*ink)
    ctx.set_line_width(lw)
    ctx.stroke()
    # Mid flame
    ctx.move_to(0, -44)
    ctx.curve_to(38, 2, 46, 46, 28, 72)
    ctx.curve_to(14, 88, -14, 88, -28, 72)
    ctx.curve_to(-46, 46, -38, 2, 0, -44)
    ctx.close_path()
    ctx.set_source_rgba(*mid_col)
    ctx.fill()
    # Core glow
    ctx.arc(0, 52, 22, 0, math.tau)
    ctx.set_source_rgba(*core_col)
    ctx.fill()

  elif kind == "tv":
    body_col = (0.18, 0.24, 0.35, 1.0) if is_pop else (0.24, 0.34, 0.44, 1.0)
    screen_col = (0.26, 0.72, 0.88, 1.0) if is_pop else (0.45, 0.76, 0.78, 1.0)
    play_col = (1.0, 0.85, 0.20, 1.0) if is_pop else (1.0, 0.98, 0.94, 1.0)
    # Stand
    _cairo_rounded_rect(ctx, -44, 54, 88, 18, 8)
    ctx.set_source_rgba(*body_col)
    ctx.fill()
    ctx.rectangle(-14, 34, 28, 26)
    ctx.fill()
    # TV Bezel
    _cairo_rounded_rect(ctx, -104, -76, 208, 122, 20)
    ctx.set_source_rgba(*body_col)
    ctx.fill_preserve()
    ctx.set_source_rgba(*ink)
    ctx.set_line_width(lw)
    ctx.stroke()
    # Screen
    _cairo_rounded_rect(ctx, -88, -60, 176, 90, 12)
    ctx.set_source_rgba(*screen_col)
    ctx.fill()
    # Cozy play triangle
    ctx.move_to(-16, -36)
    ctx.line_to(26, -15)
    ctx.line_to(-16, 6)
    ctx.close_path()
    ctx.set_source_rgba(*play_col)
    ctx.fill()

  elif kind == "bulb":
    glow_col = (1.0, 0.84, 0.16, 1.0) if is_pop else (0.99, 0.82, 0.35, 1.0)
    base_col = (0.35, 0.42, 0.50, 1.0)
    # Soft warm rays
    ctx.set_source_rgba(*((0.92, 0.22, 0.18, 1.0) if is_pop else (0.95, 0.65, 0.25, 0.85)))
    ctx.set_line_width(9.0 if is_pop else 7.0)
    for deg in (-145, -115, -90, -65, -35, 5, 175):
      a = math.radians(deg)
      ctx.move_to(84 * math.cos(a), -22 + 84 * math.sin(a))
      ctx.line_to(110 * math.cos(a), -22 + 110 * math.sin(a))
      ctx.stroke()
    # Bulb glass
    ctx.set_source_rgba(*glow_col)
    ctx.arc(0, -24, 62, 0, math.tau)
    ctx.fill()
    _cairo_rounded_rect(ctx, -34, 16, 68, 36, 14)
    ctx.fill()
    if is_pop:
      ctx.set_source_rgba(*ink)
      ctx.set_line_width(lw)
      ctx.arc(0, -24, 62, math.pi * 0.72, math.pi * 2.28)
      ctx.line_to(34, 48)
      ctx.line_to(-34, 48)
      ctx.close_path()
      ctx.stroke()
    # Screw cap
    _cairo_rounded_rect(ctx, -28, 52, 56, 34, 10)
    ctx.set_source_rgba(*base_col)
    ctx.fill_preserve()
    ctx.set_source_rgba(*ink)
    ctx.set_line_width(lw * 0.7)
    ctx.stroke()

  elif kind == "plug":
    # Clean friendly wall socket faceplate (zero wires, zero text)
    plate_col = (0.98, 0.97, 0.95, 1.0)
    well_col = (0.91, 0.93, 0.96, 1.0) if is_pop else (0.93, 0.95, 0.94, 1.0)
    pin_col = (0.90, 0.22, 0.18, 1.0) if is_pop else (0.88, 0.37, 0.29, 1.0)
    _cairo_rounded_rect(ctx, -84, -84, 168, 168, 28)
    ctx.set_source_rgba(*plate_col)
    ctx.fill_preserve()
    ctx.set_source_rgba(*ink)
    ctx.set_line_width(lw)
    ctx.stroke()
    ctx.arc(0, 0, 54, 0, math.tau)
    ctx.set_source_rgba(*well_col)
    ctx.fill_preserve()
    ctx.set_source_rgba(*ink)
    ctx.set_line_width(lw * 0.7)
    ctx.stroke()
    ctx.set_source_rgba(*ink)
    ctx.arc(-22, 2, 10, 0, math.tau)
    ctx.arc(22, 2, 10, 0, math.tau)
    ctx.fill()
    ctx.set_source_rgba(*pin_col)
    ctx.arc(0, -24, 8, 0, math.tau)
    ctx.fill()

  elif kind == "shield":
    sh_col = (0.16, 0.68, 0.44, 1.0) if is_pop else (0.24, 0.66, 0.58, 1.0)
    ctx.move_to(0, -104)
    ctx.line_to(84, -68)
    ctx.curve_to(84, 20, 48, 74, 0, 104)
    ctx.curve_to(-48, 74, -84, 20, -84, -68)
    ctx.close_path()
    ctx.set_source_rgba(*sh_col)
    ctx.fill_preserve()
    ctx.set_source_rgba(*ink)
    ctx.set_line_width(lw)
    ctx.stroke()
    # Crisp white checkmark
    ctx.set_source_rgba(1.0, 1.0, 1.0, 1.0)
    ctx.set_line_width(16.0 if is_pop else 14.0)
    ctx.move_to(-34, 4)
    ctx.line_to(-8, 34)
    ctx.line_to(40, -28)
    ctx.stroke()

  elif kind == "water":
    drop_col = (0.18, 0.62, 0.96, 1.0) if is_pop else (0.32, 0.66, 0.88, 1.0)
    ctx.move_to(0, -102)
    ctx.curve_to(62, -16, 74, 42, 44, 78)
    ctx.curve_to(22, 102, -22, 102, -44, 78)
    ctx.curve_to(-74, 42, -62, -16, 0, -102)
    ctx.close_path()
    ctx.set_source_rgba(*drop_col)
    ctx.fill_preserve()
    ctx.set_source_rgba(*ink)
    ctx.set_line_width(lw)
    ctx.stroke()
    # Glossy white highlight curve
    ctx.set_source_rgba(1.0, 1.0, 1.0, 0.85)
    ctx.set_line_width(10.0)
    ctx.move_to(-26, 18)
    ctx.curve_to(-32, 42, -22, 60, -8, 68)
    ctx.stroke()

  elif kind == "wrench":
    tool_col = (0.24, 0.50, 0.88, 1.0) if is_pop else (0.32, 0.56, 0.72, 1.0)
    accent_col = (1.0, 0.82, 0.18, 1.0) if is_pop else (0.96, 0.72, 0.28, 1.0)
    # Clean friendly wrench silhouette
    ctx.save()
    ctx.rotate(-math.pi / 4.0)
    _cairo_rounded_rect(ctx, -96, -18, 128, 36, 18)
    ctx.set_source_rgba(*tool_col)
    ctx.fill_preserve()
    ctx.set_source_rgba(*ink)
    ctx.set_line_width(lw)
    ctx.stroke()
    # Wrench head C-jaw
    ctx.arc(46, 0, 44, math.pi * 0.22, math.pi * 1.78)
    ctx.line_to(54, -18)
    ctx.line_to(54, 18)
    ctx.close_path()
    ctx.set_source_rgba(*accent_col)
    ctx.fill_preserve()
    ctx.set_source_rgba(*ink)
    ctx.set_line_width(lw)
    ctx.stroke()
    ctx.restore()

  else:  # bolt
    bolt_col = (0.94, 0.21, 0.18, 1.0) if is_pop else (0.96, 0.66, 0.20, 1.0)
    ctx.move_to(22, -108)
    ctx.line_to(-60, 10)
    ctx.line_to(2, 10)
    ctx.line_to(-24, 108)
    ctx.line_to(64, -18)
    ctx.line_to(4, -18)
    ctx.close_path()
    ctx.set_source_rgba(*bolt_col)
    ctx.fill_preserve()
    ctx.set_source_rgba(*ink)
    ctx.set_line_width(lw)
    ctx.stroke()

  ctx.restore()


# ------------------------------------------------------------------ shared swipe-RIGHT CTA & pagination

def _draw_right_chevrons(draw, x_left, cy, color_rgba, count=3, size=16, gap=20, width=6):
  """Draw crisp right-pointing swipe chevrons › › › on the RIGHT side of the CTA pill."""
  for k in range(count):
    cx = x_left + k * gap
    alpha = int(color_rgba[3] * (0.65 + 0.175 * k))
    col = (color_rgba[0], color_rgba[1], color_rgba[2], min(255, max(100, alpha)))
    pts = [(cx - size * 0.45, cy - size), (cx + size * 0.45, cy), (cx - size * 0.45, cy + size)]
    draw.line(pts, fill=col, width=width, joint="curve")


def _draw_swipe_right_pill(draw, fill_rgba, chev_rgba, border_rgba=None, border_w=3,
                           shadow_offset=(4, 8), shadow_rgba=(0, 0, 0, 80), y0=1650, y1=1754):
  """Draw swipe-right pill with › › › chevrons on the right side."""
  px0, px1 = 200, W - 200
  rad = (y1 - y0) // 2
  if shadow_rgba:
    dx, dy = shadow_offset
    draw.rounded_rectangle([px0 + dx, y0 + dy, px1 + dx, y1 + dy], radius=rad, fill=shadow_rgba)
  draw.rounded_rectangle([px0, y0, px1, y1], radius=rad, fill=fill_rgba,
                         outline=border_rgba, width=border_w if border_rgba else 0)
  _draw_right_chevrons(draw, px1 - 128, (y0 + y1) // 2, chev_rgba, count=3, size=16, gap=21, width=6)


def _draw_pagination(draw, slide_idx, total, pill_bg, active_rgba, inactive_rgba,
                     text_rgba, border_rgba=(255, 255, 255, 50), y_center=1818):
  active_w, dot_d, gap = 40, 14, 14
  dots_w = active_w + max(0, total - 1) * (dot_d + gap)
  fnt = _load_latin_font(24)
  counter = f"{slide_idx}/{total}"
  cb = draw.textbbox((0, 0), counter, font=fnt)
  cw, ch = cb[2] - cb[0], cb[3] - cb[1]

  pad_x, inner_gap = 26, 24
  pill_w = pad_x * 2 + dots_w + inner_gap + cw
  pill_h = 46
  x0 = (W - pill_w) // 2
  y0 = y_center - pill_h // 2

  draw.rounded_rectangle([x0, y0, x0 + pill_w, y0 + pill_h], radius=23, fill=pill_bg,
                         outline=border_rgba, width=2)
  cx = x0 + pad_x
  for k in range(1, total + 1):
    if k == slide_idx:
      draw.rounded_rectangle([cx, y_center - dot_d // 2, cx + active_w, y_center + dot_d // 2],
                             radius=dot_d // 2, fill=active_rgba)
      cx += active_w + gap
    else:
      draw.ellipse([cx, y_center - dot_d // 2, cx + dot_d, y_center + dot_d // 2],
                   fill=inactive_rgba)
      cx += dot_d + gap
  tx = x0 + pad_x + dots_w + inner_gap
  ty = y_center - ch // 2 - cb[1]
  draw.text((tx, ty), counter, fill=text_rgba, font=fnt)


# ------------------------------------------------------------------ 4 cover style base builders

def _build_bold_meme_base(icon_kind, slide_idx, total):
  """Style 1: Saturated sunny-yellow pop-meme poster + red topic sticker + big comic icon + white headline slab."""
  surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
  ctx = cairo.Context(surf)

  # 1. Saturated flat yellow base (#FFD21F) + playful comic sun-burst wedges
  ctx.set_source_rgb(*_hex_rgb_f("#FFD21F"))
  ctx.rectangle(0, 0, W, H)
  ctx.fill()

  cx_burst, cy_burst = W / 2.0, 620.0
  n_rays = 18
  ctx.set_source_rgba(1.0, 0.90, 0.36, 0.58)
  for k in range(0, n_rays, 2):
    a0 = (k / n_rays) * math.tau
    a1 = ((k + 1) / n_rays) * math.tau
    ctx.move_to(cx_burst, cy_burst)
    ctx.line_to(cx_burst + 1700 * math.cos(a0), cy_burst + 1700 * math.sin(a0))
    ctx.line_to(cx_burst + 1700 * math.cos(a1), cy_burst + 1700 * math.sin(a1))
    ctx.close_path()
    ctx.fill()

  # 2. Bold outer comic poster border
  ctx.set_source_rgb(*_hex_rgb_f("#141414"))
  ctx.set_line_width(14)
  _cairo_rounded_rect(ctx, 28, 28, W - 56, H - 56, 36)
  ctx.stroke()

  # 3. Top red sticker pill for topic (y=124..234) with hard offset shadow
  bx, by, bw, bh = 110, 124, W - 220, 110
  ctx.set_source_rgb(*_hex_rgb_f("#141414"))
  _cairo_rounded_rect(ctx, bx + 10, by + 10, bw, bh, 55)
  ctx.fill()
  ctx.set_source_rgb(*_hex_rgb_f("#E62828"))
  _cairo_rounded_rect(ctx, bx, by, bw, bh, 55)
  ctx.fill_preserve()
  ctx.set_source_rgb(*_hex_rgb_f("#141414"))
  ctx.set_line_width(7)
  ctx.stroke()

  # 4. Big white sticker badge holding ONE huge friendly icon (center y=585, r=230)
  icx, icy, ir = W / 2.0, 585.0, 224.0
  # Hard black comic shadow
  ctx.set_source_rgb(*_hex_rgb_f("#141414"))
  ctx.arc(icx + 14, icy + 14, ir, 0, math.tau)
  ctx.fill()
  # Crisp white circle + thick black outline
  ctx.set_source_rgb(1.0, 1.0, 1.0)
  ctx.arc(icx, icy, ir, 0, math.tau)
  ctx.fill_preserve()
  ctx.set_source_rgb(*_hex_rgb_f("#141414"))
  ctx.set_line_width(11)
  ctx.stroke()

  _draw_friendly_icon(ctx, icon_kind, icx, icy, scale=1.42, mode="pop")

  # Playful pop sparkles around sticker
  _cairo_sparkle(ctx, 195, 435, 34, (0.90, 0.16, 0.16, 1.0))
  _cairo_sparkle(ctx, 885, 460, 28, (0.08, 0.08, 0.08, 1.0))
  _cairo_sparkle(ctx, 855, 735, 34, (1.0, 1.0, 1.0, 1.0))
  _cairo_sparkle(ctx, 215, 720, 24, (1.0, 1.0, 1.0, 1.0))

  # 5. Huge punchy white speech-bubble / comic headline card (y=900..1545)
  hx, hy, hw, hh = 64, 900, W - 128, 645
  # Hard comic drop shadow
  ctx.set_source_rgb(*_hex_rgb_f("#141414"))
  _cairo_rounded_rect(ctx, hx + 14, hy + 14, hw, hh, 40)
  ctx.fill()
  # Crisp white card + thick black border
  ctx.set_source_rgb(1.0, 1.0, 1.0)
  _cairo_rounded_rect(ctx, hx, hy, hw, hh, 40)
  ctx.fill_preserve()
  ctx.set_source_rgb(*_hex_rgb_f("#141414"))
  ctx.set_line_width(11)
  ctx.stroke()
  # Seamless speech-bubble pointer pointing up to the icon (fills over top border seam)
  ctx.set_source_rgb(1.0, 1.0, 1.0)
  ctx.move_to(W / 2.0 - 40, hy + 12)
  ctx.line_to(W / 2.0, hy - 44)
  ctx.line_to(W / 2.0 + 40, hy + 12)
  ctx.close_path()
  ctx.fill()
  ctx.set_source_rgb(*_hex_rgb_f("#141414"))
  ctx.set_line_width(11)
  ctx.set_line_join(cairo.LINE_JOIN_ROUND)
  ctx.move_to(W / 2.0 - 38, hy)
  ctx.line_to(W / 2.0, hy - 44)
  ctx.line_to(W / 2.0 + 38, hy)
  ctx.stroke()
  # Red accent stripe at bottom inside card
  ctx.set_source_rgb(*_hex_rgb_f("#E62828"))
  _cairo_rounded_rect(ctx, W / 2.0 - 120, hy + hh - 30, 240, 12, 6)
  ctx.fill()

  im = _surface_to_pil(surf).convert("RGBA")
  draw = ImageDraw.Draw(im)

  # 6. Swipe-RIGHT CTA pill (jet-black with bright yellow text & › › › chevrons)
  _draw_swipe_right_pill(
      draw,
      fill_rgba=_hex_rgba("#141414", 255),
      chev_rgba=_hex_rgba("#FFD21F", 255),
      border_rgba=_hex_rgba("#FFFFFF", 255),
      border_w=4,
      shadow_offset=(8, 8),
      shadow_rgba=_hex_rgba("#E62828", 255),
      y0=1636, y1=1744,
  )
  _draw_pagination(
      draw, slide_idx, total,
      pill_bg=_hex_rgba("#141414", 235),
      active_rgba=_hex_rgba("#FFD21F", 255),
      inactive_rgba=(255, 255, 255, 115),
      text_rgba=(255, 255, 255, 245),
      border_rgba=(255, 255, 255, 65),
      y_center=1818,
  )

  ass_cfg = {
      "topic_pos": (W // 2, 179),
      "topic_style": ("Topic", 64, "#FFFFFF", "#141414", 3, 0),
      "hook_pos": (W // 2, 1216),
      "hook_style": ("Hook", 198, "#141414", "#FFD21F", 0, 0),
      "hook_fs_2": 182,
      "hook_fs_3": 146,
      "cta_pos": (W // 2 - 48, 1690),
      "cta_style": ("SwipeCTA", 66, "#FFD21F", "#141414", 1, 0),
  }
  return im.convert("RGB"), ass_cfg


def _build_chalk_cafe_base(icon_kind, slide_idx, total):
  """Style 2: Warm neighborhood café chalkboard with wood frame + hand-drawn chalk doodles."""
  # 1. Realistic chalkboard slate texture (#1C2924) with gentle chalk-dust clouds
  rng = np.random.default_rng(42)
  yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
  nx = (xx - W * 0.5) / (W * 0.6)
  ny = (yy - H * 0.45) / (H * 0.55)
  vignette = np.clip(1.0 - 0.22 * (nx * nx + ny * ny), 0.72, 1.05)

  # Subtle chalk smudge clouds (low-freq noise upscaled)
  small = rng.normal(0.0, 1.0, (48, 27)).astype(np.float32)
  smudge = np.array(
      Image.fromarray(((small - small.min()) / (small.max() - small.min() + 1e-6) * 255).astype(np.uint8))
      .resize((W, H), Image.Resampling.BICUBIC)
  ).astype(np.float32) / 255.0
  grain = rng.normal(0.0, 3.2, (H, W)).astype(np.float32)

  r = np.clip((26.0 + 14.0 * smudge) * vignette + grain, 12, 68).astype(np.uint8)
  g = np.clip((41.0 + 16.0 * smudge) * vignette + grain, 18, 82).astype(np.uint8)
  b = np.clip((36.0 + 14.0 * smudge) * vignette + grain, 16, 76).astype(np.uint8)
  base = Image.fromarray(np.stack([r, g, b], axis=-1), "RGB").convert("RGBA")

  # 2. Cairo layer for warm wood frame + wobbly chalk borders + friendly chalk doodle
  surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
  ctx = cairo.Context(surf)

  # Warm walnut café wood border
  frame_w = 34
  ctx.set_source_rgb(*_hex_rgb_f("#6E4427"))
  ctx.rectangle(0, 0, W, frame_w)
  ctx.rectangle(0, H - frame_w, W, frame_w)
  ctx.rectangle(0, 0, frame_w, H)
  ctx.rectangle(W - frame_w, 0, frame_w, H)
  ctx.fill()
  # Wood highlight bevel
  ctx.set_source_rgba(0.75, 0.52, 0.34, 0.75)
  ctx.set_line_width(4)
  ctx.rectangle(frame_w - 2, frame_w - 2, W - 2 * frame_w + 4, H - 2 * frame_w + 4)
  ctx.stroke()

  cream = (0.97, 0.94, 0.88, 0.85)
  butter = (1.0, 0.88, 0.48, 0.90)
  coral = (1.0, 0.57, 0.46, 0.85)

  # Hand-drawn chalk inner frame
  m = 64
  _draw_wobbly_polyline(ctx, [(m, m), (W - m, m), (W - m, H - m), (m, H - m), (m, m)],
                        (0.97, 0.94, 0.88, 0.38), width=4.5, seed=101, passes=1)

  # Top chalk topic banner flourish (y=130..235)
  _draw_wobbly_polyline(ctx, [(160, 232), (W - 160, 232)], butter, width=4.5, seed=102, passes=2)
  _cairo_sparkle(ctx, 130, 178, 18, butter)
  _cairo_sparkle(ctx, W - 130, 178, 18, butter)

  # Soft chalk dashed circle behind the friendly hero doodle (y=585)
  icx, icy = W / 2.0, 585.0
  ctx.save()
  ctx.set_source_rgba(1.0, 0.96, 0.88, 0.22)
  ctx.set_dash([18, 16])
  ctx.set_line_width(4.5)
  ctx.arc(icx, icy, 225, 0, math.tau)
  ctx.stroke()
  ctx.restore()

  _draw_friendly_icon(ctx, icon_kind, icx, icy, scale=1.45, mode="chalk")

  # Playful chalk stars & café doodle swirls around hero
  _cairo_sparkle(ctx, 210, 420, 22, cream)
  _cairo_sparkle(ctx, 875, 445, 26, butter)
  _cairo_sparkle(ctx, 845, 750, 20, coral)
  _cairo_sparkle(ctx, 235, 745, 18, butter)

  # Hand-drawn squiggly chalk underline beneath headline area (y=1515)
  sq = [(210 + k * 44, 1515 + (11 if k % 2 else -11)) for k in range(16)]
  _draw_wobbly_polyline(ctx, sq, coral, width=6.5, seed=109, passes=2)

  # Small chalk divider between illustration and headline (y=870)
  _draw_wobbly_polyline(ctx, [(280, 872), (495, 872)], (0.97, 0.94, 0.88, 0.50), width=4.0, seed=105, passes=1)
  _cairo_sparkle(ctx, W / 2.0, 872, 16, butter)
  _draw_wobbly_polyline(ctx, [(585, 872), (800, 872)], (0.97, 0.94, 0.88, 0.50), width=4.0, seed=106, passes=1)

  im = Image.alpha_composite(base, _surface_to_pil(surf))
  draw = ImageDraw.Draw(im)

  # 3. Swipe-RIGHT CTA pill (warm butter-yellow chalk fill + dark slate text & › › ›)
  _draw_swipe_right_pill(
      draw,
      fill_rgba=_hex_rgba("#FFE17D", 248),
      chev_rgba=_hex_rgba("#1B2723", 255),
      border_rgba=(255, 250, 235, 200),
      border_w=3,
      shadow_offset=(4, 7),
      shadow_rgba=(0, 0, 0, 110),
      y0=1628, y1=1736,
  )
  _draw_pagination(
      draw, slide_idx, total,
      pill_bg=(16, 24, 21, 215),
      active_rgba=_hex_rgba("#FFE17D", 255),
      inactive_rgba=(247, 242, 228, 95),
      text_rgba=(247, 242, 228, 240),
      border_rgba=(247, 242, 228, 70),
      y_center=1806,
  )

  ass_cfg = {
      "topic_pos": (W // 2, 174),
      "topic_style": ("Topic", 66, "#FFE17D", "#121A17", 2, 1),
      "hook_pos": (W // 2, 1192),
      "hook_style": ("Hook", 198, "#FAF5E8", "#121A17", 4, 3),
      "hook_fs_2": 182,
      "hook_fs_3": 146,
      "cta_pos": (W // 2 - 48, 1682),
      "cta_style": ("SwipeCTA", 66, "#1B2723", "#FFE17D", 1, 0),
  }
  return im.convert("RGB"), ass_cfg


def _build_soft_pastel_card_base(icon_kind, slide_idx, total):
  """Style 3: Warm pastel gradient + elevated rounded white card + friendly flat illustration."""
  # 1. Dreamy pastel gradient (warm cream-peach -> soft blush -> gentle mint)
  t = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
  c0 = np.array([255.0, 243.0, 228.0], dtype=np.float32)  # #FFF3E4 warm cream
  c1 = np.array([252.0, 228.0, 220.0], dtype=np.float32)  # #FCE4DC soft peach
  c2 = np.array([228.0, 242.0, 238.0], dtype=np.float32)  # #E4F2EE soft mint
  mid = np.where(t < 0.55, t / 0.55, (t - 0.55) / 0.45)
  rgb = np.where(
      t[:, :, None] < 0.55,
      c0 * (1.0 - mid[:, :, None]) + c1 * mid[:, :, None],
      c1 * (1.0 - mid[:, :, None]) + c2 * mid[:, :, None],
  )
  grad = np.broadcast_to(rgb, (H, W, 3)).astype(np.uint8)
  base = Image.fromarray(grad, "RGB").convert("RGBA")

  # Soft translucent pastel bokeh blobs
  bokeh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
  bd = ImageDraw.Draw(bokeh)
  bd.ellipse([-140, -100, 440, 480], fill=(255, 206, 178, 95))
  bd.ellipse([680, 180, 1260, 760], fill=(182, 228, 218, 95))
  bd.ellipse([-120, 1340, 480, 1940], fill=(252, 212, 168, 95))
  bokeh = bokeh.filter(ImageFilter.GaussianBlur(radius=60))
  base = Image.alpha_composite(base, bokeh)

  # 2. Soft diffused drop-shadow for the elevated white main card (y=292..1568)
  cx0, cy0, cx1, cy1 = 68, 292, W - 68, 1568
  sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
  sd = ImageDraw.Draw(sh)
  sd.rounded_rectangle([cx0 + 6, cy0 + 22, cx1 + 6, cy1 + 22], radius=50, fill=(65, 55, 50, 42))
  sh = sh.filter(ImageFilter.GaussianBlur(radius=24))
  base = Image.alpha_composite(base, sh)

  # 3. Cairo layer for crisp top pill + white card + pastel illustration medallion + dots
  surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
  ctx = cairo.Context(surf)

  # Top soft frosted-white topic pill (y=128..224)
  _cairo_rounded_rect(ctx, 132, 128, W - 264, 96, 48)
  ctx.set_source_rgba(1.0, 1.0, 1.0, 0.88)
  ctx.fill_preserve()
  ctx.set_source_rgba(0.88, 0.35, 0.28, 0.35)
  ctx.set_line_width(3)
  ctx.stroke()
  # Warm coral dot on right end (RTL start)
  ctx.set_source_rgb(*_hex_rgb_f("#E05A47"))
  ctx.arc(W - 178, 176, 11, 0, math.tau)
  ctx.fill()

  # Main rounded white card
  _cairo_rounded_rect(ctx, cx0, cy0, cx1 - cx0, cy1 - cy0, 48)
  ctx.set_source_rgb(1.0, 1.0, 1.0)
  ctx.fill_preserve()
  ctx.set_source_rgba(0.16, 0.22, 0.30, 0.08)
  ctx.set_line_width(3)
  ctx.stroke()

  # Soft warm pastel illustration backdrop inside top half of card (y=346..870)
  _cairo_rounded_rect(ctx, cx0 + 42, cy0 + 48, (cx1 - cx0) - 84, 510, 36)
  ctx.set_source_rgb(*_hex_rgb_f("#FFF5EC"))
  ctx.fill()
  # Gentle mint circle behind friendly icon
  icx, icy = W / 2.0, cy0 + 303.0
  ctx.set_source_rgba(0.82, 0.93, 0.90, 0.72)
  ctx.arc(icx, icy, 196, 0, math.tau)
  ctx.fill()

  _draw_friendly_icon(ctx, icon_kind, icx, icy, scale=1.36, mode="pastel")

  # Friendly 3-dot pastel divider between illustration & headline
  for dx, col in ((-34, "#E05A47"), (0, "#F4B459"), (34, "#3AA69B")):
    ctx.set_source_rgb(*_hex_rgb_f(col))
    ctx.arc(W / 2.0 + dx, 922, 8, 0, math.tau)
    ctx.fill()

  im = Image.alpha_composite(base, _surface_to_pil(surf))
  draw = ImageDraw.Draw(im)

  # 4. Swipe-RIGHT CTA pill (warm coral-terracotta + crisp white text & › › ›)
  _draw_swipe_right_pill(
      draw,
      fill_rgba=_hex_rgba("#E05A47", 255),
      chev_rgba=(255, 255, 255, 255),
      border_rgba=(255, 255, 255, 160),
      border_w=3,
      shadow_offset=(4, 10),
      shadow_rgba=(180, 70, 55, 65),
      y0=1636, y1=1744,
  )
  _draw_pagination(
      draw, slide_idx, total,
      pill_bg=_hex_rgba("#1E293B", 225),
      active_rgba=_hex_rgba("#E05A47", 255),
      inactive_rgba=(255, 255, 255, 110),
      text_rgba=(255, 255, 255, 240),
      border_rgba=(255, 255, 255, 45),
      y_center=1818,
  )

  ass_cfg = {
      "topic_pos": (W // 2 - 14, 176),
      "topic_style": ("Topic", 64, "#1E293B", "#FFFFFF", 0, 0),
      "hook_pos": (W // 2, 1236),
      "hook_style": ("Hook", 188, "#1E293B", "#FFFFFF", 0, 0),
      "hook_fs_2": 174,
      "hook_fs_3": 140,
      "cta_pos": (W // 2 - 48, 1690),
      "cta_style": ("SwipeCTA", 66, "#FFFFFF", "#E05A47", 1, 0),
  }
  return im.convert("RGB"), ass_cfg


def _build_photo_overlay_base(icon_kind, slide_idx, total, bg_image=None):
  """Style 4: Warm real-life home photo backdrop (depth-blurred & graded) + magazine cover overlay."""
  photo_p = Path(bg_image) if bg_image else (ROOT / "assets" / "outro_bg.jpg")
  if photo_p.exists():
    im = Image.open(photo_p).convert("RGB")
    sw, sh = im.size
    scale = max(W / sw, H / sh)
    nw, nh = int(round(sw * scale)), int(round(sh * scale))
    im = im.resize((nw, nh), Image.Resampling.LANCZOS)
    left = (nw - W) // 2
    top = (nh - H) // 2
    im = im.crop((left, top, left + W, top + H))
    # Subtle warm editorial depth-of-field blur + golden contrast polish
    im = im.filter(ImageFilter.GaussianBlur(radius=6.5))
    im = ImageEnhance.Contrast(im).enhance(1.08)
    im = ImageEnhance.Color(im).enhance(1.12)
    im = ImageEnhance.Brightness(im).enhance(0.84)
    im = im.convert("RGBA")
  else:
    # Procedural warm cozy home-interior sunset wall fallback
    yy = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
    r = np.clip(95.0 - 55.0 * yy, 24, 110).astype(np.uint8)
    g = np.clip(64.0 - 38.0 * yy, 18, 80).astype(np.uint8)
    b = np.clip(46.0 - 26.0 * yy, 14, 60).astype(np.uint8)
    im = Image.fromarray(np.broadcast_to(np.stack([r, g, b], axis=-1), (H, W, 3)), "RGB").convert("RGBA")

  # Editorial top + deep bottom gradient scrim so white/gold typography pops like a magazine cover
  scrim = np.zeros((H, W, 4), dtype=np.uint8)
  ys = np.arange(H, dtype=np.float32)
  top_a = np.clip((340.0 - ys) / 340.0, 0.0, 1.0) ** 1.4 * 155.0
  bot_a = np.clip((ys - 660.0) / (H - 660.0), 0.0, 1.0) ** 1.25 * 228.0
  alpha = np.clip(np.maximum(top_a, bot_a), 0, 232).astype(np.uint8)
  scrim[:, :, 0] = 10
  scrim[:, :, 1] = 12
  scrim[:, :, 2] = 16
  scrim[:, :, 3] = alpha[:, None]
  im = Image.alpha_composite(im, Image.fromarray(scrim, "RGBA"))

  # Crisp magazine chrome via cairo
  surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
  ctx = cairo.Context(surf)

  # Subtle hairline magazine frame
  ctx.set_source_rgba(1.0, 0.96, 0.88, 0.28)
  ctx.set_line_width(2.5)
  _cairo_rounded_rect(ctx, 36, 36, W - 72, H - 72, 24)
  ctx.stroke()

  # Top breaking/guide frosted-glass badge (y=124..224) with glowing coral-red live dot
  _cairo_rounded_rect(ctx, 112, 124, W - 224, 100, 50)
  ctx.set_source_rgba(12 / 255.0, 15 / 255.0, 22 / 255.0, 0.78)
  ctx.fill_preserve()
  ctx.set_source_rgba(1.0, 0.84, 0.31, 0.72)
  ctx.set_line_width(3)
  ctx.stroke()
  # Live indicator dot (RTL start on right)
  ctx.set_source_rgba(1.0, 0.30, 0.25, 0.35)
  ctx.arc(W - 160, 174, 20, 0, math.tau)
  ctx.fill()
  ctx.set_source_rgb(*_hex_rgb_f("#FF453A"))
  ctx.arc(W - 160, 174, 10, 0, math.tau)
  ctx.fill()

  # Editorial frosted headline glass band (y=935..1560) with bold golden right-edge accent bar
  _cairo_rounded_rect(ctx, 56, 945, W - 112, 608, 34)
  ctx.set_source_rgba(10 / 255.0, 13 / 255.0, 18 / 255.0, 0.62)
  ctx.fill_preserve()
  ctx.set_source_rgba(1.0, 1.0, 1.0, 0.16)
  ctx.set_line_width(2.5)
  ctx.stroke()

  # Bold golden-amber magazine vertical bar on right edge (RTL reading start)
  _cairo_rounded_rect(ctx, W - 86, 1005, 12, 488, 6)
  ctx.set_source_rgb(*_hex_rgb_f("#FFD54F"))
  ctx.fill()

  # Subtle golden top accent bar inside headline glass
  _cairo_rounded_rect(ctx, W / 2.0 - 90, 962, 180, 7, 4)
  ctx.set_source_rgb(*_hex_rgb_f("#FFD54F"))
  ctx.fill()

  im = Image.alpha_composite(im, _surface_to_pil(surf))
  draw = ImageDraw.Draw(im)

  # Swipe-RIGHT CTA pill (luminous warm gold + deep espresso text & › › ›)
  _draw_swipe_right_pill(
      draw,
      fill_rgba=_hex_rgba("#FFD54F", 252),
      chev_rgba=_hex_rgba("#121418", 255),
      border_rgba=(255, 255, 255, 160),
      border_w=3,
      shadow_offset=(4, 9),
      shadow_rgba=(0, 0, 0, 125),
      y0=1636, y1=1744,
  )
  _draw_pagination(
      draw, slide_idx, total,
      pill_bg=(12, 15, 20, 210),
      active_rgba=_hex_rgba("#FFD54F", 255),
      inactive_rgba=(255, 255, 255, 110),
      text_rgba=(255, 255, 255, 240),
      border_rgba=(255, 213, 79, 85),
      y_center=1818,
  )

  ass_cfg = {
      "topic_pos": (W // 2 - 14, 174),
      "topic_style": ("Topic", 64, "#FFFFFF", "#000000", 2, 1),
      "hook_pos": (W // 2 - 12, 1252),
      "hook_style": ("Hook", 198, "#FFFFFF", "#0A0C10", 6, 4),
      "hook_fs_2": 182,
      "hook_fs_3": 146,
      "cta_pos": (W // 2 - 48, 1690),
      "cta_style": ("SwipeCTA", 66, "#121418", "#FFD54F", 1, 0),
  }
  return im.convert("RGB"), ass_cfg


# ------------------------------------------------------------------ ASS burning & public API

def _style_line(name, font, size, fg_hex, out_hex, out_w, shadow):
  fg = _hex_ass(fg_hex)
  oc = _hex_ass(out_hex)
  return (
      f"Style: {name},{font},{size},{fg},&H00FFFFFF,{oc},&H80000000,"
      f"-1,0,0,0,100,100,0,0,1,{out_w},{shadow},5,75,75,0,1"
  )


def _burn_cover_ass(base_png, ass_path, out_jpg, quality=92):
  ass_arg = Path(ass_path).as_posix().replace(":", r"\:")
  tmp_png = Path(out_jpg).with_suffix(".tmp_cover_burned.png")
  subprocess.run(
      ["ffmpeg", "-y", "-loglevel", "error", "-i", str(base_png),
       "-vf", f"ass='{ass_arg}'{_fonts_opt()}",
       "-frames:v", "1", "-update", "1", str(tmp_png)],
      check=True,
  )
  im = Image.open(tmp_png).convert("RGB")
  im.save(out_jpg, "JPEG", quality=int(quality), subsampling=0, optimize=True)
  tmp_png.unlink(missing_ok=True)


def render_cover(
    hook_text,
    topic,
    style,
    out_path,
    swipe_cta=DEFAULT_SWIPE_CTA,
    *,
    slide_idx=1,
    total=4,
    icon=None,
    photo_path=None,
    bg_image=None,
    quality=92,
    font="Noto Sans Arabic",
):
  """Render a friendly, non-technical 1080x1920 sRGB JPEG carousel Slide 1 cover.

  Args:
    hook_text: Arabic cover headline (1-3 punchy lines).
    topic: Short Arabic topic/category badge label.
    style: One of `bold-meme`, `chalk-cafe`, `soft-pastel-card`, `photo-overlay` (or alias).
    out_path: Destination `.jpg` path (parent dirs created automatically).
    swipe_cta: Bottom swipe-right label (default `"اسحب لليمين"`).
    photo_path: Optional real-photo path for `photo-overlay` (falls back to `assets/outro_bg.jpg`).
  Returns:
    Path to the written 1080x1920 sRGB JPEG file.
  """
  slug = resolve_cover_style(style)
  out_p = Path(out_path)
  out_p.parent.mkdir(parents=True, exist_ok=True)

  icon_kind = _pick_icon(hook_text, topic, override=icon)
  if slug == "bold-meme":
    base_im, cfg = _build_bold_meme_base(icon_kind, slide_idx, total)
  elif slug == "chalk-cafe":
    base_im, cfg = _build_chalk_cafe_base(icon_kind, slide_idx, total)
  elif slug == "soft-pastel-card":
    base_im, cfg = _build_soft_pastel_card_base(icon_kind, slide_idx, total)
  else:
    base_im, cfg = _build_photo_overlay_base(icon_kind, slide_idx, total, bg_image=(photo_path or bg_image))

  hl = _split_headline(hook_text)
  n_lines = hl.count("\n") + 1
  if n_lines >= 3:
    target_fs = cfg["hook_fs_3"]
  elif n_lines == 2:
    target_fs = cfg["hook_fs_2"]
  else:
    target_fs = cfg["hook_style"][1]
  # Keep wide Latin words (e.g. `faux plafond`, `multiprise`) comfortably inside card margins
  max_vis = max((_visual_len(ln) for ln in hl.split("\n")), default=0)
  if max_vis > 13.0:
    target_fs = min(target_fs, max(100, int(2350 / max_vis)))
  fs_tag = f"\\fs{target_fs}" if target_fs != cfg["hook_style"][1] else ""

  # On photo-overlay, give the final line a warm golden editorial pop when 2+ lines
  if slug == "photo-overlay" and "\n" in hl:
    parts = hl.split("\n")
    parts[-1] = "{\\c&H004FD5FF&}" + _ass_escape(parts[-1]) + "{\\c&H00FFFFFF&}"
    hook_body = "\\N".join([_ass_escape(p) for p in parts[:-1]] + [parts[-1]])
  elif slug == "bold-meme" and "\n" in hl:
    parts = hl.split("\n")
    parts[-1] = "{\\c&H002828E6&}" + _ass_escape(parts[-1]) + "{\\c&H00141414&}"
    hook_body = "\\N".join([_ass_escape(p) for p in parts[:-1]] + [parts[-1]])
  elif slug == "chalk-cafe" and "\n" in hl:
    parts = hl.split("\n")
    parts[-1] = "{\\c&H007DE1FF&}" + _ass_escape(parts[-1]) + "{\\c&H00E8F5FA&}"
    hook_body = "\\N".join([_ass_escape(p) for p in parts[:-1]] + [parts[-1]])
  elif slug == "soft-pastel-card" and "\n" in hl:
    parts = hl.split("\n")
    parts[-1] = "{\\c&H00475AE0&}" + _ass_escape(parts[-1]) + "{\\c&H003B291E&}"
    hook_body = "\\N".join([_ass_escape(p) for p in parts[:-1]] + [parts[-1]])
  else:
    hook_body = _ass_escape(hl)

  topic_clean = _short_topic(topic)
  t_vis = _visual_len(topic_clean)
  t_base = cfg["topic_style"][1]
  t_fs = f"\\fs{max(44, int(t_base * 34.0 / t_vis))}" if t_vis > 34 else ""
  cta_clean = _clean_text(swipe_cta) or DEFAULT_SWIPE_CTA

  styles_defs = [
      _style_line(cfg["topic_style"][0], font, *cfg["topic_style"][1:]),
      _style_line(cfg["hook_style"][0], font, *cfg["hook_style"][1:]),
      _style_line(cfg["cta_style"][0], font, *cfg["cta_style"][1:]),
  ]

  tx, ty = cfg["topic_pos"]
  hx, hy = cfg["hook_pos"]
  cx, cy = cfg["cta_pos"]

  # Wrap each line of hook_body cleanly for RTL without breaking inline ASS color tags
  hook_rtl_lines = []
  for seg in hook_body.split("\\N"):
    hook_rtl_lines.append(_rtl_ass(seg))
  hook_dialogue = f"{{\\q2\\an5\\pos({hx},{hy}){fs_tag}}}" + "\\N".join(hook_rtl_lines)

  lines = [
      "[Script Info]",
      "ScriptType: v4.00+",
      f"PlayResX: {W}",
      f"PlayResY: {H}",
      "WrapStyle: 0",
      "",
      "[V4+ Styles]",
      "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
      *styles_defs,
      "",
      "[Events]",
      "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
      f"Dialogue: 0,0:00:00.00,0:00:05.00,Topic,,0,0,0,,{_rtl_ass(f'{{\\q2\\an5\\pos({tx},{ty}){t_fs}}}{_ass_escape(topic_clean)}')}",
      f"Dialogue: 0,0:00:00.00,0:00:05.00,Hook,,0,0,0,,{hook_dialogue}",
      f"Dialogue: 0,0:00:00.00,0:00:05.00,SwipeCTA,,0,0,0,,{_rtl_ass(f'{{\\q2\\an5\\pos({cx},{cy})}}{_ass_escape(cta_clean)}')}",
  ]

  with tempfile.TemporaryDirectory(prefix="cover_style_") as td:
    tmp_base = Path(td) / "base.png"
    tmp_ass = Path(td) / "cover.ass"
    base_im.save(tmp_base, "PNG")
    tmp_ass.write_text("\n".join(lines) + "\n", encoding="utf-8")
    _burn_cover_ass(tmp_base, tmp_ass, out_p, quality=quality)

  return out_p


# ------------------------------------------------------------------ Slides 2..N cohesive point builders

def _draw_step_circle(ctx, cx, cy, r, fill_hex, ring_hex, text_hex, step_num, lw=6.0):
  """Draw a crisp circular step badge (1 / 2 / 3) on the right (RTL start) of point titles."""
  ctx.save()
  ctx.arc(cx, cy, r, 0, math.tau)
  ctx.set_source_rgb(*_hex_rgb_f(fill_hex))
  ctx.fill_preserve()
  ctx.set_source_rgb(*_hex_rgb_f(ring_hex))
  ctx.set_line_width(lw)
  ctx.stroke()
  ctx.restore()
  return (cx, cy, r, text_hex, str(step_num))


def _stamp_step_digit(draw, badge_info):
  cx, cy, r, text_hex, label = badge_info
  fnt = _load_latin_font(int(r * 1.12))
  bb = draw.textbbox((0, 0), label, font=fnt)
  tw, th = bb[2] - bb[0], bb[3] - bb[1]
  draw.text((cx - tw / 2 - bb[0], cy - th / 2 - bb[1] - 2), label, fill=_hex_rgba(text_hex, 255), font=fnt)


def _draw_phone_cta_pill(draw, fill_rgba, border_rgba, y0=1636, y1=1744, shadow_offset=(4, 8), shadow_rgba=(0, 0, 0, 95)):
  px0, px1 = 68, W - 68
  rad = (y1 - y0) // 2
  if shadow_rgba:
    dx, dy = shadow_offset
    draw.rounded_rectangle([px0 + dx, y0 + dy, px1 + dx, y1 + dy], radius=rad, fill=shadow_rgba)
  draw.rounded_rectangle([px0, y0, px1, y1], radius=rad, fill=fill_rgba, outline=border_rgba, width=4)


def _build_bold_meme_point_base(icon_kind, step_num, slide_idx, total, is_last_story=False):
  """Slides 2..N in `bold-meme`: sunburst yellow + red title slab + step badge + sticker icon + white takeaway card."""
  surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
  ctx = cairo.Context(surf)

  # 1. Sunny pop-yellow sunburst base
  ctx.set_source_rgb(*_hex_rgb_f("#FFD21F"))
  ctx.rectangle(0, 0, W, H)
  ctx.fill()
  cx_b, cy_b = W / 2.0, 645.0
  ctx.set_source_rgba(1.0, 0.90, 0.36, 0.56)
  for k in range(0, 18, 2):
    a0, a1 = (k / 18) * math.tau, ((k + 1) / 18) * math.tau
    ctx.move_to(cx_b, cy_b)
    ctx.line_to(cx_b + 1700 * math.cos(a0), cy_b + 1700 * math.sin(a0))
    ctx.line_to(cx_b + 1700 * math.cos(a1), cy_b + 1700 * math.sin(a1))
    ctx.close_path()
    ctx.fill()

  # Outer comic frame
  ctx.set_source_rgb(*_hex_rgb_f("#141414"))
  ctx.set_line_width(14)
  _cairo_rounded_rect(ctx, 28, 28, W - 56, H - 56, 36)
  ctx.stroke()

  # 2. Top bold red title slab (y=114..324) with hard offset shadow + yellow step circle on right (RTL start)
  tx, ty, tw, th = 64, 114, W - 128, 210
  ctx.set_source_rgb(*_hex_rgb_f("#141414"))
  _cairo_rounded_rect(ctx, tx + 11, ty + 11, tw, th, 34)
  ctx.fill()
  ctx.set_source_rgb(*_hex_rgb_f("#E62828"))
  _cairo_rounded_rect(ctx, tx, ty, tw, th, 34)
  ctx.fill_preserve()
  ctx.set_source_rgb(*_hex_rgb_f("#141414"))
  ctx.set_line_width(9)
  ctx.stroke()
  badge = _draw_step_circle(ctx, tx + tw - 76, ty + th / 2.0, 48, "#FFD21F", "#141414", "#141414", step_num, lw=7.0)

  # 3. Big circular white sticker emblem with friendly icon (center y=636, r=204)
  icx, icy, ir = W / 2.0, 636.0, 204.0
  ctx.set_source_rgb(*_hex_rgb_f("#141414"))
  ctx.arc(icx + 13, icy + 13, ir, 0, math.tau)
  ctx.fill()
  ctx.set_source_rgb(1.0, 1.0, 1.0)
  ctx.arc(icx, icy, ir, 0, math.tau)
  ctx.fill_preserve()
  ctx.set_source_rgb(*_hex_rgb_f("#141414"))
  ctx.set_line_width(10)
  ctx.stroke()
  _draw_friendly_icon(ctx, icon_kind, icx, icy, scale=1.30, mode="pop")
  _cairo_sparkle(ctx, 205, 500, 28, (0.90, 0.16, 0.16, 1.0))
  _cairo_sparkle(ctx, 875, 520, 24, (0.08, 0.08, 0.08, 1.0))
  _cairo_sparkle(ctx, 855, 765, 28, (1.0, 1.0, 1.0, 1.0))

  # 4. Crisp white comic takeaway card (y=934..1554)
  hx, hy, hw, hh = 64, 934, W - 128, 620
  ctx.set_source_rgb(*_hex_rgb_f("#141414"))
  _cairo_rounded_rect(ctx, hx + 13, hy + 13, hw, hh, 38)
  ctx.fill()
  ctx.set_source_rgb(1.0, 1.0, 1.0)
  _cairo_rounded_rect(ctx, hx, hy, hw, hh, 38)
  ctx.fill_preserve()
  ctx.set_source_rgb(*_hex_rgb_f("#141414"))
  ctx.set_line_width(10)
  ctx.stroke()
  ctx.set_source_rgb(*_hex_rgb_f("#E62828"))
  _cairo_rounded_rect(ctx, W / 2.0 - 110, hy + hh - 28, 220, 11, 5)
  ctx.fill()

  im = _surface_to_pil(surf).convert("RGBA")
  draw = ImageDraw.Draw(im)
  _stamp_step_digit(draw, badge)

  if is_last_story:
    _draw_phone_cta_pill(draw, _hex_rgba("#141414", 255), _hex_rgba("#FFFFFF", 255),
                         y0=1636, y1=1744, shadow_offset=(8, 8), shadow_rgba=_hex_rgba("#E62828", 255))
  else:
    _draw_swipe_right_pill(
        draw,
        fill_rgba=_hex_rgba("#141414", 255),
        chev_rgba=_hex_rgba("#FFD21F", 255),
        border_rgba=_hex_rgba("#FFFFFF", 255),
        border_w=4,
        shadow_offset=(8, 8),
        shadow_rgba=_hex_rgba("#E62828", 255),
        y0=1636, y1=1744,
    )
  _draw_pagination(
      draw, slide_idx, total,
      pill_bg=_hex_rgba("#141414", 235),
      active_rgba=_hex_rgba("#FFD21F", 255),
      inactive_rgba=(255, 255, 255, 115),
      text_rgba=(255, 255, 255, 245),
      border_rgba=(255, 255, 255, 65),
      y_center=1818,
  )

  ass_cfg = {
      "title_pos": (W // 2 - 48, 219),
      "title_style": ("SlideTitle", 86, "#FFFFFF", "#141414", 3, 0),
      "body_pos": (W // 2, 1236),
      "body_style": ("Takeaway", 82, "#141414", "#FFFFFF", 0, 0),
      "cta_pos": (W // 2 - 48, 1690),
      "cta_style": ("SwipeCTA", 66, "#FFD21F", "#141414", 1, 0),
      "phone_pos": (W // 2, 1690),
      "phone_style": ("PhoneCTA", 58, "#FFD21F", "#141414", 2, 0),
  }
  return im.convert("RGB"), ass_cfg


def _build_chalk_cafe_point_base(icon_kind, step_num, slide_idx, total, is_last_story=False):
  """Slides 2..N in `chalk-cafe`: slate chalkboard + walnut wood frame + chalk step circle + doodle."""
  rng = np.random.default_rng(42 + int(step_num))
  yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
  nx = (xx - W * 0.5) / (W * 0.6)
  ny = (yy - H * 0.45) / (H * 0.55)
  vignette = np.clip(1.0 - 0.22 * (nx * nx + ny * ny), 0.72, 1.05)
  small = rng.normal(0.0, 1.0, (48, 27)).astype(np.float32)
  smudge = np.array(
      Image.fromarray(((small - small.min()) / (small.max() - small.min() + 1e-6) * 255).astype(np.uint8))
      .resize((W, H), Image.Resampling.BICUBIC)
  ).astype(np.float32) / 255.0
  grain = rng.normal(0.0, 3.2, (H, W)).astype(np.float32)
  r = np.clip((26.0 + 14.0 * smudge) * vignette + grain, 12, 68).astype(np.uint8)
  g = np.clip((41.0 + 16.0 * smudge) * vignette + grain, 18, 82).astype(np.uint8)
  b = np.clip((36.0 + 14.0 * smudge) * vignette + grain, 16, 76).astype(np.uint8)
  base = Image.fromarray(np.stack([r, g, b], axis=-1), "RGB").convert("RGBA")

  surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
  ctx = cairo.Context(surf)
  frame_w = 34
  ctx.set_source_rgb(*_hex_rgb_f("#6E4427"))
  ctx.rectangle(0, 0, W, frame_w)
  ctx.rectangle(0, H - frame_w, W, frame_w)
  ctx.rectangle(0, 0, frame_w, H)
  ctx.rectangle(W - frame_w, 0, frame_w, H)
  ctx.fill()
  ctx.set_source_rgba(0.75, 0.52, 0.34, 0.75)
  ctx.set_line_width(4)
  ctx.rectangle(frame_w - 2, frame_w - 2, W - 2 * frame_w + 4, H - 2 * frame_w + 4)
  ctx.stroke()

  cream = (0.97, 0.94, 0.88, 0.85)
  butter = (1.0, 0.88, 0.48, 0.92)
  coral = (1.0, 0.57, 0.46, 0.88)
  m = 64
  _draw_wobbly_polyline(ctx, [(m, m), (W - m, m), (W - m, H - m), (m, H - m), (m, m)],
                        (0.97, 0.94, 0.88, 0.38), width=4.5, seed=201 + step_num, passes=1)

  # Top chalk step circle + title underline (y=334)
  badge = _draw_step_circle(ctx, W - 150, 224, 46, "#FFE17D", "#FAF5E8", "#1B2723", step_num, lw=4.5)
  _draw_wobbly_polyline(ctx, [(112, 336), (W - 112, 336)], butter, width=5.0, seed=210 + step_num, passes=2)

  # Center dashed chalk medallion + doodle icon (y=630)
  icx, icy = W / 2.0, 630.0
  ctx.save()
  ctx.set_source_rgba(1.0, 0.96, 0.88, 0.22)
  ctx.set_dash([18, 16])
  ctx.set_line_width(4.5)
  ctx.arc(icx, icy, 206, 0, math.tau)
  ctx.stroke()
  ctx.restore()
  _draw_friendly_icon(ctx, icon_kind, icx, icy, scale=1.34, mode="chalk")
  _cairo_sparkle(ctx, 215, 480, 20, cream)
  _cairo_sparkle(ctx, 865, 505, 24, butter)
  _cairo_sparkle(ctx, 845, 765, 18, coral)

  # Chalk divider (y=900) + bottom squiggly chalk underline (y=1525)
  _draw_wobbly_polyline(ctx, [(280, 902), (495, 902)], (0.97, 0.94, 0.88, 0.48), width=4.0, seed=220 + step_num, passes=1)
  _cairo_sparkle(ctx, W / 2.0, 902, 16, butter)
  _draw_wobbly_polyline(ctx, [(585, 902), (800, 902)], (0.97, 0.94, 0.88, 0.48), width=4.0, seed=230 + step_num, passes=1)
  sq = [(210 + k * 44, 1525 + (10 if k % 2 else -10)) for k in range(16)]
  _draw_wobbly_polyline(ctx, sq, coral, width=6.0, seed=240 + step_num, passes=2)

  im = Image.alpha_composite(base, _surface_to_pil(surf))
  draw = ImageDraw.Draw(im)
  _stamp_step_digit(draw, badge)

  if is_last_story:
    _draw_phone_cta_pill(draw, (14, 21, 18, 240), _hex_rgba("#FFE17D", 235), y0=1628, y1=1736)
  else:
    _draw_swipe_right_pill(
        draw,
        fill_rgba=_hex_rgba("#FFE17D", 248),
        chev_rgba=_hex_rgba("#1B2723", 255),
        border_rgba=(255, 250, 235, 200),
        border_w=3,
        shadow_offset=(4, 7),
        shadow_rgba=(0, 0, 0, 110),
        y0=1628, y1=1736,
    )
  _draw_pagination(
      draw, slide_idx, total,
      pill_bg=(16, 24, 21, 215),
      active_rgba=_hex_rgba("#FFE17D", 255),
      inactive_rgba=(247, 242, 228, 95),
      text_rgba=(247, 242, 228, 240),
      border_rgba=(247, 242, 228, 70),
      y_center=1806,
  )

  ass_cfg = {
      "title_pos": (W // 2 - 46, 222),
      "title_style": ("SlideTitle", 86, "#FFE17D", "#121A17", 3, 2),
      "body_pos": (W // 2, 1214),
      "body_style": ("Takeaway", 80, "#FAF5E8", "#121A17", 3, 2),
      "cta_pos": (W // 2 - 48, 1682),
      "cta_style": ("SwipeCTA", 66, "#1B2723", "#FFE17D", 1, 0),
      "phone_pos": (W // 2, 1682),
      "phone_style": ("PhoneCTA", 58, "#FFE17D", "#121A17", 2, 1),
  }
  return im.convert("RGB"), ass_cfg


def _build_soft_pastel_card_point_base(icon_kind, step_num, slide_idx, total, is_last_story=False):
  """Slides 2..N in `soft-pastel-card`: pastel bokeh + unified white card + step circle + flat icon."""
  t = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
  c0 = np.array([255.0, 243.0, 228.0], dtype=np.float32)
  c1 = np.array([252.0, 228.0, 220.0], dtype=np.float32)
  c2 = np.array([228.0, 242.0, 238.0], dtype=np.float32)
  mid = np.where(t < 0.55, t / 0.55, (t - 0.55) / 0.45)
  rgb = np.where(
      t[:, :, None] < 0.55,
      c0 * (1.0 - mid[:, :, None]) + c1 * mid[:, :, None],
      c1 * (1.0 - mid[:, :, None]) + c2 * mid[:, :, None],
  )
  base = Image.fromarray(np.broadcast_to(rgb, (H, W, 3)).astype(np.uint8), "RGB").convert("RGBA")

  bokeh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
  bd = ImageDraw.Draw(bokeh)
  bd.ellipse([-140, -100, 440, 480], fill=(255, 206, 178, 95))
  bd.ellipse([680, 180, 1260, 760], fill=(182, 228, 218, 95))
  bd.ellipse([-120, 1340, 480, 1940], fill=(252, 212, 168, 95))
  base = Image.alpha_composite(base, bokeh.filter(ImageFilter.GaussianBlur(radius=60)))

  # Unified elevated white card (y=120..1568)
  cx0, cy0, cx1, cy1 = 68, 120, W - 68, 1568
  sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
  ImageDraw.Draw(sh).rounded_rectangle([cx0 + 6, cy0 + 22, cx1 + 6, cy1 + 22], radius=50, fill=(65, 55, 50, 42))
  base = Image.alpha_composite(base, sh.filter(ImageFilter.GaussianBlur(radius=24)))

  surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
  ctx = cairo.Context(surf)
  _cairo_rounded_rect(ctx, cx0, cy0, cx1 - cx0, cy1 - cy0, 48)
  ctx.set_source_rgb(1.0, 1.0, 1.0)
  ctx.fill_preserve()
  ctx.set_source_rgba(0.16, 0.22, 0.30, 0.08)
  ctx.set_line_width(3)
  ctx.stroke()

  # Soft warm top header band inside card (y=154..332) + coral step badge on right (RTL start)
  _cairo_rounded_rect(ctx, cx0 + 36, cy0 + 34, (cx1 - cx0) - 72, 176, 30)
  ctx.set_source_rgb(*_hex_rgb_f("#FFF5EC"))
  ctx.fill()
  badge = _draw_step_circle(ctx, cx1 - 102, cy0 + 122, 44, "#E05A47", "#FFFFFF", "#FFFFFF", step_num, lw=4.0)

  # Pastel illustration medallion panel (y=360..872)
  _cairo_rounded_rect(ctx, cx0 + 42, 362, (cx1 - cx0) - 84, 500, 36)
  ctx.set_source_rgb(*_hex_rgb_f("#F5FAF8"))
  ctx.fill()
  icx, icy = W / 2.0, 612.0
  ctx.set_source_rgba(0.99, 0.90, 0.84, 0.72)
  ctx.arc(icx, icy, 188, 0, math.tau)
  ctx.fill()
  _draw_friendly_icon(ctx, icon_kind, icx, icy, scale=1.28, mode="pastel")

  # 3-dot pastel divider
  for dx, col in ((-34, "#E05A47"), (0, "#F4B459"), (34, "#3AA69B")):
    ctx.set_source_rgb(*_hex_rgb_f(col))
    ctx.arc(W / 2.0 + dx, 916, 8, 0, math.tau)
    ctx.fill()

  im = Image.alpha_composite(base, _surface_to_pil(surf))
  draw = ImageDraw.Draw(im)
  _stamp_step_digit(draw, badge)

  if is_last_story:
    _draw_phone_cta_pill(draw, _hex_rgba("#1E293B", 248), _hex_rgba("#F4B459", 240), y0=1636, y1=1744)
  else:
    _draw_swipe_right_pill(
        draw,
        fill_rgba=_hex_rgba("#E05A47", 255),
        chev_rgba=(255, 255, 255, 255),
        border_rgba=(255, 255, 255, 160),
        border_w=3,
        shadow_offset=(4, 10),
        shadow_rgba=(180, 70, 55, 65),
        y0=1636, y1=1744,
    )
  _draw_pagination(
      draw, slide_idx, total,
      pill_bg=_hex_rgba("#1E293B", 225),
      active_rgba=_hex_rgba("#E05A47", 255),
      inactive_rgba=(255, 255, 255, 110),
      text_rgba=(255, 255, 255, 240),
      border_rgba=(255, 255, 255, 45),
      y_center=1818,
  )

  ass_cfg = {
      "title_pos": (W // 2 - 44, 242),
      "title_style": ("SlideTitle", 84, "#1E293B", "#FFFFFF", 0, 0),
      "body_pos": (W // 2, 1234),
      "body_style": ("Takeaway", 78, "#1E293B", "#FFFFFF", 0, 0),
      "cta_pos": (W // 2 - 48, 1690),
      "cta_style": ("SwipeCTA", 66, "#FFFFFF", "#E05A47", 1, 0),
      "phone_pos": (W // 2, 1690),
      "phone_style": ("PhoneCTA", 58, "#FFD54F", "#1E293B", 2, 0),
  }
  return im.convert("RGB"), ass_cfg


def render_point_slide(
    title,
    takeaway,
    style,
    out_path,
    *,
    step_num=1,
    slide_idx=2,
    total=4,
    swipe_cta=DEFAULT_SWIPE_CTA,
    phone_cta=DEFAULT_PHONE_CTA,
    is_last_story=False,
    icon=None,
    exclude_icons=None,
    quality=92,
    font="Noto Sans Arabic",
):
  """Render a cohesive Slides 2..N point slide in `bold-meme`, `chalk-cafe`, or `soft-pastel-card`."""
  slug = resolve_cover_style(style)
  out_p = Path(out_path)
  out_p.parent.mkdir(parents=True, exist_ok=True)

  icon_kind = _pick_icon(title, takeaway, override=icon, step_num=step_num, exclude=exclude_icons)
  if slug == "bold-meme":
    base_im, cfg = _build_bold_meme_point_base(icon_kind, step_num, slide_idx, total, is_last_story=is_last_story)
  elif slug == "chalk-cafe":
    base_im, cfg = _build_chalk_cafe_point_base(icon_kind, step_num, slide_idx, total, is_last_story=is_last_story)
  else:
    base_im, cfg = _build_soft_pastel_card_point_base(icon_kind, step_num, slide_idx, total, is_last_story=is_last_story)

  # Wrap titles cleanly onto 1-2 lines with ZERO ellipsis truncation
  title_wrapped = _wrap_lines(title, max_vis=28.0, max_lines=2, allow_ellipsis=False)
  t_max_vis = max((_visual_len(ln) for ln in title_wrapped.split("\n")), default=0)
  t_base = cfg["title_style"][1]
  t_fs_val = t_base
  if "\n" in title_wrapped:
    t_fs_val = min(t_fs_val, 78)
  if t_max_vis > 21.0:
    t_fs_val = min(t_fs_val, max(56, int(1620 / t_max_vis)))
  t_fs = f"\\fs{t_fs_val}" if t_fs_val != t_base else ""

  # Bold, mobile-friendly takeaway sizing inside the spacious 600px takeaway card
  body_wrapped = _wrap_lines(takeaway, max_vis=32.0, max_lines=4, allow_ellipsis=False)
  b_lines = body_wrapped.count("\n") + 1
  b_max_vis = max((_visual_len(ln) for ln in body_wrapped.split("\n")), default=0)
  b_base = cfg["body_style"][1]
  b_fs_val = 92 if b_lines <= 2 else (84 if b_lines == 3 else 76)
  if b_max_vis > 28.0:
    b_fs_val = min(b_fs_val, max(64, int(2380 / b_max_vis)))
  b_fs = f"\\fs{b_fs_val}" if b_fs_val != b_base else ""

  styles_defs = [
      _style_line(cfg["title_style"][0], font, *cfg["title_style"][1:]),
      _style_line(cfg["body_style"][0], font, *cfg["body_style"][1:]),
      _style_line(cfg["cta_style"][0], font, *cfg["cta_style"][1:]),
      _style_line(cfg["phone_style"][0], font, *cfg["phone_style"][1:]),
  ]

  tx, ty = cfg["title_pos"]
  bx, by = cfg["body_pos"]
  dialogues = [
      ("SlideTitle", f"{{\\q2\\an5\\pos({tx},{ty}){t_fs}}}{_ass_escape(title_wrapped)}"),
      ("Takeaway", f"{{\\q2\\an5\\pos({bx},{by}){b_fs}}}{_ass_escape(body_wrapped)}"),
  ]
  if is_last_story:
    px, py = cfg["phone_pos"]
    dialogues.append(("PhoneCTA", f"{{\\q2\\an5\\pos({px},{py})}}{_ass_escape(_clean_text(phone_cta) or DEFAULT_PHONE_CTA)}"))
  else:
    cx, cy = cfg["cta_pos"]
    dialogues.append(("SwipeCTA", f"{{\\q2\\an5\\pos({cx},{cy})}}{_ass_escape(_clean_text(swipe_cta) or DEFAULT_SWIPE_CTA)}"))

  lines = [
      "[Script Info]",
      "ScriptType: v4.00+",
      f"PlayResX: {W}",
      f"PlayResY: {H}",
      "WrapStyle: 0",
      "",
      "[V4+ Styles]",
      "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
      *styles_defs,
      "",
      "[Events]",
      "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
      *[f"Dialogue: 0,0:00:00.00,0:00:05.00,{st},,0,0,0,,{_rtl_ass(txt)}" for st, txt in dialogues],
  ]

  with tempfile.TemporaryDirectory(prefix="point_style_") as td:
    tmp_base = Path(td) / "base.png"
    tmp_ass = Path(td) / "point.ass"
    base_im.save(tmp_base, "PNG")
    tmp_ass.write_text("\n".join(lines) + "\n", encoding="utf-8")
    _burn_cover_ass(tmp_base, tmp_ass, out_p, quality=quality)

  return out_p


def stitch_gallery(image_paths, labels, out_path):
  """Stitch cover JPEGs side-by-side into a visual QA contact sheet PNG."""
  tw, th = 360, 640
  pad, hdr = 14, 44
  n = len(image_paths)
  sheet = Image.new("RGB", (pad + n * (tw + pad), pad + hdr + th + pad), (20, 22, 27))
  draw = ImageDraw.Draw(sheet)
  fnt = _load_latin_font(17)
  for k, (sp, lbl) in enumerate(zip(image_paths, labels)):
    x0 = pad + k * (tw + pad)
    draw.rectangle([x0, pad, x0 + tw, pad + hdr], fill=(34, 38, 46))
    draw.text((x0 + 12, pad + 12), f"{k + 1}. {lbl}", fill=(244, 246, 249), font=fnt)
    im = Image.open(sp).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
    sheet.paste(im, (x0, pad + hdr))
    draw.rectangle([x0, pad, x0 + tw - 1, pad + hdr + th - 1], outline=(76, 82, 96), width=2)
  out_p = Path(out_path)
  out_p.parent.mkdir(parents=True, exist_ok=True)
  sheet.save(out_p, "PNG")
  return out_p


def main():
  ap = argparse.ArgumentParser(description="Render friendly, non-technical 9:16 carousel cover JPEGs.")
  ap.add_argument("--hook", required=True, help="Arabic cover hook headline")
  ap.add_argument("--topic", default="", help="Short Arabic topic badge text")
  ap.add_argument("--style", default="bold-meme", help=f"Style ({', '.join(COVER_STYLES)})")
  ap.add_argument("--out", default=None, help="Output JPEG path (single-style mode)")
  ap.add_argument("--swipe-cta", default=DEFAULT_SWIPE_CTA, help="Bottom swipe-right CTA text")
  ap.add_argument("--slides", type=int, default=4, help="Total slides for pagination (default: 4)")
  ap.add_argument("--icon", default=None, help="Optional icon override: rain, house, heater, tv, bulb, bolt")
  ap.add_argument("--photo-path", "--photo", "--bg-image", dest="photo_path", default=None,
                  help="Optional real-photo path for photo-overlay")
  ap.add_argument("--quality", type=int, default=92, help="JPEG quality (default: 92)")
  ap.add_argument("--all-dir", default=None, help="Render all 4 styles into this directory")
  ap.add_argument("--gallery", default=None, help="Optional contact sheet PNG path (with --all-dir)")
  args = ap.parse_args()

  if args.all_dir:
    out_dir = Path(args.all_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for st in COVER_STYLES:
      p = out_dir / f"cover_{st}.jpg"
      render_cover(
          args.hook, args.topic, st, p,
          swipe_cta=args.swipe_cta, total=args.slides,
          icon=args.icon, photo_path=args.photo_path, quality=args.quality,
      )
      paths.append(p)
      print(f"Rendered [{st}] -> {p}")
    if args.gallery:
      gp = stitch_gallery(paths, list(COVER_STYLES), args.gallery)
      print(f"Gallery -> {gp}")
    return

  if not args.out:
    ap.error("Provide --out <file.jpg> or --all-dir <dir>.")
  p = render_cover(
      args.hook, args.topic, args.style, args.out,
      swipe_cta=args.swipe_cta, total=args.slides,
      icon=args.icon, photo_path=args.photo_path, quality=args.quality,
  )
  print(f"Rendered [{resolve_cover_style(args.style)}] -> {p}")


if __name__ == "__main__":
  main()

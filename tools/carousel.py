#!/usr/bin/env python3
"""Swipeable 9:16 photo carousel generator for TikTok Photo Mode & Facebook/Instagram.

Renders 1080x1920 sRGB JPEG slides (slide_01.jpg .. slide_0N.jpg) from any script.json
in any visual style (`3b1b` or any MotionForge style from `tools/anim_styles.py`):
  - Slide 1: high-impact scroll-stopper cover (hook visual + category badge + huge Arabic
    hook headline + punchy swipe-left CTA pill with left chevrons + pagination dots).
  - Slides 2..N: swipeable story slides (settled diagram at t=4.2s + bold Arabic title +
    clean Derja takeaway card + swipe-left cue, with Mohamed's contact CTA bar on the final
    story slide — or the permanent `assets/outro_bg.jpg` photo outro when `include_outro=True`).

ALL Arabic text is shaped and burned via `ffmpeg` + `libass` (`Noto Sans Arabic` with
Unicode RTL embedding), never raw PIL/pycairo.

CLI:
  python3 tools/carousel.py videos/2026-12-13/ghaltat_bannaya/script.json --style 3b1b --slides 4
"""

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import anim_dsl as D  # noqa: E402
import anim_styles as S  # noqa: E402
import cover_styles as CS  # noqa: E402

W, H = 1080, 1920
DEFAULT_SWIPE_CTA = "اسحب لليمين"
DEFAULT_STYLE = "bold-meme"
PREFERRED_STYLES = CS.COVER_STYLES
ILLUSTRATED_PREFERRED_STYLES = ("bold-meme", "chalk-cafe", "soft-pastel-card")
DEFAULT_PHONE_CTA = "تحب استشارة؟ كلّم محمد: 55 39 03 51"
DEFAULT_OUTRO_CARD = [
    "تحب استشارة محترفة؟",
    "كلّم محمد",
    "!55 39 03 51",
    "ولا ابعثلنا في الإنبوكس",
]

# Numbered Arabic point prefixes ("الأولى:", "الثانية:", ...)
_POINT_RE = re.compile(r"^\s*(?:الأولى|الثانية|الثالثة|الرابعة|الخامسة|النقطة)\b")
# Dense harakat to strip for clean static carousel reading while preserving shadda (\u0651)
_HARAKAT_NO_SHADDA_RE = re.compile(r"[\u064B-\u0650\u0652-\u065F\u0670]")
_TAGS_RE = re.compile(r"<[^>]*>|\[[^\]]*\]")


# ------------------------------------------------------------------ path & color helpers

def resolve_carousel_style(name):
  """Resolve a carousel style slug or alias across the 4 preferred non-technical styles + anim_styles."""
  key = str(name or DEFAULT_STYLE).strip().lower().replace("_", "-")
  if key in CS.COVER_ALIASES:
    return CS.COVER_ALIASES[key]
  return S.resolve_style(name)


def carousel_dir(script_path, style="3b1b"):
  """Default output directory for a script's carousel frames."""
  spath = Path(script_path).resolve()
  slug = resolve_carousel_style(style)
  if slug == "3b1b":
    return spath.parent / "frames"
  return spath.parent / "frames" / slug


def _hex_rgba(hex_rgb, alpha=255):
  h = hex_rgb.lstrip("#")
  return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), int(alpha))


def _hex_ass(hex_rgb, alpha=0):
  h = hex_rgb.lstrip("#")
  return f"&H{int(alpha):02X}{h[4:6]}{h[2:4]}{h[0:2]}".upper()


def _luma(hex_rgb):
  h = hex_rgb.lstrip("#")
  r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
  return 0.299 * r + 0.587 * g + 0.114 * b


def _fonts_opt():
  fonts = ROOT / "fonts"
  return f":fontsdir='{fonts.as_posix().replace(':', chr(92) + ':')}'" if fonts.is_dir() else ""


def _ass_escape(text):
  return str(text).replace("{", "").replace("}", "").replace("\r", "").replace("\n", "\\N")


def _rtl_ass(text):
  """Wrap Arabic / mixed Arabic+French ASS lines in RLE..PDF; keep multi-group phone numbers LTR."""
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
      # Keep spaced digit sequences like "55 39 03 51" in left-to-right order inside RTL lines.
      line_fixed = re.sub(r"(?<!\d)(\d{2,}(?:[ \-]\d{2,})+)(?!\d)", "\u202a\\1\u202c", line)
      parts.append(f"\u202b{line_fixed}\u202c")
    else:
      parts.append(line)
  return prefix + "\\N".join(parts)


def _clean_display_text(text):
  """Clean spoken script text for static photo cards (drop TTS tags & dense harakat, keep shadda)."""
  s = _TAGS_RE.sub(" ", str(text or ""))
  s = _HARAKAT_NO_SHADDA_RE.sub("", s)
  s = re.sub(r"\s+", " ", s).strip()
  return s


def _tokenize_keep_tatweel(text):
  """Split into words while keeping Arabic article prefixes (`الـ`, `لِلـ`, `بـ`, `وَالـ`) glued to the next word."""
  raw = text.split()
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


def _wrap_arabic_lines(text, max_chars=34, max_lines=3):
  """Balanced word-wrap for Arabic/mixed text on static cards without splitting `الـ <French>`."""
  text = _clean_display_text(text)
  if not text:
    return ""
  words = _tokenize_keep_tatweel(text)
  if len(text) <= max_chars:
    return text
  lines, cur = [], []
  used_idx = 0
  for idx, w in enumerate(words):
    cand = " ".join(cur + [w])
    if cur and len(cand) > max_chars:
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
    if len(last) > max_chars + 12:
      last = last[:max_chars + 9].rsplit(" ", 1)[0] + "…"
    lines.append(last)
  return "\n".join(lines[:max_lines])


def _visual_len(text):
  """Approximate visual width in Arabic-glyph units (Latin letters are ~1.55x wider in Noto Sans Arabic)."""
  return sum(1.55 if ("A" <= c <= "Z" or "a" <= c <= "z" or "0" <= c <= "9") else 1.0 for c in str(text or ""))


def _hook_lines(text, per_line=3):
  """Balanced 1- or 2-line split for big Slide 1 hook text (Latin-width aware)."""
  text = _clean_display_text(text)
  if "\n" in text:
    return "\n".join(l.strip() for l in text.split("\n") if l.strip())
  words = text.split()
  if len(words) <= 1 or (len(words) <= per_line and _visual_len(text) <= 21):
    return text
  cut = next(
      (k + 1 for k, w in enumerate(words[:-1])
       if w[-1] in "!?؟:،.,…" and max(k + 1, len(words) - k - 1) <= 4),
      (len(words) + 1) // 2,
  )
  return " ".join(words[:cut]) + "\n" + " ".join(words[cut:])


def _short_topic_badge(script):
  """Compact Arabic topic badge text for Slide 1 top pill."""
  topic = _clean_display_text(script.get("topic") or "")
  if not topic:
    return "نصائح كهرباء • تونس"
  # Strip trailing ": 3 حاجات..." subtitle if very long
  if len(topic) > 44 and ":" in topic:
    topic = topic.split(":", 1)[0].strip()
  if len(topic) > 48:
    topic = topic[:46].rsplit(" ", 1)[0] + "…"
  return topic


# ------------------------------------------------------------------ scene selection

def select_slides(script, count=4, include_outro=False):
  """Map script scenes into `count` swipeable carousel slide descriptors.

  For a typical 6-scene script (hook + intro + 3 points + closing) with default
  `count=4, include_outro=False`:
    Slide 1 = Hook cover
    Slide 2 = Point 1
    Slide 3 = Point 2
    Slide 4 = Point 3 (with compact Mohamed CTA bar at bottom)
  """
  count = max(2, min(35, int(count)))
  scenes = list(script.get("scenes") or [])
  if not scenes:
    raise ValueError("Script has no scenes.")

  hook_idx = next((i for i, s in enumerate(scenes) if s.get("hook")), None)
  if hook_idx is not None:
    cover_scene = scenes[hook_idx]
    rest = [s for i, s in enumerate(scenes) if i != hook_idx]
  else:
    cover_scene = scenes[0]
    rest = scenes[1:]

  slides = [{"kind": "cover", "scene": cover_scene}]
  body_slots = count - 1 - (1 if include_outro else 0)
  body_slots = max(0, body_slots)

  # Identify explicit numbered point scenes first so zero main points are lost
  numbered = [s for s in rest if _POINT_RE.match(str(s.get("title") or ""))]
  others = [s for s in rest if s not in numbered]

  chosen_body = []
  if numbered:
    chosen_body.extend(numbered[:body_slots])
    if len(chosen_body) < body_slots:
      # Prefer closing summary last, intro before points if needed
      extra = [s for s in others if s.get("anim") or s.get("clip")] or others
      for s in extra:
        if len(chosen_body) >= body_slots:
          break
        chosen_body.append(s)
  else:
    # No explicit numbered titles: prefer animated/clip body scenes in order
    candidates = [s for s in rest if s.get("anim") or s.get("clip")] or rest
    chosen_body.extend(candidates[:body_slots])

  for idx, sc in enumerate(chosen_body, 1):
    slides.append({"kind": "point", "scene": sc, "point_num": idx})

  # If include_outro or we still need a slide to reach `count`, append photo outro
  if include_outro or len(slides) < count:
    slides.append({"kind": "outro", "scene": None})

  # If count still exceeds scenes + outro (rare), pull any unused scenes before outro
  if len(slides) < count:
    used = {id(sl["scene"]) for sl in slides if sl["scene"] is not None}
    unused = [s for s in rest if id(s) not in used]
    outro_entry = slides.pop()
    for sc in unused:
      if len(slides) >= count - 1:
        break
      slides.append({"kind": "point", "scene": sc, "point_num": len(slides)})
    slides.append(outro_entry)

  return slides[:count]


# ------------------------------------------------------------------ visual compositing (non-Arabic chrome)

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


def _theme_tokens(style_slug):
  """Derive high-contrast UI chrome colors for any dark or light style."""
  spec = S.STYLES.get(style_slug) or S.STYLES["3b1b"]
  light = bool(spec["light"])
  accent_hex = spec.get("card_accent") or ("#E2231A" if light else "#FFD400")
  cta_text_hex = "#111111" if _luma(accent_hex) > 155 else "#FFFFFF"
  return {
      "light": light,
      "accent_hex": accent_hex,
      "accent_rgba": _hex_rgba(accent_hex, 255),
      "accent_soft": _hex_rgba(accent_hex, 90 if light else 120),
      "cta_text_hex": cta_text_hex,
      "cta_text_rgba": _hex_rgba(cta_text_hex, 255),
      "card_fill": (252, 250, 245, 242) if light else (14, 17, 24, 224),
      "card_border": _hex_rgba(accent_hex, 195) if not light else (28, 32, 40, 55),
      "pill_dark": (18, 21, 28, 232),
      "pill_light": (252, 250, 245, 235),
      "ink_hex": "#16181E" if light else "#F6F8FA",
      "sub_hex": "#2B2F38" if light else "#E4E8F0",
      "bg_hex": spec["bg"],
  }


def _draw_right_chevrons(draw, x_left, cy, color_rgba, count=3, size=14, gap=18, width=5):
  """Draw crisp right-pointing swipe chevrons › › › to cue the swipe-right gesture."""
  for k in range(count):
    cx = x_left + k * gap
    alpha = int(color_rgba[3] * (0.64 + 0.18 * k))
    col = (color_rgba[0], color_rgba[1], color_rgba[2], min(255, max(90, alpha)))
    pts = [(cx - size * 0.45, cy - size), (cx + size * 0.45, cy), (cx - size * 0.45, cy + size)]
    draw.line(pts, fill=col, width=width, joint="curve")


def _draw_pagination(draw, slide_idx, total, theme, y_center=1806):
  """Draw clean pagination pill with active elongated dot + inactive dots + compact `k/N`."""
  active_w = 40
  dot_d = 14
  gap = 14
  dots_w = active_w + max(0, total - 1) * (dot_d + gap)
  fnt = _load_latin_font(24)
  counter = f"{slide_idx}/{total}"
  cb = draw.textbbox((0, 0), counter, font=fnt)
  cw, ch = cb[2] - cb[0], cb[3] - cb[1]

  pad_x = 26
  inner_gap = 24
  pill_w = pad_x * 2 + dots_w + inner_gap + cw
  pill_h = 46
  x0 = (W - pill_w) // 2
  y0 = y_center - pill_h // 2

  bg = (16, 19, 26, 210) if not theme["light"] else (24, 27, 34, 215)
  draw.rounded_rectangle([x0, y0, x0 + pill_w, y0 + pill_h], radius=23, fill=bg,
                         outline=(255, 255, 255, 45), width=2)

  # Draw dots left-to-right
  cx = x0 + pad_x
  for k in range(1, total + 1):
    if k == slide_idx:
      draw.rounded_rectangle([cx, y_center - dot_d // 2, cx + active_w, y_center + dot_d // 2],
                             radius=dot_d // 2, fill=theme["accent_rgba"])
      cx += active_w + gap
    else:
      draw.ellipse([cx, y_center - dot_d // 2, cx + dot_d, y_center + dot_d // 2],
                   fill=(255, 255, 255, 110))
      cx += dot_d + gap

  # Draw counter text right of dots
  tx = x0 + pad_x + dots_w + inner_gap
  ty = y_center - ch // 2 - cb[1]
  draw.text((tx, ty), counter, fill=(245, 247, 250, 235), font=fnt)


def _draw_footer_dock(draw, theme, y0=1636, y1=1878):
  """Opaque style-matched footer dock so swipe CTA & pagination never collide with style footers/cartouches."""
  bg_rgb = _hex_rgba(theme["bg_hex"], 255)
  draw.rectangle([38, y0, W - 38, y1], fill=bg_rgb)


def _draw_swipe_pill(draw, theme, y0=1652, y1=1756):
  """Draw vibrant swipe-right CTA pill with right-pointing chevrons on the right side."""
  px0, px1 = 210, W - 210
  rad = (y1 - y0) // 2
  # Subtle drop shadow
  draw.rounded_rectangle([px0 + 4, y0 + 8, px1 + 4, y1 + 8], radius=rad, fill=(0, 0, 0, 75))
  draw.rounded_rectangle([px0, y0, px1, y1], radius=rad, fill=theme["accent_rgba"])
  # Crisp inner highlight rim
  draw.rounded_rectangle([px0 + 3, y0 + 3, px1 - 3, y1 - 3], radius=rad - 3,
                         outline=(255, 255, 255, 95), width=2)
  # Right-pointing triple chevrons inside right side of pill
  _draw_right_chevrons(draw, px1 - 124, (y0 + y1) // 2, theme["cta_text_rgba"],
                       count=3, size=16, gap=20, width=6)


def _decorate_cover_base(base_png, out_png, style_slug, slide_idx, total):
  """Add editorial framing to Slide 1 (scroll-stopper cover): topic pill, hero frame glow, hook backing, swipe pill & pagination."""
  im = Image.open(base_png).convert("RGBA")
  ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
  draw = ImageDraw.Draw(ov)
  theme = _theme_tokens(style_slug)

  # 1. Top topic / category badge pill (y=148..248, safely inside reserved title band)
  bx0, by0, bx1, by1 = 96, 148, W - 96, 248
  if theme["light"]:
    draw.rounded_rectangle([bx0 + 4, by0 + 7, bx1 + 4, by1 + 7], radius=50, fill=(0, 0, 0, 45))
    draw.rounded_rectangle([bx0, by0, bx1, by1], radius=50, fill=theme["pill_dark"],
                           outline=theme["accent_rgba"], width=3)
  else:
    draw.rounded_rectangle([bx0, by0, bx1, by1], radius=50, fill=(14, 18, 28, 224),
                           outline=theme["accent_rgba"], width=3)
  # Accent vertical indicator pill on right end of badge (RTL start!)
  draw.rounded_rectangle([bx1 - 34, by0 + 24, bx1 - 22, by1 - 24], radius=6, fill=theme["accent_rgba"])

  # 2. Luminous editorial hero accent frame around the illustration band (y=366..1294)
  fx0, fy0, fx1, fy1 = 62, 366, W - 62, 1294
  if not theme["light"]:
    for pad, alpha in ((10, 28), (5, 58)):
      draw.rounded_rectangle([fx0 - pad, fy0 - pad, fx1 + pad, fy1 + pad], radius=30,
                             outline=(*theme["accent_rgba"][:3], alpha), width=6)
  draw.rounded_rectangle([fx0, fy0, fx1, fy1], radius=26,
                         outline=(*theme["accent_rgba"][:3], 210 if not theme["light"] else 160), width=4)

  # 3. Clean high-contrast backing plate behind Slide 1 huge Arabic hook headline (y=1324..1628)
  hx0, hy0, hx1, hy1 = 54, 1324, W - 54, 1628
  if theme["light"]:
    draw.rounded_rectangle([hx0 + 5, hy0 + 8, hx1 + 5, hy1 + 8], radius=30, fill=(0, 0, 0, 36))
    draw.rounded_rectangle([hx0, hy0, hx1, hy1], radius=30, fill=(255, 254, 250, 240),
                           outline=theme["accent_rgba"], width=4)
  else:
    draw.rounded_rectangle([hx0, hy0, hx1, hy1], radius=30, fill=(8, 11, 18, 218),
                           outline=(*theme["accent_rgba"][:3], 135), width=3)
  # Centered top accent highlight strip on headline card
  bar_w = 150
  draw.rounded_rectangle([W // 2 - bar_w // 2, hy0 + 12, W // 2 + bar_w // 2, hy0 + 19],
                         radius=4, fill=theme["accent_rgba"])

  # 4. Opaque footer dock on base image (prevents style footers/cartouches bleeding through pill alpha/shadows)
  _draw_footer_dock(ImageDraw.Draw(im), theme, y0=1636, y1=1878)
  _draw_swipe_pill(draw, theme, y0=1652, y1=1756)
  _draw_pagination(draw, slide_idx, total, theme, y_center=1814)

  Image.alpha_composite(im, ov).convert("RGB").save(out_png, "PNG")


def _decorate_point_base(base_png, out_png, style_slug, slide_idx, total, is_last_story=False):
  """Add editorial framing to Slides 2..N: clean title bar, Derja takeaway card, swipe/CTA pill & pagination."""
  im = Image.open(base_png).convert("RGBA")
  ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
  draw = ImageDraw.Draw(ov)
  theme = _theme_tokens(style_slug)

  # 1. Top title banner backdrop (y=148..322, strictly inside title zone y=150..340)
  tx0, ty0, tx1, ty1 = 60, 148, W - 60, 322
  if theme["light"]:
    draw.rounded_rectangle([tx0 + 4, ty0 + 7, tx1 + 4, ty1 + 7], radius=26, fill=(0, 0, 0, 42))
    draw.rounded_rectangle([tx0, ty0, tx1, ty1], radius=26, fill=theme["pill_dark"],
                           outline=theme["accent_rgba"], width=3)
  else:
    draw.rounded_rectangle([tx0, ty0, tx1, ty1], radius=26, fill=(14, 18, 28, 226),
                           outline=(*theme["accent_rgba"][:3], 165), width=3)
  # Right-edge accent bar (RTL reading start)
  draw.rounded_rectangle([tx1 - 18, ty0 + 24, tx1 - 6, ty1 - 24], radius=6, fill=theme["accent_rgba"])

  # 2. Derja takeaway card (y=1326..1632, strictly inside caption zone)
  cx0, cy0, cx1, cy1 = 56, 1326, W - 56, 1632
  if theme["light"]:
    draw.rounded_rectangle([cx0 + 5, cy0 + 8, cx1 + 5, cy1 + 8], radius=28, fill=(0, 0, 0, 38))
    draw.rounded_rectangle([cx0, cy0, cx1, cy1], radius=28, fill=theme["card_fill"],
                           outline=theme["card_border"], width=3)
  else:
    draw.rounded_rectangle([cx0, cy0, cx1, cy1], radius=28, fill=theme["card_fill"],
                           outline=theme["card_border"], width=3)
  # Top accent bar on takeaway card
  draw.rounded_rectangle([W // 2 - 80, cy0 + 12, W // 2 + 80, cy0 + 18],
                         radius=3, fill=theme["accent_rgba"])

  # 3. Opaque footer dock on base image + swipe-left pill (slides 2..N-1) OR Mohamed CTA bar (final story slide)
  _draw_footer_dock(ImageDraw.Draw(im), theme, y0=1636, y1=1878)
  if is_last_story:
    bx0, by0, bx1, by1 = 68, 1652, W - 68, 1756
    draw.rounded_rectangle([bx0 + 4, by0 + 8, bx1 + 4, by1 + 8], radius=52, fill=(0, 0, 0, 75))
    draw.rounded_rectangle([bx0, by0, bx1, by1], radius=52, fill=(14, 18, 26, 244),
                           outline=(255, 210, 48, 240), width=3)
  else:
    _draw_swipe_pill(draw, theme, y0=1652, y1=1756)

  # 4. Pagination dots + counter
  _draw_pagination(draw, slide_idx, total, theme, y_center=1814)

  Image.alpha_composite(im, ov).convert("RGB").save(out_png, "PNG")


def _resolve_scene_photo(scene, script_path, slide_idx, photo_dir=None):
  """Resolve a real-photo backdrop for a slide from `scene['photo']` or `photo_dir`."""
  raw = (scene or {}).get("photo")
  if raw:
    p = Path(str(raw))
    candidates = [p] if p.is_absolute() else [Path(script_path).resolve().parent / p, ROOT / p]
    for cand in candidates:
      if cand.is_file():
        return cand
  if photo_dir:
    pdir = Path(photo_dir)
    if pdir.is_dir():
      for stem in (f"slide_{slide_idx:02d}", f"{slide_idx:02d}"):
        for ext in (".jpg", ".jpeg", ".png", ".webp", ".JPG", ".JPEG", ".PNG", ".WEBP"):
          cand = pdir / f"{stem}{ext}"
          if cand.is_file():
            return cand
  return None


def _load_cover_crop_photo(photo_path):
  """Full-bleed 1080x1920 Lanczos cover-scale + center-crop with subtle natural color polish."""
  im = Image.open(photo_path).convert("RGB")
  sw, sh = im.size
  scale = max(W / sw, H / sh)
  nw, nh = int(round(sw * scale)), int(round(sh * scale))
  im = im.resize((nw, nh), Image.Resampling.LANCZOS)
  left = (nw - W) // 2
  top = (nh - H) // 2
  im = im.crop((left, top, left + W, top + H))
  im = ImageEnhance.Contrast(im).enhance(1.04)
  im = ImageEnhance.Color(im).enhance(1.06)
  return im.convert("RGBA")


def _decorate_photo_slide_base(photo_path, out_png, slide_idx, total, *, is_cover=False, is_last_story=False):
  """Composite sleek top & bottom dark gradient scrims + frosted glass cards over a real photo.

  Keeps the middle hero subject band (`y = 360..1300`) 100% crisp and unobstructed!
  """
  im = _load_cover_crop_photo(photo_path)

  # Vectorized top (y=0..340) & bottom (y=1300..1920) dark gradient scrims; middle y=340..1300 stays 0 alpha!
  scrim = np.zeros((H, W, 4), dtype=np.uint8)
  ys = np.arange(H, dtype=np.float32)
  top_a = np.clip((340.0 - ys) / 340.0, 0.0, 1.0) ** 1.35 * 195.0
  bot_a = np.clip((ys - 1300.0) / (H - 1300.0), 0.0, 1.0) ** 1.15 * 235.0
  alpha = np.clip(np.maximum(top_a, bot_a), 0, 238).astype(np.uint8)
  scrim[:, :, 0] = 8
  scrim[:, :, 1] = 11
  scrim[:, :, 2] = 16
  scrim[:, :, 3] = alpha[:, None]
  im = Image.alpha_composite(im, Image.fromarray(scrim, "RGBA"))

  ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
  draw = ImageDraw.Draw(ov)
  gold_rgba = (255, 213, 79, 255)
  gold_soft = (255, 213, 79, 185)
  photo_theme = {
      "light": False,
      "accent_rgba": gold_rgba,
      "cta_text_rgba": (16, 18, 22, 255),
  }

  # 1. Top frosted glass badge (cover) or bold slide title banner (point), strictly inside y <= 322
  if is_cover:
    bx0, by0, bx1, by1 = 96, 148, W - 96, 248
    draw.rounded_rectangle([bx0, by0, bx1, by1], radius=50, fill=(10, 13, 20, 198),
                           outline=gold_soft, width=3)
    draw.rounded_rectangle([bx1 - 34, by0 + 24, bx1 - 22, by1 - 24], radius=6, fill=gold_rgba)
  else:
    tx0, ty0, tx1, ty1 = 60, 148, W - 60, 322
    draw.rounded_rectangle([tx0, ty0, tx1, ty1], radius=26, fill=(10, 13, 20, 206),
                           outline=gold_soft, width=3)
    draw.rounded_rectangle([tx1 - 18, ty0 + 24, tx1 - 6, ty1 - 24], radius=6, fill=gold_rgba)

  # 2. Bottom frosted glass card (y=1324..1632) for Cover Hook or Derja `screen` takeaway
  cx0, cy0, cx1, cy1 = 54, 1324, W - 54, 1630
  draw.rounded_rectangle([cx0, cy0, cx1, cy1], radius=28, fill=(10, 13, 20, 204),
                         outline=(255, 213, 79, 160), width=3)
  bar_w = 150 if is_cover else 160
  draw.rounded_rectangle([W // 2 - bar_w // 2, cy0 + 12, W // 2 + bar_w // 2, cy0 + 19],
                         radius=4, fill=gold_rgba)

  # 3. Bottom swipe-right CTA pill (warm gold) OR Mohamed CTA bar on final story slide
  if is_last_story and not is_cover:
    bx0, by0, bx1, by1 = 68, 1652, W - 68, 1756
    draw.rounded_rectangle([bx0 + 4, by0 + 8, bx1 + 4, by1 + 8], radius=52, fill=(0, 0, 0, 110))
    draw.rounded_rectangle([bx0, by0, bx1, by1], radius=52, fill=(12, 15, 22, 236),
                           outline=(255, 213, 79, 240), width=3)
  else:
    _draw_swipe_pill(draw, photo_theme, y0=1652, y1=1756)

  # 4. Crisp pagination dots + k/N
  _draw_pagination(draw, slide_idx, total, photo_theme, y_center=1814)

  Image.alpha_composite(im, ov).convert("RGB").save(out_png, "PNG")


def _render_outro_base(img_path, out_png, style_slug, slide_idx, total):
  """Render `assets/outro_bg.jpg` (1080x1920) with bottom glass CTA panel + top pagination dots."""
  theme = _theme_tokens(style_slug)
  if img_path and Path(img_path).exists():
    im = Image.open(img_path).convert("RGB")
    sw, sh = im.size
    scale = max(W / sw, H / sh)
    nw, nh = int(round(sw * scale)), int(round(sh * scale))
    im = im.resize((nw, nh), Image.Resampling.LANCZOS)
    left = (nw - W) // 2
    top = (nh - H) // 2
    im = im.crop((left, top, left + W, top + H)).convert("RGBA")
  else:
    im = Image.new("RGBA", (W, H), _hex_rgba(theme["bg_hex"], 255))

  ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
  draw = ImageDraw.Draw(ov)
  # Smooth bottom gradient scrim leaving cat, cigarette, screwdriver & socket unobstructed
  grad_top, grad_mid = 1370, 1510
  for y in range(grad_top, H):
    if y < grad_mid:
      frac = (y - grad_top) / max(1, grad_mid - grad_top)
      alpha = int(round(135 * (frac ** 1.4)))
    else:
      frac = (y - grad_mid) / max(1, H - grad_mid)
      alpha = int(round(135 + 80 * frac))
    draw.line([(0, y), (W, y)], fill=(10, 13, 18, alpha))

  # Sleek translucent dark glass panel for Mohamed's CTA + phone number
  draw.rounded_rectangle([48, 1480, W - 48, 1882], radius=30,
                         fill=(10, 14, 20, 210), outline=(255, 210, 48, 185), width=3)
  draw.rounded_rectangle([W // 2 - 95, 1492, W // 2 + 95, 1499],
                         radius=4, fill=(255, 210, 48, 245))

  # Top pagination dots neatly above the photo center
  _draw_pagination(draw, slide_idx, total, theme, y_center=74)

  Image.alpha_composite(im, ov).convert("RGB").save(out_png, "PNG")


# ------------------------------------------------------------------ ASS Arabic text burning

def _write_carousel_ass(ass_path, styles_defs, dialogues):
  """Write a self-contained ASS file for crisp Noto Sans Arabic rendering via ffmpeg/libass."""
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
  ]
  for st_name, text in dialogues:
    lines.append(f"Dialogue: 0,0:00:00.00,0:00:05.00,{st_name},,0,0,0,,{_rtl_ass(text)}")
  Path(ass_path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def _burn_ass_to_jpg(src_png, ass_path, out_jpg, quality=92):
  """Burn ASS Arabic layers onto src_png via ffmpeg and encode crisp sRGB JPEG."""
  ass_arg = Path(ass_path).as_posix().replace(":", r"\:")
  tmp_png = Path(out_jpg).with_suffix(".tmp_burned.png")
  subprocess.run(
      ["ffmpeg", "-y", "-loglevel", "error", "-i", str(src_png),
       "-vf", f"ass='{ass_arg}'{_fonts_opt()}",
       "-frames:v", "1", "-update", "1", str(tmp_png)],
      check=True,
  )
  im = Image.open(tmp_png).convert("RGB")
  im.save(out_jpg, "JPEG", quality=int(quality), subsampling=0, optimize=True)
  tmp_png.unlink(missing_ok=True)


def _render_scene_frame(scene, out_png, style_slug, t_sec):
  """Render a scene's visual background at time t_sec (JSON anim, library clip, or styled canvas)."""
  if scene and scene.get("anim"):
    D.render_spec(scene["anim"], None, preview_png=out_png, preview_t=t_sec, style=style_slug)
    return
  if scene and scene.get("clip"):
    clip_path = ROOT / "library" / scene["clip"]
    if clip_path.exists():
      ss = float(scene.get("clip_start", 0.0)) + t_sec
      subprocess.run(
          ["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{ss:.2f}", "-i", str(clip_path),
           "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}",
           "-frames:v", "1", "-update", "1", str(out_png)],
          check=True,
      )
      return
  # Fallback: render clean styled canvas backdrop
  cv = S.make_canvas(style_slug)
  cv.clear(t_sec)
  cv.finish(t_sec)
  cv.write_to_png(out_png)


def _resolve_outro_img(cfg):
  outro = (cfg or {}).get("outro") or {}
  raw = outro.get("image")
  if raw == "":
    return None
  if raw:
    p = Path(raw)
    if not p.is_absolute():
      p = ROOT / p
    if p.exists():
      return p
  default_p = ROOT / "assets" / "outro_bg.jpg"
  return default_p if default_p.exists() else None


def _phone_cta_text(cfg):
  """Build compact 1-line Mohamed CTA text from config outro card if present."""
  card = ((cfg or {}).get("outro") or {}).get("card") or []
  phone = next((l[1:].strip() for l in card if isinstance(l, str) and l.startswith("!")), None)
  if phone:
    return f"تحب استشارة؟ كلّم محمد: {phone}"
  return DEFAULT_PHONE_CTA


# ------------------------------------------------------------------ main public API

def build_carousel(
    script_path,
    style=None,
    count=4,
    include_outro=False,
    quality=92,
    swipe_cta=DEFAULT_SWIPE_CTA,
    cfg=None,
    out_dir=None,
    photo_dir=None,
):
  """Render a swipeable 9:16 photo carousel (1080x1920 sRGB JPEGs) from `script_path`.

  Supports all 4 permanent preferred non-technical styles (`bold-meme`, `chalk-cafe`,
  `soft-pastel-card`, `photo-overlay`) as well as legacy `3b1b` and MotionForge diagram styles.

  Returns:
    {"slides": [Path, ...], "preview": Path, "manifest": Path, "dir": Path, "style": str, "count": int}
  """
  spath = Path(script_path).resolve()
  script = json.loads(spath.read_text(encoding="utf-8"))
  default_frames_style = ((cfg or {}).get("frames") or {}).get("default_style") or DEFAULT_STYLE
  style_slug = resolve_carousel_style(style or script.get("style") or default_frames_style)
  is_illustrated_pref = style_slug in ILLUSTRATED_PREFERRED_STYLES
  is_photo_overlay = (style_slug == "photo-overlay")
  eff_photo_dir = photo_dir
  if is_photo_overlay and not eff_photo_dir:
    cand_photos = spath.parent / "photos"
    if cand_photos.is_dir():
      eff_photo_dir = cand_photos
  theme = _theme_tokens(style_slug)
  font = ((cfg or {}).get("captions") or {}).get("font", "Noto Sans Arabic")

  dest = Path(out_dir).resolve() if out_dir else carousel_dir(spath, style_slug)
  dest.mkdir(parents=True, exist_ok=True)

  slide_specs = select_slides(script, count=count, include_outro=include_outro)
  total = len(slide_specs)
  swipe_label = _clean_display_text(swipe_cta) or DEFAULT_SWIPE_CTA
  topic_badge = _short_topic_badge(script)
  phone_cta = _phone_cta_text(cfg)

  # ASS colors tuned cleanly for dark vs light styles
  if theme["light"]:
    hook_primary = _hex_ass(theme["accent_hex"])
    hook_outline = _hex_ass("#FFFFFF")
    hook_outline_w = 2
    hook_shadow = 0
    body_primary = _hex_ass("#16181E")
    body_outline = _hex_ass("#FCFBF8")
    body_outline_w = 2
  else:
    hook_primary = _hex_ass(theme["accent_hex"])
    hook_outline = _hex_ass("#000000")
    hook_outline_w = 7
    hook_shadow = 4
    body_primary = _hex_ass("#F5F7FA")
    body_outline = _hex_ass("#080A0F")
    body_outline_w = 3

  cta_primary = _hex_ass(theme["cta_text_hex"])
  cta_outline = _hex_ass(theme["accent_hex"])

  styles_defs = [
      f"Style: Badge,{font},58,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,2,0,5,80,80,0,1",
      f"Style: CoverHook,{font},144,{hook_primary},&H00FFFFFF,{hook_outline},&H80000000,-1,0,0,0,100,100,0,0,1,{hook_outline_w},{hook_shadow},5,75,75,0,1",
      f"Style: PhotoHook,{font},144,&H004FD5FF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,6,3,5,75,75,0,1",
      f"Style: SlideTitle,{font},84,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,3,1,5,88,88,0,1",
      f"Style: Takeaway,{font},68,{body_primary},&H00FFFFFF,{body_outline},&H80000000,-1,0,0,0,100,100,0,0,1,{body_outline_w},0,5,90,90,0,1",
      f"Style: PhotoTakeaway,{font},68,&H00FAF8F5,&H00FFFFFF,&H00080A0F,&H80000000,-1,0,0,0,100,100,0,0,1,3,1,5,90,90,0,1",
      f"Style: SwipeCTA,{font},64,{cta_primary},&H00FFFFFF,{cta_outline},&H00000000,-1,0,0,0,100,100,0,0,1,1,0,5,60,60,0,1",
      f"Style: PhotoSwipeCTA,{font},64,&H00161210,&H00FFFFFF,&H004FD5FF,&H00000000,-1,0,0,0,100,100,0,0,1,1,0,5,60,60,0,1",
      f"Style: PhoneCTA,{font},58,&H0030D2FF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,3,1,5,84,84,0,1",
      f"Style: CardPhoto,{font},72,&H00FFFFFF,&H00FFFFFF,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,4,2,2,72,72,66,1",
  ]

  slides_out = []
  slide_meta = []
  used_icons = set()

  with tempfile.TemporaryDirectory(prefix="carousel_") as tmp_s:
    tmp = Path(tmp_s)
    for idx, sl in enumerate(slide_specs, 1):
      kind = sl["kind"]
      sc = sl["scene"]
      raw_png = tmp / f"raw_{idx:02d}.png"
      dec_png = tmp / f"dec_{idx:02d}.png"
      ass_p = tmp / f"slide_{idx:02d}.ass"
      out_jpg = dest / f"slide_{idx:02d}.jpg"
      dialogues = []

      if kind == "cover":
        raw_hook = (sc.get("hook_text") if sc else None) or (sc.get("title") if sc else None) or script.get("topic", "")
        # Explicit scene["photo"] always wins; photo_dir applies to photo-overlay & diagram styles (not illustrated preferred styles)
        photo_p = _resolve_scene_photo(sc, spath, idx, photo_dir=(None if is_illustrated_pref else eff_photo_dir))
        if is_photo_overlay and not photo_p:
          photo_p = _resolve_outro_img(cfg)

        if is_illustrated_pref and not photo_p:
          cov_icon = CS._pick_icon(raw_hook, script.get("topic", ""), override=(sc or {}).get("icon"))
          used_icons.add(cov_icon)
          CS.render_cover(
              raw_hook, script.get("topic", ""), style_slug, out_jpg,
              swipe_cta=swipe_label, slide_idx=idx, total=total,
              icon=cov_icon, quality=quality, font=font,
          )
          slide_meta.append({"index": idx, "file": out_jpg.name, "kind": "cover", "text": raw_hook})
          slides_out.append(out_jpg)
          continue

        if photo_p:
          _decorate_photo_slide_base(photo_p, dec_png, idx, total, is_cover=True, is_last_story=False)
        else:
          t_snap = 1.0 if (sc and sc.get("hook")) else 4.2
          _render_scene_frame(sc, raw_png, style_slug, t_snap)
          _decorate_cover_base(raw_png, dec_png, style_slug, idx, total)

        # Top category/topic badge centered at (532, 198)
        b_vis = _visual_len(topic_badge)
        b_fs = f"\\fs{max(42, int(58 * 32.0 / b_vis))}" if b_vis > 32 else ""
        dialogues.append(("Badge", f"{{\\q2\\an5\\pos(532,198){b_fs}}}{_ass_escape(topic_badge)}"))

        # Huge bold Arabic hook text centered inside y=1324..1628
        hl = _hook_lines(raw_hook)
        n_lines = hl.count("\n") + 1
        base_fs = 124 if (n_lines >= 2 and len(hl) > 26) else (132 if n_lines >= 2 else 144)
        max_vis = max((_visual_len(ln) for ln in hl.split("\n")), default=0)
        if max_vis > 15.0:
          base_fs = min(base_fs, max(88, int(2020 / max_vis)))
        fs_tag = f"\\fs{base_fs}" if base_fs != 144 else ""
        hook_style_name = "PhotoHook" if photo_p else "CoverHook"
        dialogues.append((hook_style_name, f"{{\\q2\\an5\\pos(540,1486){fs_tag}}}{_ass_escape(hl)}"))

        # Swipe-right CTA text (shifted slightly left of right chevrons inside pill y=1652..1756)
        cta_style_name = "PhotoSwipeCTA" if photo_p else "SwipeCTA"
        dialogues.append((cta_style_name, f"{{\\q2\\an5\\pos(492,1704)}}{_ass_escape(swipe_label)}"))
        meta_entry = {"index": idx, "file": out_jpg.name, "kind": "cover", "text": raw_hook}
        if photo_p:
          meta_entry["photo"] = photo_p.name
        slide_meta.append(meta_entry)

      elif kind == "point":
        is_last_story = (idx == total)
        title_txt = _clean_display_text((sc or {}).get("title") or script.get("topic", ""))
        body_raw = (sc or {}).get("screen") or (sc or {}).get("takeaway") or (sc or {}).get("voice") or (sc or {}).get("title") or ""
        photo_p = _resolve_scene_photo(sc, spath, idx, photo_dir=(None if is_illustrated_pref else eff_photo_dir))
        if is_photo_overlay and not photo_p:
          photo_p = _resolve_outro_img(cfg)

        if is_illustrated_pref and not photo_p:
          pt_icon = CS._pick_icon(title_txt, body_raw, override=(sc or {}).get("icon"),
                                 step_num=sl.get("point_num", idx - 1), exclude=used_icons)
          used_icons.add(pt_icon)
          CS.render_point_slide(
              title_txt, body_raw, style_slug, out_jpg,
              step_num=sl.get("point_num", idx - 1), slide_idx=idx, total=total,
              swipe_cta=swipe_label, phone_cta=phone_cta, is_last_story=is_last_story,
              icon=pt_icon, quality=quality, font=font,
          )
          slide_meta.append({"index": idx, "file": out_jpg.name, "kind": "point",
                             "title": title_txt, "text": _clean_display_text(body_raw)})
          slides_out.append(out_jpg)
          continue

        if photo_p:
          _decorate_photo_slide_base(photo_p, dec_png, idx, total, is_cover=False, is_last_story=is_last_story)
        else:
          _render_scene_frame(sc, raw_png, style_slug, 4.2)
          _decorate_point_base(raw_png, dec_png, style_slug, idx, total, is_last_story=is_last_story)

        # Bold Arabic title centered inside top title banner y=148..322
        title_wrapped = _wrap_arabic_lines(title_txt, max_chars=26, max_lines=2)
        t_fs = "\\fs72" if ("\n" in title_wrapped or len(title_txt) > 24) else ""
        dialogues.append(("SlideTitle", f"{{\\q2\\an5\\pos(532,235){t_fs}}}{_ass_escape(title_wrapped)}"))

        # Clean Derja takeaway centered inside y=1326..1632 (prefer on-screen `screen` / `takeaway` over TTS `voice`)
        body_wrapped = _wrap_arabic_lines(body_raw, max_chars=40, max_lines=3)
        b_lines = body_wrapped.count("\n") + 1
        max_ln = max((len(l) for l in body_wrapped.split("\n")), default=0)
        b_fs = "\\fs56" if (b_lines >= 3 and max_ln > 38) else ("\\fs60" if b_lines >= 3 else "\\fs68")
        takeaway_style_name = "PhotoTakeaway" if photo_p else "Takeaway"
        dialogues.append((takeaway_style_name, f"{{\\q2\\an5\\pos(540,1486){b_fs}}}{_ass_escape(body_wrapped)}"))

        if is_last_story:
          dialogues.append(("PhoneCTA", f"{{\\q2\\an5\\pos(540,1704)}}{_ass_escape(phone_cta)}"))
        else:
          cta_style_name = "PhotoSwipeCTA" if photo_p else "SwipeCTA"
          dialogues.append((cta_style_name, f"{{\\q2\\an5\\pos(492,1704)}}{_ass_escape(swipe_label)}"))

        meta_entry = {"index": idx, "file": out_jpg.name, "kind": "point",
                      "title": title_txt, "text": _clean_display_text(body_raw)}
        if photo_p:
          meta_entry["photo"] = photo_p.name
        slide_meta.append(meta_entry)

      else:
        # Permanent photo outro slide (assets/outro_bg.jpg + glass CTA card)
        outro_img = _resolve_outro_img(cfg)
        _render_outro_base(outro_img, dec_png, style_slug, idx, total)
        card_lines = ((cfg or {}).get("outro") or {}).get("card") or DEFAULT_OUTRO_CARD
        formatted = [
            ("{\\c&H0030D2FF&\\fs120}" + _ass_escape(l[1:]) + "{\\r}") if l.startswith("!") else _ass_escape(l)
            for l in card_lines
        ]
        dialogues.append(("CardPhoto", "\\N".join(formatted)))
        slide_meta.append({"index": idx, "file": out_jpg.name, "kind": "outro", "card": card_lines})

      _write_carousel_ass(ass_p, styles_defs, dialogues)
      _burn_ass_to_jpg(dec_png, ass_p, out_jpg, quality=quality)
      slides_out.append(out_jpg)

  # Clean up any stale slide_NN.jpg left over from a previous run with higher count
  keep_names = {p.name for p in slides_out}
  for stale in dest.glob("slide_*.jpg"):
    if stale.name not in keep_names:
      stale.unlink()

  # Stitch side-by-side contact sheet `frames_preview.png`
  preview_path = dest / "frames_preview.png"
  _stitch_preview(slides_out, preview_path, style_slug, script.get("name", spath.parent.name))

  # Write `manifest.json`
  manifest_path = dest / "manifest.json"
  manifest = {
      "name": script.get("name", spath.parent.name),
      "topic": script.get("topic", ""),
      "style": style_slug,
      "count": len(slides_out),
      "include_outro": bool(include_outro),
      "swipe_cta": swipe_label,
      "quality": int(quality),
      "slides": [
          {**m, "bytes": p.stat().st_size, "width": W, "height": H}
          for m, p in zip(slide_meta, slides_out)
      ],
      "preview": preview_path.name,
      "caption": script.get("caption", ""),
      "hashtags": script.get("hashtags", []),
      "tiktok_caption": script.get("tiktok_caption") or script.get("caption", ""),
      "tiktok_hashtags": script.get("tiktok_hashtags") or script.get("hashtags", []),
  }
  manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

  return {
      "slides": slides_out,
      "preview": preview_path,
      "manifest": manifest_path,
      "dir": dest,
      "style": style_slug,
      "count": len(slides_out),
  }


def _stitch_preview(slide_paths, out_png, style_slug, name):
  """Side-by-side preview sheet of all carousel slides for instant visual QA."""
  tw, th = 360, 640
  pad, hdr = 14, 42
  n = len(slide_paths)
  sheet = Image.new("RGB", (pad + n * (tw + pad), pad + hdr + th + pad), (20, 22, 27))
  draw = ImageDraw.Draw(sheet)
  fnt = _load_latin_font(16)
  for k, sp in enumerate(slide_paths, 1):
    x0 = pad + (k - 1) * (tw + pad)
    draw.rectangle([x0, pad, x0 + tw, pad + hdr], fill=(34, 38, 46))
    tag = "COVER" if k == 1 else f"SLIDE {k}/{n}"
    draw.text((x0 + 10, pad + 12), f"{k}. {tag} · {style_slug}", fill=(242, 245, 248), font=fnt)
    im = Image.open(sp).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
    sheet.paste(im, (x0, pad + hdr))
    draw.rectangle([x0, pad, x0 + tw - 1, pad + hdr + th - 1], outline=(72, 78, 92), width=2)
  sheet.save(out_png, "PNG")


def main():
  ap = argparse.ArgumentParser(description="Build a 9:16 swipeable JPEG photo carousel from script.json.")
  ap.add_argument("script", help="Path to script.json")
  ap.add_argument("--style", default=None, help="Visual style slug or alias (default: script style or 3b1b)")
  ap.add_argument("--slides", "--count", dest="count", type=int, default=4, help="Number of slides (default: 4)")
  ap.add_argument("--include-outro", action="store_true", help="Include assets/outro_bg.jpg as final slide")
  ap.add_argument("--quality", type=int, default=92, help="JPEG quality 1..100 (default: 92)")
  ap.add_argument("--swipe-cta", default=DEFAULT_SWIPE_CTA, help="Arabic swipe-right CTA text")
  ap.add_argument("--out", default=None, help="Override output directory")
  ap.add_argument("--photo-dir", default=None, help="Optional directory containing slide_01..0N real photos")
  args = ap.parse_args()

  cfg = None
  cfg_p = ROOT / "config.json"
  if cfg_p.exists():
    try:
      cfg = json.loads(cfg_p.read_text(encoding="utf-8"))
    except ValueError:
      cfg = None

  res = build_carousel(
      args.script,
      style=args.style,
      count=args.count,
      include_outro=args.include_outro,
      quality=args.quality,
      swipe_cta=args.swipe_cta,
      cfg=cfg,
      out_dir=args.out,
      photo_dir=args.photo_dir,
  )
  print(f"Carousel [{res['style']}]: {res['count']} JPEG slide(s) -> {res['dir']}")
  print(f"  Preview : {res['preview']}")
  print(f"  Manifest: {res['manifest']}")


if __name__ == "__main__":
  main()

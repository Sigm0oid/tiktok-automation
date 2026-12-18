#!/usr/bin/env python3
"""MotionForge-inspired visual style engine for electrician_shorts (pure Python: pycairo + numpy).

Defines the canonical `STYLES` registry (`"3b1b"` default + 10 MotionForge visual styles),
loose alias resolution via `resolve_style(name)`, light/dark ASS caption theming, and
`StyledCanvas` — a drop-in replacement for `anim_3b1b.Canvas` that renders all existing
JSON `anim` elements at 1080x1920, 30 fps while respecting the `y 380..1280` safe drawing band.
"""

import math
import subprocess
import sys
from pathlib import Path

import cairo
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import anim_3b1b as A  # noqa: E402
import anim_topics as T  # noqa: E402

W, H, FPS = A.W, A.H, A.FPS


# ------------------------------------------------------------------ color helpers

def _hex_rgb(h):
  h = h.lstrip("#")
  return (int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0)


def _hex_ass(h, alpha=0):
  """Convert '#RRGGBB' + alpha (0=opaque..255=transparent) to ASS '&HAABBGGRR'."""
  h = h.lstrip("#")
  r, g, b = h[0:2], h[2:4], h[4:6]
  return f"&H{alpha:02X}{b}{g}{r}".upper()


def _hex_ff(h):
  return "0x" + h.lstrip("#").upper()


def _darken(rgb, factor=0.72):
  return (rgb[0] * factor, rgb[1] * factor, rgb[2] * factor)


def _mix(c1, c2, t):
  return (c1[0] + (c2[0] - c1[0]) * t,
          c1[1] + (c2[1] - c1[1]) * t,
          c1[2] + (c2[2] - c1[2]) * t)


# Canonical source RGBs used by anim_3b1b.py / anim_topics.py / anim_dsl.py
_CANONICAL_RGB = {
    "bg": A.BG,
    "blue": A.BLUE,
    "green": A.GREEN,
    "red": A.RED,
    "yellow": A.YELLOW,
    "white": A.WHITE,
    "grey": A.GREY,
    "copper": T.COPPER,
    "alu": T.ALU,
}


# ------------------------------------------------------------------ style registry

STYLES = {
    "3b1b": {
        "name": "3Blue1Brown",
        "light": False,
        "bg": "#131314",
        "font": A.SERIF,
        "force_upright": False,
        "uppercase_labels": False,
        "glow": True,
        "glow_strength": 1.0,
        "step_fps": None,
        "pixel_scale": 1,
        "card_bg": "0x131314",
        "card_accent": "#FFD400",
        "palette": {
            "bg": A.BG,
            "blue": A.BLUE,
            "green": A.GREEN,
            "red": A.RED,
            "yellow": A.YELLOW,
            "white": A.WHITE,
            "grey": A.GREY,
            "copper": T.COPPER,
            "alu": T.ALU,
        },
        "ass": {},
    },
    "swiss-poster": {
        "name": "Swiss Motion",
        "light": True,
        "bg": "#F2F0EB",
        "font": "Nimbus Sans",
        "force_upright": True,
        "uppercase_labels": True,
        "glow": False,
        "glow_strength": 0.0,
        "step_fps": None,
        "pixel_scale": 1,
        "card_bg": _hex_ff("#F2F0EB"),
        "card_accent": "#E2231A",
        "palette": {
            "bg": _hex_rgb("#F2F0EB"),
            "white": _hex_rgb("#111111"),
            "grey": _hex_rgb("#5A5750"),
            "red": _hex_rgb("#E2231A"),
            "blue": _hex_rgb("#1F4BB8"),
            "green": _hex_rgb("#0F7A47"),
            "yellow": _hex_rgb("#C96A00"),
            "copper": _hex_rgb("#B55216"),
            "alu": _hex_rgb("#4B5563"),
        },
        "ass": {
            "color": _hex_ass("#111111"),
            "outline_color": _hex_ass("#F2F0EB"),
            "back_color": _hex_ass("#F2F0EB", 0xD0),
            "outline": 7,
            "shadow": 0,
            "title_color": _hex_ass("#FFFFFF"),
            "title_back": _hex_ass("#111111", 0x10),
            "title_outline": _hex_ass("#111111"),
            "hook_color": _hex_ass("#E2231A"),
            "hook_outline": _hex_ass("#FFFFFF"),
            "hook_back": _hex_ass("#111111", 0xA0),
            "hook_outline_w": 9,
            "hook_shadow": 2,
            "card_color": _hex_ass("#111111"),
            "card_outline": _hex_ass("#F2F0EB"),
            "card_accent": _hex_ass("#E2231A"),
        },
    },
    "blueprint-schematic": {
        "name": "Blueprint",
        "light": False,
        "bg": "#10345C",
        "font": "JetBrainsMono NF",
        "force_upright": True,
        "uppercase_labels": True,
        "glow": True,
        "glow_strength": 0.45,
        "step_fps": None,
        "pixel_scale": 1,
        "card_bg": _hex_ff("#10345C"),
        "card_accent": "#7CE0FF",
        "palette": {
            "bg": _hex_rgb("#10345C"),
            "white": _hex_rgb("#F4F8FF"),
            "grey": _hex_rgb("#88B4DC"),
            "blue": _hex_rgb("#7CE0FF"),
            "green": _hex_rgb("#6EE7B7"),
            "red": _hex_rgb("#FF6B6B"),
            "yellow": _hex_rgb("#FFD24A"),
            "copper": _hex_rgb("#F4A261"),
            "alu": _hex_rgb("#C6D8EC"),
        },
        "ass": {
            "color": _hex_ass("#7CE0FF"),
            "outline_color": _hex_ass("#081B33"),
            "title_color": _hex_ass("#F4F8FF"),
            "title_back": _hex_ass("#081C36", 0x45),
            "hook_color": _hex_ass("#FFD24A"),
            "hook_outline": _hex_ass("#081B33"),
            "card_color": _hex_ass("#F4F8FF"),
            "card_accent": _hex_ass("#7CE0FF"),
        },
    },
    "marker-whiteboard": {
        "name": "Whiteboard",
        "light": True,
        "bg": "#FAFAF7",
        "font": "Comic Sans MS",
        "force_upright": False,
        "uppercase_labels": False,
        "glow": False,
        "glow_strength": 0.0,
        "step_fps": None,
        "pixel_scale": 1,
        "card_bg": _hex_ff("#FAFAF7"),
        "card_accent": "#D92D36",
        "palette": {
            "bg": _hex_rgb("#FAFAF7"),
            "white": _hex_rgb("#1F2328"),
            "grey": _hex_rgb("#66707A"),
            "red": _hex_rgb("#D92D36"),
            "blue": _hex_rgb("#1D5CD6"),
            "green": _hex_rgb("#15803D"),
            "yellow": _hex_rgb("#D47100"),
            "copper": _hex_rgb("#B45309"),
            "alu": _hex_rgb("#4B5563"),
        },
        "ass": {
            "color": _hex_ass("#1F2328"),
            "outline_color": _hex_ass("#FAFAF7"),
            "back_color": _hex_ass("#FAFAF7", 0xD0),
            "outline": 7,
            "shadow": 0,
            "title_color": _hex_ass("#FFFFFF"),
            "title_back": _hex_ass("#1F2328", 0x18),
            "title_outline": _hex_ass("#1F2328"),
            "hook_color": _hex_ass("#D92D36"),
            "hook_outline": _hex_ass("#FFFFFF"),
            "hook_back": _hex_ass("#1F2328", 0xB0),
            "hook_outline_w": 9,
            "hook_shadow": 2,
            "card_color": _hex_ass("#1F2328"),
            "card_outline": _hex_ass("#FAFAF7"),
            "card_accent": _hex_ass("#D92D36"),
        },
    },
    "pixel-quest": {
        "name": "Pixel RPG",
        "light": False,
        "bg": "#141024",
        "font": "JetBrainsMono NF",
        "force_upright": True,
        "uppercase_labels": True,
        "glow": False,
        "glow_strength": 0.0,
        "step_fps": 12.0,
        "pixel_scale": 4,
        "card_bg": _hex_ff("#141024"),
        "card_accent": "#FFCD75",
        "palette": {
            "bg": _hex_rgb("#141024"),
            "white": _hex_rgb("#F4F4F4"),
            "grey": _hex_rgb("#8B9BB4"),
            "blue": _hex_rgb("#41A6F6"),
            "green": _hex_rgb("#38B764"),
            "red": _hex_rgb("#E43B44"),
            "yellow": _hex_rgb("#FFCD75"),
            "copper": _hex_rgb("#EF7D57"),
            "alu": _hex_rgb("#C0CBDC"),
        },
        "ass": {
            "color": _hex_ass("#FFCD75"),
            "outline_color": _hex_ass("#0B0816"),
            "title_color": _hex_ass("#F4F4F4"),
            "title_back": _hex_ass("#1E1A36", 0x20),
            "hook_color": _hex_ass("#FFCD75"),
            "hook_outline": _hex_ass("#0B0816"),
            "card_color": _hex_ass("#F4F4F4"),
            "card_accent": _hex_ass("#FFCD75"),
        },
    },
    "storybook-isometric": {
        "name": "Isometric Infographic",
        "light": True,
        "bg": "#F4EFE6",
        "font": "Georgia",
        "force_upright": False,
        "uppercase_labels": False,
        "glow": False,
        "glow_strength": 0.0,
        "step_fps": None,
        "pixel_scale": 1,
        "card_bg": _hex_ff("#F4EFE6"),
        "card_accent": "#E05A47",
        "palette": {
            "bg": _hex_rgb("#F4EFE6"),
            "white": _hex_rgb("#2E3440"),
            "grey": _hex_rgb("#68707C"),
            "red": _hex_rgb("#E05A47"),
            "blue": _hex_rgb("#2A8A9E"),
            "green": _hex_rgb("#488B59"),
            "yellow": _hex_rgb("#C68314"),
            "copper": _hex_rgb("#C26A3D"),
            "alu": _hex_rgb("#5D6A79"),
        },
        "ass": {
            "color": _hex_ass("#2E3440"),
            "outline_color": _hex_ass("#FBF8F2"),
            "back_color": _hex_ass("#F4EFE6", 0xD0),
            "outline": 7,
            "shadow": 0,
            "title_color": _hex_ass("#FFFFFF"),
            "title_back": _hex_ass("#2E3440", 0x18),
            "title_outline": _hex_ass("#2E3440"),
            "hook_color": _hex_ass("#D94D3A"),
            "hook_outline": _hex_ass("#FFFFFF"),
            "hook_back": _hex_ass("#2E3440", 0xA8),
            "hook_outline_w": 9,
            "hook_shadow": 2,
            "card_color": _hex_ass("#2E3440"),
            "card_outline": _hex_ass("#FBF8F2"),
            "card_accent": _hex_ass("#E05A47"),
        },
    },
    "keynote-dark": {
        "name": "Dark Keynote",
        "light": False,
        "bg": "#050506",
        "font": "Nimbus Sans",
        "force_upright": True,
        "uppercase_labels": False,
        "glow": True,
        "glow_strength": 0.85,
        "step_fps": None,
        "pixel_scale": 1,
        "card_bg": _hex_ff("#050506"),
        "card_accent": "#4CC2FF",
        "palette": {
            "bg": _hex_rgb("#050506"),
            "white": _hex_rgb("#F5F5F7"),
            "grey": _hex_rgb("#8E8E93"),
            "blue": _hex_rgb("#4CC2FF"),
            "green": _hex_rgb("#5CE88A"),
            "red": _hex_rgb("#FF453A"),
            "yellow": _hex_rgb("#FFB830"),
            "copper": _hex_rgb("#FF9F43"),
            "alu": _hex_rgb("#AEAEB2"),
        },
        "ass": {
            "color": _hex_ass("#F5F5F7"),
            "outline_color": _hex_ass("#000000"),
            "title_color": _hex_ass("#F5F5F7"),
            "title_back": _hex_ass("#14171F", 0x45),
            "hook_color": _hex_ass("#4CC2FF"),
            "hook_outline": _hex_ass("#000000"),
            "card_color": _hex_ass("#F5F5F7"),
            "card_accent": _hex_ass("#4CC2FF"),
        },
    },
    "transit-map": {
        "name": "Transit Map",
        "light": True,
        "bg": "#F6F5F0",
        "font": "Nimbus Sans",
        "force_upright": True,
        "uppercase_labels": True,
        "glow": False,
        "glow_strength": 0.0,
        "step_fps": None,
        "pixel_scale": 1,
        "card_bg": _hex_ff("#F6F5F0"),
        "card_accent": "#0066B3",
        "palette": {
            "bg": _hex_rgb("#F6F5F0"),
            "white": _hex_rgb("#1A1D24"),
            "grey": _hex_rgb("#68707D"),
            "red": _hex_rgb("#D62828"),
            "blue": _hex_rgb("#0066B3"),
            "green": _hex_rgb("#00875A"),
            "yellow": _hex_rgb("#D47E00"),
            "copper": _hex_rgb("#C2591A"),
            "alu": _hex_rgb("#52606D"),
        },
        "ass": {
            "color": _hex_ass("#1A1D24"),
            "outline_color": _hex_ass("#F6F5F0"),
            "back_color": _hex_ass("#F6F5F0", 0xD0),
            "outline": 7,
            "shadow": 0,
            "title_color": _hex_ass("#FFFFFF"),
            "title_back": _hex_ass("#0066B3", 0x10),
            "title_outline": _hex_ass("#0066B3"),
            "hook_color": _hex_ass("#D62828"),
            "hook_outline": _hex_ass("#FFFFFF"),
            "hook_back": _hex_ass("#1A1D24", 0xA8),
            "hook_outline_w": 9,
            "hook_shadow": 2,
            "card_color": _hex_ass("#1A1D24"),
            "card_outline": _hex_ass("#F6F5F0"),
            "card_accent": _hex_ass("#0066B3"),
        },
    },
    "halftone-dossier": {
        "name": "Halftone Dossier",
        "light": True,
        "bg": "#EAE2CE",
        "font": "JetBrainsMono NF",
        "force_upright": True,
        "uppercase_labels": True,
        "glow": False,
        "glow_strength": 0.0,
        "step_fps": None,
        "pixel_scale": 1,
        "card_bg": _hex_ff("#EAE2CE"),
        "card_accent": "#B81D24",
        "palette": {
            "bg": _hex_rgb("#EAE2CE"),
            "white": _hex_rgb("#161412"),
            "grey": _hex_rgb("#5A5346"),
            "red": _hex_rgb("#B81D24"),
            "blue": _hex_rgb("#1E4E79"),
            "green": _hex_rgb("#1F6142"),
            "yellow": _hex_rgb("#B4690E"),
            "copper": _hex_rgb("#9A4A1C"),
            "alu": _hex_rgb("#49453D"),
        },
        "ass": {
            "color": _hex_ass("#161412"),
            "outline_color": _hex_ass("#F2ECDC"),
            "back_color": _hex_ass("#EAE2CE", 0xD0),
            "outline": 7,
            "shadow": 0,
            "title_color": _hex_ass("#F5EFE0"),
            "title_back": _hex_ass("#161412", 0x0C),
            "title_outline": _hex_ass("#161412"),
            "hook_color": _hex_ass("#B81D24"),
            "hook_outline": _hex_ass("#F7F2E4"),
            "hook_back": _hex_ass("#161412", 0xA0),
            "hook_outline_w": 9,
            "hook_shadow": 2,
            "card_color": _hex_ass("#161412"),
            "card_outline": _hex_ass("#F2ECDC"),
            "card_accent": _hex_ass("#B81D24"),
        },
    },
    "paper-cutout": {
        "name": "Paper Popup",
        "light": True,
        "bg": "#F1E9DA",
        "font": "DejaVu Sans",
        "force_upright": True,
        "uppercase_labels": False,
        "glow": False,
        "glow_strength": 0.0,
        "step_fps": 15.0,
        "pixel_scale": 1,
        "card_bg": _hex_ff("#F1E9DA"),
        "card_accent": "#D45538",
        "palette": {
            "bg": _hex_rgb("#F1E9DA"),
            "white": _hex_rgb("#2A2320"),
            "grey": _hex_rgb("#6D6259"),
            "red": _hex_rgb("#D45538"),
            "blue": _hex_rgb("#254E70"),
            "green": _hex_rgb("#2D6A4F"),
            "yellow": _hex_rgb("#C48712"),
            "copper": _hex_rgb("#B85A2B"),
            "alu": _hex_rgb("#5B646D"),
        },
        "ass": {
            "color": _hex_ass("#2A2320"),
            "outline_color": _hex_ass("#FAF5EA"),
            "back_color": _hex_ass("#F1E9DA", 0xD0),
            "outline": 7,
            "shadow": 0,
            "title_color": _hex_ass("#FAF5EA"),
            "title_back": _hex_ass("#254E70", 0x10),
            "title_outline": _hex_ass("#254E70"),
            "hook_color": _hex_ass("#D45538"),
            "hook_outline": _hex_ass("#FAF5EA"),
            "hook_back": _hex_ass("#2A2320", 0xA8),
            "hook_outline_w": 9,
            "hook_shadow": 3,
            "card_color": _hex_ass("#2A2320"),
            "card_outline": _hex_ass("#FAF5EA"),
            "card_accent": _hex_ass("#D45538"),
        },
    },
    "screencast-zoom": {
        "name": "Live Screencast",
        "light": False,
        "bg": "#111318",
        "font": "Nimbus Sans",
        "force_upright": True,
        "uppercase_labels": False,
        "glow": True,
        "glow_strength": 0.55,
        "step_fps": None,
        "pixel_scale": 1,
        "card_bg": _hex_ff("#111318"),
        "card_accent": "#C8F53A",
        "palette": {
            "bg": _hex_rgb("#111318"),
            "white": _hex_rgb("#F0F4F8"),
            "grey": _hex_rgb("#8B95A5"),
            "blue": _hex_rgb("#56B6F7"),
            "green": _hex_rgb("#4ADE80"),
            "red": _hex_rgb("#F87171"),
            "yellow": _hex_rgb("#C8F53A"),
            "copper": _hex_rgb("#FB923C"),
            "alu": _hex_rgb("#94A3B8"),
        },
        "ass": {
            "color": _hex_ass("#C8F53A"),
            "outline_color": _hex_ass("#0B0D12"),
            "title_color": _hex_ass("#F0F4F8"),
            "title_back": _hex_ass("#1C212C", 0x35),
            "hook_color": _hex_ass("#C8F53A"),
            "hook_outline": _hex_ass("#0B0D12"),
            "card_color": _hex_ass("#F0F4F8"),
            "card_accent": _hex_ass("#C8F53A"),
        },
    },
}

MOTIONFORGE_STYLES = tuple(k for k in STYLES if k != "3b1b")

STYLE_ALIASES = {
    "default": "3b1b",
    "classic": "3b1b",
    "3blue1brown": "3b1b",
    "swiss-motion": "swiss-poster",
    "swiss": "swiss-poster",
    "swiss-grid": "swiss-poster",
    "blueprint": "blueprint-schematic",
    "schematic": "blueprint-schematic",
    "cyanotype": "blueprint-schematic",
    "whiteboard": "marker-whiteboard",
    "marker": "marker-whiteboard",
    "dry-erase": "marker-whiteboard",
    "pixel-rpg": "pixel-quest",
    "pixel": "pixel-quest",
    "rpg": "pixel-quest",
    "16-bit": "pixel-quest",
    "16bit": "pixel-quest",
    "retro": "pixel-quest",
    "isometric-infographic": "storybook-isometric",
    "isometric": "storybook-isometric",
    "iso": "storybook-isometric",
    "storybook": "storybook-isometric",
    "dark-keynote": "keynote-dark",
    "keynote": "keynote-dark",
    "stage": "keynote-dark",
    "transit": "transit-map",
    "metro": "transit-map",
    "metro-map": "transit-map",
    "subway": "transit-map",
    "dossier": "halftone-dossier",
    "halftone": "halftone-dossier",
    "ben-day": "halftone-dossier",
    "benday": "halftone-dossier",
    "manila": "halftone-dossier",
    "paper-popup": "paper-cutout",
    "paper": "paper-cutout",
    "cutout": "paper-cutout",
    "craft": "paper-cutout",
    "live-screencast": "screencast-zoom",
    "screencast": "screencast-zoom",
    "browser": "screencast-zoom",
    "demo": "screencast-zoom",
}


def resolve_style(name):
  """Map a canonical slug or loose alias to its canonical style slug."""
  if name is None or str(name).strip() == "":
    return "3b1b"
  key = str(name).strip().lower().replace("_", "-").replace(" ", "-")
  while "--" in key:
    key = key.replace("--", "-")
  if key in STYLES:
    return key
  if key in STYLE_ALIASES:
    return STYLE_ALIASES[key]
  valid = ", ".join(STYLES.keys())
  raise ValueError(f"Unknown style '{name}'. Valid styles: {valid}")


def get_style(name):
  slug = resolve_style(name)
  return slug, STYLES[slug]


def is_light_style(name):
  return bool(STYLES[resolve_style(name)]["light"])


def ass_style_overrides(name):
  """Return ASS style overrides dictionary for shorts.py write_ass()."""
  return dict(STYLES[resolve_style(name)].get("ass", {}))


def card_bg_for_style(name):
  return STYLES[resolve_style(name)]["card_bg"]


# ------------------------------------------------------------------ procedural helpers

def _hash_xy(x, y, salt=0.0):
  v = math.sin(x * 12.9898 + y * 78.233 + salt * 37.719) * 43758.5453
  return (v - math.floor(v)) * 2.0 - 1.0


def _wobble_pts(pts, amp=2.3, step=22.0, salt=0.0):
  """Deterministic hand-drawn dry-erase wobble along a polyline."""
  if len(pts) < 2:
    return pts
  closed = len(pts) >= 4 and math.dist(pts[0], pts[-1]) < 1.5
  out = [pts[0]]
  for i in range(len(pts) - 1):
    x0, y0 = pts[i]
    x1, y1 = pts[i + 1]
    d = math.hypot(x1 - x0, y1 - y0)
    if d < 1e-3:
      continue
    nx, ny = -(y1 - y0) / d, (x1 - x0) / d
    segs = max(1, int(round(d / step)))
    for k in range(1, segs + 1):
      u = k / segs
      bx = x0 + (x1 - x0) * u
      by = y0 + (y1 - y0) * u
      # Keep endpoints tighter so vertices still meet naturally
      is_end = (i == 0 and k == 0) or (i == len(pts) - 2 and k == segs)
      edge_damp = 0.25 if (is_end and not closed) else (0.0 if (is_end and closed) else 1.0)
      j = _hash_xy(round(bx / 5.0), round(by / 5.0), salt) * amp * edge_damp
      out.append((bx + nx * j, by + ny * j))
  if closed and len(out) >= 2:
    out[-1] = out[0]
  return out


def _add_surface_grain(surf, amount=5, seed=42):
  """Add deterministic static paper/film grain to an opaque Cairo ImageSurface."""
  surf.flush()
  w, h = surf.get_width(), surf.get_height()
  buf = np.frombuffer(surf.get_data(), dtype=np.uint8).reshape((h, w, 4))
  rng = np.random.default_rng(seed)
  noise = rng.integers(-amount, amount + 1, size=(h, w, 1), dtype=np.int16)
  rgb = np.clip(buf[:, :, :3].astype(np.int16) + noise, 0, 255).astype(np.uint8)
  buf[:, :, :3] = rgb
  surf.mark_dirty()


def _rrect_path(c, x, y, w, h, r):
  r = min(r, w / 2.0, h / 2.0)
  c.new_sub_path()
  c.arc(x + w - r, y + r, r, -math.pi / 2, 0)
  c.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
  c.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
  c.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
  c.close_path()


def _draw_iso_cube(c, cx, cy, size, top_col, left_col, right_col, alpha=0.85):
  """Small decorative 2:1 isometric cube (top, left, right faces)."""
  dx = size * 0.866
  dy = size * 0.433
  h = size * 0.85
  # Top face
  c.move_to(cx, cy - dy)
  c.line_to(cx + dx, cy)
  c.line_to(cx, cy + dy)
  c.line_to(cx - dx, cy)
  c.close_path()
  c.set_source_rgba(*top_col, alpha)
  c.fill()
  # Left face
  c.move_to(cx - dx, cy)
  c.line_to(cx, cy + dy)
  c.line_to(cx, cy + dy + h)
  c.line_to(cx - dx, cy + h)
  c.close_path()
  c.set_source_rgba(*left_col, alpha)
  c.fill()
  # Right face
  c.move_to(cx + dx, cy)
  c.line_to(cx, cy + dy)
  c.line_to(cx, cy + dy + h)
  c.line_to(cx + dx, cy + h)
  c.close_path()
  c.set_source_rgba(*right_col, alpha)
  c.fill()


# ------------------------------------------------------------------ background builders

def _build_bg_surface(slug, spec):
  """Pre-render static background + decorative chrome onto a cached ImageSurface."""
  scale = spec["pixel_scale"]
  sw, sh = W // scale, H // scale
  surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, sw, sh)
  c = cairo.Context(surf)
  if scale > 1:
    c.set_antialias(cairo.ANTIALIAS_NONE)
    c.scale(1.0 / scale, 1.0 / scale)

  bg = _hex_rgb(spec["bg"])
  c.set_source_rgb(*bg)
  c.paint()

  if slug == "3b1b":
    g = cairo.RadialGradient(W / 2, H * 0.45, 200, W / 2, H * 0.45, H * 0.75)
    g.add_color_stop_rgba(0, 0, 0, 0, 0)
    g.add_color_stop_rgba(1, 0, 0, 0, 0.55)
    c.set_source(g)
    c.paint()

  elif slug == "swiss-poster":
    # Strict 6-column Swiss grid hairlines
    c.set_line_width(1.2)
    c.set_source_rgba(0.07, 0.07, 0.07, 0.08)
    cols = [80 + k * (920.0 / 6.0) for k in range(7)]
    for x in cols:
      c.move_to(x, 0)
      c.line_to(x, H)
    for y in range(120, H, 120):
      c.move_to(0, y)
      c.line_to(W, y)
    c.stroke()
    # Bold flat Swiss red architectural header block (above title zone y=150..340)
    red = _hex_rgb("#E2231A")
    ink = _hex_rgb("#111111")
    c.set_source_rgb(*red)
    c.rectangle(0, 0, W, 18)
    c.fill()
    c.rectangle(80, 36, 310, 74)
    c.fill()
    c.select_font_face("Nimbus Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    c.set_font_size(34)
    c.set_source_rgb(1, 1, 1)
    c.move_to(104, 85)
    c.show_text("GUIDE · 01")
    # Right technical metadata
    c.set_source_rgb(*ink)
    c.set_font_size(26)
    c.move_to(650, 82)
    c.show_text("NF C 15-100  /  TN")
    # Crisp architectural horizontal rule
    c.set_line_width(4.0)
    c.move_to(80, 126)
    c.line_to(1000, 126)
    c.stroke()
    # Clean top & bottom framing hairlines around the y 380..1280 band
    c.set_line_width(2.0)
    c.set_source_rgba(*ink, 0.35)
    c.move_to(80, 362)
    c.line_to(1000, 362)
    c.move_to(80, 1298)
    c.line_to(1000, 1298)
    c.stroke()
    c.set_source_rgb(*red)
    c.rectangle(80, 356, 76, 12)
    c.fill()
    # Bottom Swiss footer strip (below caption zone y=1330..1610)
    c.set_source_rgb(*ink)
    c.set_line_width(3.0)
    c.move_to(80, 1680)
    c.line_to(1000, 1680)
    c.stroke()
    c.set_source_rgb(*red)
    c.rectangle(80, 1704, 110, 26)
    c.fill()
    c.set_source_rgb(*ink)
    c.set_font_size(26)
    c.move_to(210, 1726)
    c.show_text("ELECTRICITE  ·  SECURITE  ·  TUNISIE")
    _add_surface_grain(surf, amount=4, seed=101)

  elif slug == "blueprint-schematic":
    # Cyanotype radial center lift
    g = cairo.RadialGradient(W / 2, H * 0.45, 80, W / 2, H * 0.45, H * 0.72)
    g.add_color_stop_rgba(0, 0.12, 0.33, 0.56, 0.65)
    g.add_color_stop_rgba(1, 0.03, 0.11, 0.24, 0.55)
    c.set_source(g)
    c.paint()
    # Fine engineering millimeter grid (minor 20px, major 100px)
    c.set_line_width(0.8)
    c.set_source_rgba(0.62, 0.86, 1.0, 0.08)
    for x in range(40, W - 20, 20):
      c.move_to(x, 36)
      c.line_to(x, H - 36)
    for y in range(40, H - 20, 20):
      c.move_to(36, y)
      c.line_to(W - 36, y)
    c.stroke()
    c.set_line_width(1.4)
    c.set_source_rgba(0.62, 0.86, 1.0, 0.18)
    for x in range(40, W - 20, 100):
      c.move_to(x, 36)
      c.line_to(x, H - 36)
    for y in range(40, H - 20, 100):
      c.move_to(36, y)
      c.line_to(W - 36, y)
    c.stroke()
    # Double engineering border frame
    line = _hex_rgb("#EAF4FF")
    cyan = _hex_rgb("#7CE0FF")
    c.set_source_rgba(*line, 0.78)
    c.set_line_width(3.0)
    c.rectangle(28, 28, W - 56, H - 56)
    c.stroke()
    c.set_source_rgba(*cyan, 0.45)
    c.set_line_width(1.4)
    c.rectangle(38, 38, W - 76, H - 76)
    c.stroke()
    # Corner registration crosshairs
    c.set_source_rgba(*line, 0.85)
    c.set_line_width(2.0)
    for rx, ry in ((64, 64), (W - 64, 64), (64, H - 64), (W - 64, H - 64)):
      c.move_to(rx - 14, ry); c.line_to(rx + 14, ry)
      c.move_to(rx, ry - 14); c.line_to(rx, ry + 14)
      c.stroke()
      c.arc(rx, ry, 7, 0, 2 * math.pi)
      c.stroke()
    # Top engineering header label (y=56..96, above title zone)
    c.select_font_face("JetBrainsMono NF", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    c.set_font_size(24)
    c.set_source_rgba(*cyan, 0.9)
    c.move_to(96, 82)
    c.show_text("SCHEMA ELECTRIQUE  //  VUE EN PLAN")
    # Corner NF C 15-100 engineering title cartouche (bottom-right, below caption zone y=1330..1610)
    cx0, cy0, cx1, cy1 = 480, 1670, W - 46, H - 46
    c.set_source_rgba(0.05, 0.15, 0.29, 0.78)
    c.rectangle(cx0, cy0, cx1 - cx0, cy1 - cy0)
    c.fill()
    c.set_source_rgba(*line, 0.88)
    c.set_line_width(2.6)
    c.rectangle(cx0, cy0, cx1 - cx0, cy1 - cy0)
    c.stroke()
    # Internal cartouche dividers
    c.set_line_width(1.6)
    c.move_to(cx0, cy0 + 62); c.line_to(cx1, cy0 + 62)
    c.move_to(cx0, cy0 + 132); c.line_to(cx1, cy0 + 132)
    c.move_to(cx0 + 275, cy0 + 132); c.line_to(cx0 + 275, cy1)
    c.stroke()
    c.set_source_rgb(*cyan)
    c.set_font_size(28)
    c.move_to(cx0 + 22, cy0 + 42)
    c.show_text("NORME : NF C 15-100")
    c.set_source_rgb(*line)
    c.set_font_size(24)
    c.move_to(cx0 + 22, cy0 + 106)
    c.show_text("INSTALLATION RESIDENTIELLE")
    c.set_font_size(21)
    c.set_source_rgba(*line, 0.85)
    c.move_to(cx0 + 22, cy0 + 178)
    c.show_text("ECHELLE 1:1")
    c.move_to(cx0 + 295, cy0 + 178)
    c.show_text("REV 01 · TN")
    _add_surface_grain(surf, amount=5, seed=202)

  elif slug == "marker-whiteboard":
    # Matte whiteboard with soft lighting + faint erased dry-erase ghosting
    g = cairo.RadialGradient(W / 2, H * 0.44, 100, W / 2, H * 0.44, H * 0.75)
    g.add_color_stop_rgba(0, 1.0, 1.0, 0.99, 0.55)
    g.add_color_stop_rgba(1, 0.88, 0.89, 0.86, 0.42)
    c.set_source(g)
    c.paint()
    # Faint ghosting of previous erased strokes (seeded, super subtle)
    rng = np.random.default_rng(303)
    for _ in range(14):
      gx = float(rng.integers(120, 880))
      gy = float(rng.integers(380, 1280))
      gw = float(rng.integers(90, 240))
      c.set_source_rgba(0.18, 0.24, 0.36, 0.025)
      c.set_line_width(float(rng.integers(14, 28)))
      c.set_line_cap(cairo.LINE_CAP_ROUND)
      c.move_to(gx, gy)
      c.line_to(gx + gw, gy + float(rng.integers(-18, 18)))
      c.stroke()
    # Aluminum whiteboard bezel frame
    fw = 26
    c.set_source_rgb(0.78, 0.81, 0.85)
    c.rectangle(0, 0, W, fw)
    c.rectangle(0, H - fw, W, fw)
    c.rectangle(0, 0, fw, H)
    c.rectangle(W - fw, 0, fw, H)
    c.fill()
    # Inner bevel shadow
    c.set_source_rgba(0.35, 0.39, 0.45, 0.45)
    c.set_line_width(4.0)
    c.rectangle(fw, fw, W - 2 * fw, H - 2 * fw)
    c.stroke()
    # Corner plastic caps
    c.set_source_rgb(0.42, 0.46, 0.52)
    for cx, cy in ((0, 0), (W - 44, 0), (0, H - 44), (W - 44, H - 44)):
      c.rectangle(cx, cy, 44, 44)
    c.fill()
    # Marker tray at very bottom (y=1848..1892, well below captions)
    c.set_source_rgb(0.68, 0.72, 0.77)
    _rrect_path(c, 220, 1844, 640, 38, 8)
    c.fill()
    c.set_source_rgba(0.25, 0.28, 0.32, 0.5)
    c.set_line_width(2.5)
    _rrect_path(c, 220, 1844, 640, 38, 8)
    c.stroke()
    # Three dry-erase markers resting in tray
    for mx, col_hex in ((290, "#1F2328"), (470, "#D92D36"), (650, "#1D5CD6")):
      c.set_source_rgb(0.95, 0.95, 0.96)
      _rrect_path(c, mx, 1830, 128, 22, 6)
      c.fill()
      c.set_source_rgb(*_hex_rgb(col_hex))
      _rrect_path(c, mx + 92, 1829, 40, 24, 5)
      c.fill()
      c.set_source_rgba(0.2, 0.2, 0.2, 0.5)
      c.set_line_width(2.0)
      _rrect_path(c, mx, 1830, 132, 22, 6)
      c.stroke()
    # Small hand-drawn top note badge (above title zone)
    c.select_font_face("Comic Sans MS", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    c.set_font_size(30)
    c.set_source_rgba(0.12, 0.14, 0.16, 0.65)
    c.move_to(62, 86)
    c.show_text("Cours Electricite  -  NF C 15-100")
    c.set_source_rgba(*_hex_rgb("#D92D36"), 0.7)
    c.set_line_width(4.0)
    wpts = _wobble_pts([(60, 102), (510, 100)], amp=2.0, step=24, salt=7.0)
    c.move_to(*wpts[0])
    for pt in wpts[1:]:
      c.line_to(*pt)
    c.stroke()

  elif slug == "pixel-quest":
    # 16-bit RPG tiled starfield & playfield frames (drawn in 1080x1920 coords onto 270x480 surface)
    # Subtle pixel starfield
    rng = np.random.default_rng(404)
    for _ in range(95):
      sx = int(rng.integers(2, 268)) * 4
      sy = int(rng.integers(2, 478)) * 4
      col = (0.35, 0.30, 0.55) if rng.random() < 0.7 else (0.95, 0.85, 0.50)
      c.set_source_rgb(*col)
      c.rectangle(sx, sy, 4, 4)
      c.fill()
    # Top pixel HUD frame (y=28..128, above title zone)
    def _px_box(x0, y0, x1, y1, fill_hex="#1B1833", border_hex="#F4F4F4", mid_hex="#3E4B70"):
      c.set_source_rgb(*_hex_rgb(fill_hex))
      c.rectangle(x0, y0, x1 - x0, y1 - y0)
      c.fill()
      c.set_source_rgb(*_hex_rgb(mid_hex))
      c.rectangle(x0, y0, x1 - x0, 12)
      c.rectangle(x0, y1 - 12, x1 - x0, 12)
      c.rectangle(x0, y0, 12, y1 - y0)
      c.rectangle(x1 - 12, y0, 12, y1 - y0)
      c.fill()
      c.set_source_rgb(*_hex_rgb(border_hex))
      c.rectangle(x0 + 8, y0 + 8, x1 - x0 - 16, 4)
      c.rectangle(x0 + 8, y1 - 12, x1 - x0 - 16, 4)
      c.rectangle(x0 + 8, y0 + 8, 4, y1 - y0 - 16)
      c.rectangle(x1 - 12, y0 + 8, 4, y1 - y0 - 16)
      c.fill()

    _px_box(40, 28, 1040, 124, "#1B1833", "#F4F4F4", "#41A6F6")
    # Pixel HUD labels + XP bar
    fo = cairo.FontOptions()
    fo.set_antialias(cairo.ANTIALIAS_NONE)
    c.set_font_options(fo)
    c.select_font_face("JetBrainsMono NF", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    c.set_font_size(34)
    c.set_source_rgb(*_hex_rgb("#FFCD75"))
    c.move_to(72, 88)
    c.show_text("LVL 15")
    c.set_source_rgb(*_hex_rgb("#38B764"))
    c.move_to(300, 88)
    c.show_text("XP")
    # XP bar track
    c.set_source_rgb(*_hex_rgb("#0D0A1A"))
    c.rectangle(368, 56, 380, 36)
    c.fill()
    c.set_source_rgb(*_hex_rgb("#F4F4F4"))
    c.rectangle(364, 52, 388, 4)
    c.rectangle(364, 92, 388, 4)
    c.rectangle(364, 52, 4, 44)
    c.rectangle(748, 52, 4, 44)
    c.fill()
    # Filled XP blocks
    for k in range(9):
      bx = 376 + k * 38
      col = "#38B764" if k < 6 else ("#EF7D57" if k < 8 else "#2C2748")
      c.set_source_rgb(*_hex_rgb(col))
      c.rectangle(bx, 64, 30, 20)
      c.fill()
    # Right HP badge (clean padding inside HUD box)
    c.set_source_rgb(*_hex_rgb("#E43B44"))
    c.move_to(792, 88)
    c.show_text("HP 100%")

    # Playfield RPG stage box around y 380..1280
    _px_box(40, 352, 1040, 1288, "#1A1530", "#F4F4F4", "#3B3261")
    # Subtle 16-bit checkerboard floor tiles inside playfield
    c.set_source_rgb(*_hex_rgb("#211C3D"))
    tile = 64
    for ty in range(372, 1268, tile):
      for tx in range(60, 1020, tile):
        if ((tx // tile) + (ty // tile)) % 2 == 0:
          c.rectangle(tx, ty, tile, tile)
    c.fill()

    # Bottom RPG dialogue box cleanly framing Arabic captions & hooks (y=1300..1624)
    _px_box(40, 1300, 1040, 1624, "#151229", "#F4F4F4", "#41A6F6")
    # Bottom decorative pixel ground strip (y=1792..1920)
    c.set_source_rgb(*_hex_rgb("#38B764"))
    c.rectangle(0, 1808, W, 24)
    c.fill()
    c.set_source_rgb(*_hex_rgb("#265C42"))
    c.rectangle(0, 1832, W, 88)
    c.fill()
    for gx in range(0, W, 64):
      c.set_source_rgb(*_hex_rgb("#5AC54F"))
      c.rectangle(gx + 8, 1808, 32, 8)
      c.fill()

  elif slug == "storybook-isometric":
    # Soft pastel sky gradient
    g = cairo.LinearGradient(0, 0, 0, H)
    g.add_color_stop_rgb(0, *_hex_rgb("#EAF2EF"))
    g.add_color_stop_rgb(0.5, *_hex_rgb("#F4EFE6"))
    g.add_color_stop_rgb(1, *_hex_rgb("#EDE4D5"))
    c.set_source(g)
    c.paint()
    # Faint 2:1 isometric diamond grid (slope +-0.5)
    c.set_line_width(1.2)
    c.set_source_rgba(0.46, 0.42, 0.36, 0.11)
    spacing = 80
    for offset in range(-H, W + H, spacing):
      c.move_to(offset, 0)
      c.line_to(offset + H * 2, H)
      c.move_to(offset, 0)
      c.line_to(offset - H * 2, H)
    c.stroke()
    # Extruded 3D pastel stage card behind y 380..1280
    sx, sy, sw_box, sh_box = 56, 360, W - 112, 944
    # Drop shadow
    c.set_source_rgba(0.32, 0.27, 0.22, 0.14)
    _rrect_path(c, sx + 16, sy + 20, sw_box, sh_box, 30)
    c.fill()
    # 3D extruded bevel base
    c.set_source_rgb(*_hex_rgb("#D6C9B6"))
    _rrect_path(c, sx + 8, sy + 12, sw_box, sh_box, 30)
    c.fill()
    # Warm top face
    c.set_source_rgb(*_hex_rgb("#FBF8F1"))
    _rrect_path(c, sx, sy, sw_box, sh_box, 30)
    c.fill()
    c.set_source_rgba(*_hex_rgb("#C9B8A3"), 0.85)
    c.set_line_width(2.5)
    _rrect_path(c, sx, sy, sw_box, sh_box, 30)
    c.stroke()
    # Decorative 3-tone isometric cubes in top & bottom corners (outside title/caption zones)
    _draw_iso_cube(c, 128, 72, 34, _hex_rgb("#F5A689"), _hex_rgb("#E05A47"), _hex_rgb("#B54232"))
    _draw_iso_cube(c, 196, 86, 26, _hex_rgb("#88C9D8"), _hex_rgb("#2A8A9E"), _hex_rgb("#1E6778"))
    _draw_iso_cube(c, 950, 74, 30, _hex_rgb("#9CD0A8"), _hex_rgb("#488B59"), _hex_rgb("#346942"))
    _draw_iso_cube(c, 128, 1740, 32, _hex_rgb("#F3CA7A"), _hex_rgb("#C68314"), _hex_rgb("#99620B"))
    _draw_iso_cube(c, 946, 1744, 36, _hex_rgb("#88C9D8"), _hex_rgb("#2A8A9E"), _hex_rgb("#1E6778"))
    _draw_iso_cube(c, 886, 1766, 24, _hex_rgb("#F5A689"), _hex_rgb("#E05A47"), _hex_rgb("#B54232"))
    # Gentle storybook pill header top-center (above title zone)
    c.set_source_rgba(*_hex_rgb("#2A8A9E"), 0.14)
    _rrect_path(c, 360, 52, 360, 48, 24)
    c.fill()
    c.select_font_face("Georgia", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    c.set_font_size(24)
    c.set_source_rgb(*_hex_rgb("#2E3440"))
    c.move_to(418, 84)
    c.show_text("GUIDE · NF C 15-100")
    _add_surface_grain(surf, amount=4, seed=505)

  elif slug == "keynote-dark":
    # Deep obsidian stage + soft radial ambient hero spotlight behind center band
    g = cairo.RadialGradient(W / 2, 820, 40, W / 2, 820, 680)
    g.add_color_stop_rgba(0, 0.24, 0.56, 0.85, 0.22)
    g.add_color_stop_rgba(0.45, 0.11, 0.15, 0.22, 0.48)
    g.add_color_stop_rgba(1, 0.02, 0.02, 0.025, 0.0)
    c.set_source(g)
    c.paint()
    # Warm subtle amber rim spotlight lower-center
    g2 = cairo.RadialGradient(W / 2, 1280, 20, W / 2, 1280, 420)
    g2.add_color_stop_rgba(0, 1.0, 0.72, 0.20, 0.10)
    g2.add_color_stop_rgba(1, 0, 0, 0, 0)
    c.set_source(g2)
    c.paint()
    # Minimal frosted header pill (above title zone y=150..340)
    c.set_source_rgba(1, 1, 1, 0.06)
    _rrect_path(c, 340, 54, 400, 48, 24)
    c.fill()
    c.set_source_rgba(1, 1, 1, 0.18)
    c.set_line_width(1.5)
    _rrect_path(c, 340, 54, 400, 48, 24)
    c.stroke()
    c.set_source_rgb(*_hex_rgb("#4CC2FF"))
    c.arc(374, 78, 7, 0, 2 * math.pi)
    c.fill()
    c.select_font_face("Nimbus Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    c.set_font_size(22)
    c.set_source_rgba(0.96, 0.96, 0.97, 0.85)
    c.move_to(398, 86)
    c.show_text("KEYNOTE  ·  NF C 15-100")
    # Subtle frosted glass hero card enclosing y 380..1280
    sx, sy, sw_box, sh_box = 52, 360, W - 104, 944
    c.set_source_rgba(1.0, 1.0, 1.0, 0.035)
    _rrect_path(c, sx, sy, sw_box, sh_box, 34)
    c.fill()
    # Gradient border (brighter top specular edge)
    lg = cairo.LinearGradient(0, sy, 0, sy + sh_box)
    lg.add_color_stop_rgba(0, 0.65, 0.86, 1.0, 0.34)
    lg.add_color_stop_rgba(0.5, 1.0, 1.0, 1.0, 0.10)
    lg.add_color_stop_rgba(1, 1.0, 0.78, 0.35, 0.22)
    c.set_source(lg)
    c.set_line_width(2.0)
    _rrect_path(c, sx, sy, sw_box, sh_box, 34)
    c.stroke()
    # Specular floor reflection bar
    rf = cairo.LinearGradient(160, 0, W - 160, 0)
    rf.add_color_stop_rgba(0, 0.3, 0.76, 1.0, 0.0)
    rf.add_color_stop_rgba(0.5, 0.3, 0.76, 1.0, 0.45)
    rf.add_color_stop_rgba(1, 0.3, 0.76, 1.0, 0.0)
    c.set_source(rf)
    c.set_line_width(2.5)
    c.move_to(160, 1312)
    c.line_to(W - 160, 1312)
    c.stroke()
    _add_surface_grain(surf, amount=3, seed=606)

  elif slug == "transit-map":
    # Faint metro station grid
    c.set_line_width(1.1)
    c.set_source_rgba(0.10, 0.12, 0.16, 0.055)
    for x in range(60, W, 60):
      c.move_to(x, 0); c.line_to(x, H)
    for y in range(60, H, 60):
      c.move_to(0, y); c.line_to(W, y)
    c.stroke()
    # Subtle schematic zone ring behind stage
    c.set_source_rgba(0.10, 0.12, 0.16, 0.045)
    c.set_line_width(36.0)
    c.arc(W / 2, 830, 410, 0, 2 * math.pi)
    c.stroke()
    # Clean route-badge header bar (y=36..118, above title zone)
    c.set_source_rgb(1, 1, 1)
    _rrect_path(c, 56, 36, W - 112, 80, 14)
    c.fill()
    c.set_source_rgb(*_hex_rgb("#1A1D24"))
    c.set_line_width(3.0)
    _rrect_path(c, 56, 36, W - 112, 80, 14)
    c.stroke()
    c.select_font_face("Nimbus Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    badges = [("L1", "#D62828"), ("N2", "#0066B3"), ("PE", "#00875A"), ("30", "#D47E00")]
    for k, (code, hx) in enumerate(badges):
      bx = 104 + k * 66
      c.set_source_rgb(*_hex_rgb(hx))
      c.arc(bx, 76, 24, 0, 2 * math.pi)
      c.fill()
      c.set_source_rgb(1, 1, 1)
      c.set_font_size(22)
      xb, yb, tw, th, _, _ = c.text_extents(code)
      c.move_to(bx - tw / 2 - xb, 76 - yb - th / 2)
      c.show_text(code)
    c.set_source_rgb(*_hex_rgb("#1A1D24"))
    c.set_font_size(28)
    c.move_to(385, 86)
    c.show_text("PLAN RESEAU · NF C 15-100")
    # Framing station borders around y 380..1280
    c.set_source_rgba(*_hex_rgb("#1A1D24"), 0.22)
    c.set_line_width(2.0)
    _rrect_path(c, 56, 360, W - 112, 944, 20)
    c.stroke()
    # Bottom transit legend strip (below captions y=1330..1610)
    c.set_source_rgb(1, 1, 1)
    _rrect_path(c, 56, 1690, W - 112, 68, 12)
    c.fill()
    c.set_source_rgba(*_hex_rgb("#1A1D24"), 0.55)
    c.set_line_width(2.0)
    _rrect_path(c, 56, 1690, W - 112, 68, 12)
    c.stroke()
    legend = [("PHASE", "#D62828"), ("NEUTRE", "#0066B3"), ("TERRE", "#00875A"), ("SECURITE", "#D47E00")]
    for k, (lbl, hx) in enumerate(legend):
      lx = 86 + k * 238
      c.set_source_rgb(*_hex_rgb(hx))
      c.set_line_width(9.0)
      c.set_line_cap(cairo.LINE_CAP_ROUND)
      c.move_to(lx, 1724); c.line_to(lx + 42, 1724)
      c.stroke()
      c.set_source_rgb(1, 1, 1)
      c.arc(lx + 21, 1724, 5, 0, 2 * math.pi)
      c.fill()
      c.set_source_rgb(*_hex_rgb("#1A1D24"))
      c.set_font_size(21)
      c.move_to(lx + 54, 1731)
      c.show_text(lbl)

  elif slug == "halftone-dossier":
    # Aged manila paper radial warmth
    g = cairo.RadialGradient(W / 2, H * 0.45, 160, W / 2, H * 0.45, H * 0.72)
    g.add_color_stop_rgba(0, 0.96, 0.93, 0.85, 0.45)
    g.add_color_stop_rgba(1, 0.68, 0.60, 0.46, 0.45)
    c.set_source(g)
    c.paint()
    # Real Ben-Day halftone dot screen overlay (regular rotated dot screen, stronger at edges)
    step = 14
    for row, y in enumerate(range(0, H + step, step)):
      # Lighter in central drawing band so lines stay crisp, bolder in upper/lower dossier bands
      in_mid = 360 <= y <= 1300
      r = 1.65 if in_mid else 2.55
      alpha = 0.055 if in_mid else 0.115
      c.set_source_rgba(0.14, 0.11, 0.08, alpha)
      x0 = (step // 2) if (row % 2) else 0
      for x in range(x0, W + step, step):
        c.new_sub_path()
        c.arc(x, y, r, 0, 2 * math.pi)
      c.fill()
    # Top dossier file tab + black redaction bars (y=36..126, above title zone)
    ink = _hex_rgb("#161412")
    crimson = _hex_rgb("#B81D24")
    c.set_source_rgb(*ink)
    c.rectangle(64, 44, 240, 26)
    c.rectangle(64, 80, 160, 18)
    c.fill()
    c.select_font_face("JetBrainsMono NF", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    c.set_font_size(20)
    c.set_source_rgb(*ink)
    c.move_to(64, 122)
    c.show_text("REF // TN-NFC-15-100")
    # Red rubber-stamp border: DOSSIER • NF C 15-100 (top-right, slightly tilted)
    c.save()
    c.translate(810, 82)
    c.rotate(math.radians(-4.5))
    c.set_source_rgba(*crimson, 0.90)
    c.set_line_width(4.5)
    c.rectangle(-205, -34, 410, 68)
    c.stroke()
    c.set_line_width(1.8)
    c.rectangle(-197, -26, 394, 52)
    c.stroke()
    c.set_font_size(26)
    s_stamp = "DOSSIER · NF C 15-100"
    xb, yb, tw, th, _, _ = c.text_extents(s_stamp)
    c.move_to(-tw / 2 - xb, -yb - th / 2)
    c.show_text(s_stamp)
    c.restore()
    # Archival double border around safe zone y 380..1280
    c.set_source_rgba(*ink, 0.65)
    c.set_line_width(2.5)
    c.rectangle(54, 360, W - 108, 942)
    c.stroke()
    c.set_line_width(1.2)
    c.rectangle(62, 368, W - 124, 926)
    c.stroke()
    # Bottom redaction bar + classification stamp (below captions y=1330..1610)
    c.set_source_rgb(*ink)
    c.rectangle(64, 1696, 320, 26)
    c.fill()
    c.set_source_rgb(*crimson)
    c.rectangle(400, 1696, 18, 26)
    c.fill()
    c.set_source_rgb(*ink)
    c.set_font_size(22)
    c.move_to(434, 1717)
    c.show_text("CONTROLE ELECTRIQUE  //  ARCHIVES")
    _add_surface_grain(surf, amount=7, seed=707)

  elif slug == "paper-cutout":
    # Layered cut-paper top accent sheets with real soft drop shadows (y=0..120, above title zone)
    def _paper_poly(pts, hex_col, sx=8, sy=10):
      for ox, oy, a in ((sx + 4, sy + 5, 0.10), (sx, sy, 0.22)):
        c.move_to(pts[0][0] + ox, pts[0][1] + oy)
        for px, py in pts[1:]:
          c.line_to(px + ox, py + oy)
        c.close_path()
        c.set_source_rgba(0.16, 0.13, 0.11, a)
        c.fill()
      c.move_to(*pts[0])
      for px, py in pts[1:]:
        c.line_to(px, py)
      c.close_path()
      c.set_source_rgb(*_hex_rgb(hex_col))
      c.fill()

    _paper_poly([(0, 0), (W, 0), (W, 92), (760, 112), (420, 86), (0, 108)], "#254E70", 6, 9)
    _paper_poly([(0, 0), (620, 0), (540, 82), (240, 96), (0, 74)], "#D45538", 6, 9)
    _paper_poly([(760, 0), (W, 0), (W, 88), (820, 72)], "#E2A829", 5, 8)
    # Floating craft-paper stage mat behind y 380..1280
    sx, sy, sw_box, sh_box = 54, 360, W - 108, 944
    for ox, oy, a in ((16, 20, 0.10), (10, 14, 0.18)):
      c.set_source_rgba(0.16, 0.13, 0.11, a)
      _rrect_path(c, sx + ox, sy + oy, sw_box, sh_box, 22)
      c.fill()
    c.set_source_rgb(*_hex_rgb("#FAF5EA"))
    _rrect_path(c, sx, sy, sw_box, sh_box, 22)
    c.fill()
    c.set_source_rgba(*_hex_rgb("#D9CEBC"), 0.9)
    c.set_line_width(2.2)
    _rrect_path(c, sx, sy, sw_box, sh_box, 22)
    c.stroke()
    # Bottom layered paper waves (y=1725..1920, below captions)
    _paper_poly([(0, 1742), (380, 1720), (740, 1756), (W, 1726), (W, H), (0, H)], "#2D6A4F", 0, -8)
    _paper_poly([(0, 1810), (480, 1785), (860, 1824), (W, 1796), (W, H), (0, H)], "#D45538", 0, -7)
    _add_surface_grain(surf, amount=8, seed=808)

  elif slug == "screencast-zoom":
    # Dark desktop backdrop with soft ambient glows
    g1 = cairo.RadialGradient(180, 260, 20, 180, 260, 620)
    g1.add_color_stop_rgba(0, 0.22, 0.44, 0.85, 0.16)
    g1.add_color_stop_rgba(1, 0, 0, 0, 0)
    c.set_source(g1)
    c.paint()
    g2 = cairo.RadialGradient(900, 1540, 20, 900, 1540, 640)
    g2.add_color_stop_rgba(0, 0.78, 0.96, 0.23, 0.10)
    g2.add_color_stop_rgba(1, 0, 0, 0, 0)
    c.set_source(g2)
    c.paint()
    # Top live badge (y=52..98, above title zone)
    c.set_source_rgba(1, 1, 1, 0.07)
    _rrect_path(c, 370, 52, 340, 46, 23)
    c.fill()
    c.set_source_rgba(1, 1, 1, 0.16)
    c.set_line_width(1.5)
    _rrect_path(c, 370, 52, 340, 46, 23)
    c.stroke()
    c.set_source_rgb(*_hex_rgb("#C8F53A"))
    c.arc(402, 75, 7, 0, 2 * math.pi)
    c.fill()
    c.select_font_face("Nimbus Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    c.set_font_size(22)
    c.set_source_rgb(*_hex_rgb("#F0F4F8"))
    c.move_to(424, 83)
    c.show_text("LIVE GUIDE · HD")
    # Floating browser/app window framing the y 380..1280 safe zone
    wx, wy, ww, wh = 46, 344, W - 92, 964
    # Deep soft shadow behind browser window
    for pad, oy, a in ((20, 28, 0.22), (10, 14, 0.35), (4, 6, 0.45)):
      c.set_source_rgba(0, 0, 0, a)
      _rrect_path(c, wx - pad / 2, wy + oy - pad / 4, ww + pad, wh + pad / 2, 26)
      c.fill()
    # Window viewport background
    c.set_source_rgb(*_hex_rgb("#181C24"))
    _rrect_path(c, wx, wy, ww, wh, 22)
    c.fill()
    # Browser title bar (clipped to top 44px of window: y=344..388)
    c.save()
    _rrect_path(c, wx, wy, ww, wh, 22)
    c.clip()
    c.set_source_rgb(*_hex_rgb("#222733"))
    c.rectangle(wx, wy, ww, 44)
    c.fill()
    c.set_source_rgb(*_hex_rgb("#343B4A"))
    c.set_line_width(1.6)
    c.move_to(wx, wy + 44); c.line_to(wx + ww, wy + 44)
    c.stroke()
    # 3 traffic-light dots
    for k, hx in enumerate(("#FF5F56", "#FFBD2E", "#27C93F")):
      c.set_source_rgb(*_hex_rgb(hx))
      c.arc(wx + 32 + k * 28, wy + 22, 8.5, 0, 2 * math.pi)
      c.fill()
    # URL pill: electricien.tn/guide
    c.set_source_rgb(*_hex_rgb("#13161E"))
    _rrect_path(c, 300, wy + 8, 480, 28, 14)
    c.fill()
    c.set_source_rgba(1, 1, 1, 0.14)
    c.set_line_width(1.2)
    _rrect_path(c, 300, wy + 8, 480, 28, 14)
    c.stroke()
    c.set_source_rgb(*_hex_rgb("#4ADE80"))
    c.arc(322, wy + 22, 4.5, 0, 2 * math.pi)
    c.fill()
    c.select_font_face("Nimbus Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    c.set_font_size(20)
    c.set_source_rgba(0.92, 0.95, 0.98, 0.88)
    c.move_to(340, wy + 29)
    c.show_text("electricien.tn/guide")
    c.restore()
    # Crisp outer window chrome border
    c.set_source_rgb(*_hex_rgb("#353D4D"))
    c.set_line_width(2.2)
    _rrect_path(c, wx, wy, ww, wh, 22)
    c.stroke()

  return surf


# ------------------------------------------------------------------ StyledCanvas

class StyledCanvas(A.Canvas):
  """Drop-in Canvas subclass applying any MotionForge style to anim_dsl / anim_3b1b scenes."""

  def __init__(self, style="3b1b"):
    self.style_slug, self.spec = get_style(style)
    self.light = bool(self.spec["light"])
    self.font_family = self.spec["font"]
    self.pixel_scale = int(self.spec["pixel_scale"])
    self.palette = dict(self.spec["palette"])
    self.bg_color = self.palette["bg"]
    self.ink_color = self.palette["white"]
    self.on_accent_color = (0.98, 0.98, 0.98)
    self._bg_surf = _build_bg_surface(self.style_slug, self.spec)

    sw, sh = W // self.pixel_scale, H // self.pixel_scale
    self.surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, sw, sh)
    self.c = cairo.Context(self.surf)
    self._setup_context()

  def chromatic_colors(self):
    """High-contrast (cyan, red) channel-split colors tuned for dark vs light styles."""
    if self.light:
      return (_hex_rgb("#0077B6"), _hex_rgb("#E2231A"))
    return (_hex_rgb("#00E5FF"), _hex_rgb("#FF2A4B"))

  def _setup_context(self):
    c = self.c
    if self.style_slug == "swiss-poster":
      c.set_line_cap(cairo.LINE_CAP_SQUARE)
      c.set_line_join(cairo.LINE_JOIN_MITER)
    elif self.style_slug == "pixel-quest":
      c.set_antialias(cairo.ANTIALIAS_NONE)
      fo = cairo.FontOptions()
      fo.set_antialias(cairo.ANTIALIAS_NONE)
      c.set_font_options(fo)
      c.set_line_cap(cairo.LINE_CAP_SQUARE)
      c.set_line_join(cairo.LINE_JOIN_MITER)
    else:
      c.set_line_cap(cairo.LINE_CAP_ROUND)
      c.set_line_join(cairo.LINE_JOIN_ROUND)

  def effective_time(self, t):
    sfps = self.spec.get("step_fps")
    if sfps:
      return math.floor(t * sfps) / sfps
    return t

  def map_color(self, color, raw=False):
    """Map canonical 3b1b/topic RGB tuples (or named color strings) into this style's palette."""
    if raw or self.style_slug == "3b1b":
      return color
    if isinstance(color, str):
      return self.palette.get(color.lower(), self.ink_color)
    r, g, b = color[:3]
    best_key, best_d = None, 0.08
    for k, ref in _CANONICAL_RGB.items():
      d = abs(r - ref[0]) + abs(g - ref[1]) + abs(b - ref[2])
      if d < best_d:
        best_d, best_key = d, k
    if best_key is not None and best_key in self.palette:
      return self.palette[best_key]
    # Preserve custom colors, but darken ultra-bright whites on light backgrounds
    if self.light and (0.299 * r + 0.587 * g + 0.114 * b) > 0.85:
      return self.ink_color
    return (r, g, b)

  def clear(self, t=0.0):
    c = self.c
    c.identity_matrix()
    self._setup_context()
    c.set_source_surface(self._bg_surf, 0, 0)
    c.paint()
    if self.pixel_scale > 1:
      c.scale(1.0 / self.pixel_scale, 1.0 / self.pixel_scale)
    if self.style_slug == "pixel-quest":
      # Subtle animated blinking dialogue prompt arrow inside RPG dialogue box
      te = self.effective_time(t)
      if int(te * 3) % 2 == 0:
        c.set_source_rgb(*_hex_rgb("#FFCD75"))
        c.move_to(968, 1564); c.line_to(1004, 1564); c.line_to(986, 1588); c.close_path()
        c.fill()

  def finish(self, t=0.0):
    """Draw foreground style chrome overlays after scene elements."""
    if self.style_slug == "screencast-zoom":
      self._draw_screencast_cursor(t)

  def _draw_screencast_cursor(self, t):
    """Subtle animated mouse pointer + electric-lime click ripple inside the safe zone."""
    c = self.c
    # Smooth deterministic glide along bottom-right safe area so center content stays clear
    phase = ((t + 0.55) % 1.8) / 1.8
    cx = 875 + 42 * math.cos(t * 0.9)
    cy = 1205 + 16 * math.sin(t * 1.3)
    # Click ripple rings (outer + inner lime pulse)
    if phase < 0.65:
      u = phase / 0.65
      r = 16 + u * 58
      c.set_source_rgba(*_hex_rgb("#C8F53A"), (1.0 - u) * 0.85)
      c.set_line_width(5.0 * (1.0 - 0.45 * u))
      c.arc(cx, cy, r, 0, 2 * math.pi)
      c.stroke()
      if u > 0.18:
        u2 = (u - 0.18) / 0.82
        c.set_source_rgba(*_hex_rgb("#C8F53A"), (1.0 - u2) * 0.45)
        c.set_line_width(3.0)
        c.arc(cx, cy, 10 + u2 * 36, 0, 2 * math.pi)
        c.stroke()
    # Crisp macOS-style vector pointer arrow
    ptr = [(0, 0), (0, 38), (10, 29), (18, 43), (24, 39), (16, 26), (29, 26)]
    c.save()
    c.translate(cx, cy)
    # Drop shadow
    c.move_to(ptr[0][0] + 3, ptr[0][1] + 4)
    for px, py in ptr[1:]:
      c.line_to(px + 3, py + 4)
    c.close_path()
    c.set_source_rgba(0, 0, 0, 0.45)
    c.fill()
    # Pointer body
    c.move_to(*ptr[0])
    for px, py in ptr[1:]:
      c.line_to(px, py)
    c.close_path()
    c.set_source_rgb(0.96, 0.98, 1.0)
    c.fill_preserve()
    c.set_source_rgb(0.08, 0.10, 0.14)
    c.set_line_width(2.6)
    c.stroke()
    c.restore()

  def _transform_pts(self, pts):
    if self.style_slug == "marker-whiteboard":
      return _wobble_pts(pts, amp=3.3, step=22.0, salt=1.3)
    if self.style_slug == "paper-cutout":
      return _wobble_pts(pts, amp=1.0, step=38.0, salt=2.7)
    return pts

  def stroke(self, pts, color, width=6, alpha=1.0, glow=True, p=1.0, dash=None, raw_color=False):
    if alpha <= 0 or p <= 0:
      return
    pts = A.partial(pts, p)
    if len(pts) < 2:
      return
    mc = self.map_color(color, raw=raw_color)
    tpts = self._transform_pts(pts)
    c = self.c

    # Style-specific stroke weight & dash adjustments
    w_eff = width
    if self.style_slug == "transit-map":
      w_eff = width * 1.28
    elif self.style_slug == "swiss-poster":
      w_eff = width * 1.12
    elif self.style_slug == "marker-whiteboard":
      w_eff = width * 1.15
    elif self.style_slug == "pixel-quest":
      w_eff = max(8.0, round(width / 4.0) * 4.0)

    if dash:
      c.set_dash(dash)

    # Paper-cutout & Storybook-isometric drop-shadow pass under strokes
    if self.style_slug == "paper-cutout":
      for ox, oy, sa in ((9, 11, 0.12), (5, 7, 0.22)):
        self._path([(px + ox, py + oy) for px, py in tpts])
        c.set_source_rgba(0.16, 0.13, 0.11, sa * alpha)
        c.set_line_width(w_eff * 1.05)
        c.stroke()
    elif self.style_slug == "storybook-isometric":
      self._path([(px + 6, py + 8) for px, py in tpts])
      c.set_source_rgba(*_darken(mc, 0.55), 0.22 * alpha)
      c.set_line_width(w_eff * 1.08)
      c.stroke()
    elif self.style_slug == "marker-whiteboard":
      # Double-pass organic dry-erase ink smudge
      wpts2 = _wobble_pts(pts, amp=2.8, step=26.0, salt=9.1)
      self._path([(px + 1.4, py + 1.2) for px, py in wpts2])
      c.set_source_rgba(*mc, 0.22 * alpha)
      c.set_line_width(w_eff * 1.32)
      c.stroke()

    use_glow = glow and self.spec["glow"]
    gs = self.spec["glow_strength"]
    layers = [(w_eff * 4.6, 0.05 * gs), (w_eff * 2.4, 0.11 * gs)] if use_glow else []
    for w, a in layers + [(w_eff, 1.0)]:
      self._path(tpts)
      c.set_source_rgba(*mc, a * alpha)
      c.set_line_width(w)
      c.stroke()
    c.set_dash([])

  def on_route_drawn(self, pts, color, width, p):
    """Style hook called by anim_dsl on `wire` and `line` elements (e.g., Transit Map stations)."""
    if self.style_slug != "transit-map" or p <= 0.05:
      return
    dpts = A.partial(pts, p)
    if len(dpts) < 2:
      return
    mc = self.map_color(color)
    c = self.c
    r = max(10.0, width * 1.15)
    # Draw white-ringed interchange station dots at every vertex reached
    for k, (sx, sy) in enumerate(dpts):
      if k > 0 and math.dist(dpts[k - 1], (sx, sy)) < r * 2.2:
        continue
      c.arc(sx, sy, r + 3.5, 0, 2 * math.pi)
      c.set_source_rgb(*mc)
      c.fill()
      c.arc(sx, sy, r - 1.5, 0, 2 * math.pi)
      c.set_source_rgb(1, 1, 1)
      c.fill()
      c.arc(sx, sy, r + 3.5, 0, 2 * math.pi)
      c.set_source_rgba(0.10, 0.12, 0.16, 0.55)
      c.set_line_width(2.0)
      c.stroke()

  def fill(self, pts, color, alpha, raw_color=False):
    if alpha <= 0 or len(pts) < 3:
      return
    mc = self.map_color(color, raw=raw_color)
    tpts = self._transform_pts(pts)
    c = self.c

    # Boost subtle dark-mode tint alphas slightly on light styles so cards read cleanly
    a_eff = alpha
    if self.light and alpha < 0.30:
      if self.style_slug in ("paper-cutout", "storybook-isometric"):
        a_eff = min(0.36, alpha * 2.1)
      elif self.style_slug in ("swiss-poster", "transit-map", "halftone-dossier"):
        a_eff = min(0.24, alpha * 1.65)

    # Paper-cutout & Storybook-isometric layered depth offsets
    if self.style_slug == "paper-cutout":
      for ox, oy, sa in ((12, 14, 0.11), (7, 9, 0.22)):
        self._path([(px + ox, py + oy) for px, py in tpts])
        c.close_path()
        c.set_source_rgba(0.16, 0.13, 0.11, sa * min(1.0, alpha * 3.0))
        c.fill()
    elif self.style_slug == "storybook-isometric":
      self._path([(px + 10, py + 13) for px, py in tpts])
      c.close_path()
      c.set_source_rgba(*_darken(mc, 0.65), min(0.42, a_eff * 1.45))
      c.fill()

    self._path(tpts)
    c.close_path()
    c.set_source_rgba(*mc, a_eff)
    c.fill()

    # Whiteboard diagonal marker hatch texture inside light-filled cards
    if self.style_slug == "marker-whiteboard" and 0.04 <= alpha <= 0.35:
      xs = [pt[0] for pt in tpts]
      ys = [pt[1] for pt in tpts]
      x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
      if (x1 - x0) > 60 and (y1 - y0) > 60:
        c.save()
        self._path(tpts)
        c.close_path()
        c.clip()
        c.set_source_rgba(*mc, 0.14)
        c.set_line_width(2.5)
        span = (x1 - x0) + (y1 - y0)
        for d in range(0, int(span), 26):
          c.move_to(x0 + d, y0)
          c.line_to(x0 + d - (y1 - y0), y1)
        c.stroke()
        c.restore()

  def dot(self, x, y, r, color, alpha=1.0, raw_color=False):
    if alpha <= 0:
      return
    mc = self.map_color(color, raw=raw_color)
    c = self.c
    if self.style_slug == "paper-cutout":
      c.arc(x + 5, y + 6, r * 1.05, 0, 2 * math.pi)
      c.set_source_rgba(0.16, 0.13, 0.11, 0.24 * alpha)
      c.fill()
    if self.spec["glow"]:
      gs = self.spec["glow_strength"]
      for rr, a in ((r * 2.8, 0.10 * gs), (r * 1.7, 0.24 * gs), (r, 1.0)):
        c.arc(x, y, rr, 0, 2 * math.pi)
        c.set_source_rgba(*mc, a * alpha)
        c.fill()
    else:
      rr = max(4.0, round(r / 2.0) * 2.0) if self.style_slug == "pixel-quest" else r
      c.arc(x, y, rr, 0, 2 * math.pi)
      c.set_source_rgba(*mc, alpha)
      c.fill()

  def text(self, s, x, y, size, color, alpha=1.0, italic=True, bold=False, align="center", raw_color=False):
    if alpha <= 0:
      return
    if self.spec.get("uppercase_labels"):
      s = str(s).upper()
    use_italic = False if self.spec.get("force_upright") else italic
    use_bold = True if self.style_slug in ("swiss-poster", "transit-map", "pixel-quest") else bold
    mc = self.map_color(color, raw=raw_color)
    c = self.c
    c.select_font_face(self.font_family,
                       cairo.FONT_SLANT_ITALIC if use_italic else cairo.FONT_SLANT_NORMAL,
                       cairo.FONT_WEIGHT_BOLD if use_bold else cairo.FONT_WEIGHT_NORMAL)
    c.set_font_size(size)
    xb, yb, tw, th, _, _ = c.text_extents(s)
    dx = {"center": -tw / 2 - xb, "right": -tw - xb, "left": -xb}[align]

    if self.style_slug == "paper-cutout":
      c.move_to(x + dx + 4, y + 5)
      c.set_source_rgba(0.16, 0.13, 0.11, 0.24 * alpha)
      c.show_text(s)
    elif self.style_slug == "storybook-isometric":
      c.move_to(x + dx + 3, y + 4)
      c.set_source_rgba(0.20, 0.18, 0.15, 0.16 * alpha)
      c.show_text(s)
    elif self.spec["glow"]:
      c.move_to(x + dx, y)
      c.set_source_rgba(*mc, 0.12 * self.spec["glow_strength"] * alpha)
      c.save()
      c.set_line_width(8)
      c.text_path(s)
      c.stroke()
      c.restore()

    c.move_to(x + dx, y)
    c.set_source_rgba(*mc, alpha)
    c.show_text(s)

  def rich(self, parts, x, y, size, color, a=1.0, raw_color=False):
    """Style-aware subscript formula text."""
    if a <= 0:
      return
    mc = self.map_color(color, raw=raw_color)
    c = self.c
    use_italic = not self.spec.get("force_upright")
    c.select_font_face(self.font_family,
                       cairo.FONT_SLANT_ITALIC if use_italic else cairo.FONT_SLANT_NORMAL,
                       cairo.FONT_WEIGHT_BOLD if self.style_slug in ("swiss-poster", "pixel-quest") else cairo.FONT_WEIGHT_NORMAL)
    total = 0.0
    for txt, sub in parts:
      c.set_font_size(size * (0.62 if sub else 1.0))
      total += c.text_extents(txt).x_advance
    cx = x - total / 2.0
    for txt, sub in parts:
      c.set_font_size(size * (0.62 if sub else 1.0))
      c.move_to(cx, y + (size * 0.22 if sub else 0.0))
      c.set_source_rgba(*mc, a)
      c.show_text(txt)
      cx += c.text_extents(txt).x_advance

  def halo(self, x, y, r, color, a):
    """Style-aware soft radial halo (suppressed on flat/light print styles)."""
    if a <= 0 or not self.spec["glow"]:
      return
    mc = self.map_color(color)
    gs = self.spec["glow_strength"]
    g = cairo.RadialGradient(x, y, 0, x, y, r)
    g.add_color_stop_rgba(0, *mc, 0.22 * gs * a)
    g.add_color_stop_rgba(1, *mc, 0)
    self.c.set_source(g)
    self.c.arc(x, y, r, 0, 2 * math.pi)
    self.c.fill()

  def frame_bytes(self):
    self.surf.flush()
    if self.pixel_scale == 1:
      return bytes(self.surf.get_data())
    sw, sh = W // self.pixel_scale, H // self.pixel_scale
    arr = np.frombuffer(self.surf.get_data(), dtype=np.uint8).reshape((sh, sw, 4))
    up = np.repeat(np.repeat(arr, self.pixel_scale, axis=0), self.pixel_scale, axis=1)
    return up.tobytes()

  def write_to_png(self, path):
    self.surf.flush()
    if self.pixel_scale == 1:
      self.surf.write_to_png(str(path))
      return
    raw = bytearray(self.frame_bytes())
    out_surf = cairo.ImageSurface.create_for_data(raw, cairo.FORMAT_ARGB32, W, H)
    out_surf.write_to_png(str(path))


def make_canvas(style="3b1b"):
  slug = resolve_style(style)
  return StyledCanvas(slug)


def render_scene_styled(fn, out, seconds=10.0, style="3b1b", preview_png=None, preview_t=4.0):
  """Render a scene callable `fn(cv, t)` to MP4 or a single PNG frame using any style."""
  cv = make_canvas(style)
  if preview_png:
    te = cv.effective_time(preview_t)
    cv.clear(te)
    fn(cv, te)
    cv.finish(te)
    cv.write_to_png(preview_png)
    return
  n = int(seconds * FPS)
  proc = subprocess.Popen(
      ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgra",
       "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium",
       "-crf", "18", "-pix_fmt", "yuv420p", str(out)], stdin=subprocess.PIPE)
  for i in range(n):
    te = cv.effective_time(i / FPS)
    cv.clear(te)
    fn(cv, te)
    cv.finish(te)
    proc.stdin.write(cv.frame_bytes())
  proc.stdin.close()
  if proc.wait():
    sys.exit(f"ffmpeg failed for {out}")
  print(f"{out.stem} [{cv.style_slug}]: {out}")

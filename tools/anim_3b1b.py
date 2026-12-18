#!/usr/bin/env python3
"""3Blue1Brown-style scene animations for the electrician shorts (pycairo + ffmpeg).

Each scene is a 9:16 clip (1080x1920, 30 fps). The build-up plays in the first ~3 s,
then the scene keeps gently moving (current dots, pulses) so shorts.py can cut it to
any voice length up to the clip length.

Text in Arabic is NOT drawn here: titles and captions come from shorts.py (ASS layer).
Only Latin labels (1.00 m, +20%, 30 mA) are drawn, in Latin Modern (LaTeX look).

Usage:
  python3 tools/anim_3b1b.py OUT_DIR [scene ...] [--seconds 10] [--preview]
Scenes: tab_hook tab_place tab_bad tab_height tab_size tab_future
"""

import argparse
import math
import subprocess
import sys
from pathlib import Path

import cairo

W, H, FPS = 1080, 1920, 30
BG = (0.075, 0.075, 0.08)
BLUE = (0.345, 0.769, 0.867)
GREEN = (0.514, 0.757, 0.404)
RED = (0.988, 0.384, 0.333)
YELLOW = (1.0, 0.83, 0.0)
WHITE = (0.925, 0.925, 0.925)
GREY = (0.55, 0.55, 0.58)
SERIF = "Latin Modern Roman"


# ------------------------------------------------------------------ helpers

def ease(x):
  x = max(0.0, min(1.0, x))
  return x * x * (3 - 2 * x)


def prog(t, start, dur):
  return ease((t - start) / dur) if dur > 0 else float(t >= start)


def rect_pts(x0, y0, x1, y1, r=0):
  if r <= 0:
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
  pts = []
  for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
    for k in range(9):
      a = math.radians(a0 + k * 90 / 8)
      pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
  pts.append(pts[0])
  return pts


def arc_pts(cx, cy, r, a0, a1, n=40):
  return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * k / n)),
           cy + r * math.sin(math.radians(a0 + (a1 - a0) * k / n))) for k in range(n + 1)]


def length(pts):
  return sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))


def partial(pts, p):
  """First p (0..1) of a polyline, by length."""
  if p >= 1:
    return pts
  if p <= 0:
    return pts[:1]
  target, out = length(pts) * p, [pts[0]]
  for i in range(len(pts) - 1):
    d = math.dist(pts[i], pts[i + 1])
    if d >= target:
      f = target / d if d else 0
      out.append((pts[i][0] + (pts[i + 1][0] - pts[i][0]) * f, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * f))
      return out
    target -= d
    out.append(pts[i + 1])
  return out


def point_at(pts, s):
  """Point at distance s along the polyline."""
  for i in range(len(pts) - 1):
    d = math.dist(pts[i], pts[i + 1])
    if s <= d:
      f = s / d if d else 0
      return (pts[i][0] + (pts[i + 1][0] - pts[i][0]) * f, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * f)
    s -= d
  return pts[-1]


class Canvas:
  def __init__(self):
    self.surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    self.c = cairo.Context(self.surf)
    self.c.set_line_cap(cairo.LINE_CAP_ROUND)
    self.c.set_line_join(cairo.LINE_JOIN_ROUND)

  def clear(self):
    c = self.c
    c.set_source_rgb(*BG)
    c.paint()
    # very soft vignette
    g = cairo.RadialGradient(W / 2, H * 0.45, 200, W / 2, H * 0.45, H * 0.75)
    g.add_color_stop_rgba(0, 0, 0, 0, 0)
    g.add_color_stop_rgba(1, 0, 0, 0, 0.55)
    c.set_source(g)
    c.paint()

  def _path(self, pts):
    c = self.c
    c.move_to(*pts[0])
    for p in pts[1:]:
      c.line_to(*p)

  def stroke(self, pts, color, width=6, alpha=1.0, glow=True, p=1.0, dash=None):
    if alpha <= 0 or p <= 0:
      return
    pts = partial(pts, p)
    if len(pts) < 2:
      return
    c = self.c
    if dash:
      c.set_dash(dash)
    layers = [(width * 5, 0.05), (width * 2.6, 0.10)] if glow else []
    for w, a in layers + [(width, 1.0)]:
      self._path(pts)
      c.set_source_rgba(*color, a * alpha)
      c.set_line_width(w)
      c.stroke()
    c.set_dash([])

  def fill(self, pts, color, alpha):
    if alpha <= 0:
      return
    self._path(pts)
    self.c.close_path()
    self.c.set_source_rgba(*color, alpha)
    self.c.fill()

  def dot(self, x, y, r, color, alpha=1.0):
    c = self.c
    for rr, a in ((r * 3, 0.10), (r * 1.8, 0.25), (r, 1.0)):
      c.arc(x, y, rr, 0, 2 * math.pi)
      c.set_source_rgba(*color, a * alpha)
      c.fill()

  def text(self, s, x, y, size, color, alpha=1.0, italic=True, bold=False, align="center"):
    if alpha <= 0:
      return
    c = self.c
    c.select_font_face(SERIF, cairo.FONT_SLANT_ITALIC if italic else cairo.FONT_SLANT_NORMAL,
                       cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
    c.set_font_size(size)
    xb, yb, tw, th, _, _ = c.text_extents(s)
    dx = {"center": -tw / 2 - xb, "right": -tw - xb, "left": -xb}[align]
    for off, a in ((4, 0.12), (0, 1.0)):
      c.move_to(x + dx, y)
      c.set_source_rgba(*color, a * alpha)
      if off:
        c.save()
        c.set_line_width(off * 2)
        c.text_path(s)
        c.stroke()
        c.restore()
      else:
        c.show_text(s)

  def flow(self, pts, t, color, speed=260, spacing=110, r=9, alpha=1.0):
    L = length(pts)
    if L <= 0:
      return
    s0 = (t * speed) % spacing
    s = s0
    while s < L:
      x, y = point_at(pts, s)
      self.dot(x, y, r, color, alpha)
      s += spacing

  def frame_bytes(self):
    self.surf.flush()
    return bytes(self.surf.get_data())


# ------------------------------------------------------------------ shared drawings

def panel(cv, t, x0, y0, x1, y1, start=0.0, filled=10, empty_glow=0.0, rows=2, cols=5,
          appear=True, pulse=True, highlight=None):
  """Distribution panel with rows x cols breakers. Returns slot rects."""
  p_box = prog(t, start, 1.0) if appear else 1.0
  breathe = 0.85 + 0.15 * math.sin(t * 2.2) if pulse and t > start + 2.5 else 1.0
  cv.stroke(rect_pts(x0, y0, x1, y1, 24), BLUE, 6, breathe, p=p_box)
  pad_x, pad_y = (x1 - x0) * 0.09, (y1 - y0) * 0.1
  gw = (x1 - x0 - 2 * pad_x) / cols
  gh = (y1 - y0 - 2 * pad_y) / rows
  slots = []
  for r in range(rows):
    rail_y = y0 + pad_y + gh * (r + 0.5)
    cv.stroke([(x0 + pad_x * 0.6, rail_y), (x1 - pad_x * 0.6, rail_y)], GREY, 3, 0.5 * prog(t, start + 0.6, 0.5), glow=False)
    for k in range(cols):
      i = r * cols + k
      bx0 = x0 + pad_x + gw * k + gw * 0.14
      bx1 = bx0 + gw * 0.72
      by0 = y0 + pad_y + gh * r + gh * 0.14
      by1 = by0 + gh * 0.72
      slots.append((bx0, by0, bx1, by1))
      st = start + 0.8 + 0.1 * i if appear else -10
      pts = rect_pts(bx0, by0, bx1, by1, 8)
      if i < filled:
        col = GREEN if highlight == i else BLUE
        cv.fill(pts, col, 0.18 * prog(t, st + 0.3, 0.3))
        cv.stroke(pts, col, 4, 1.0, p=prog(t, st, 0.4))
        # toggle lever
        lx = (bx0 + bx1) / 2
        cv.stroke([(lx, by0 + (by1 - by0) * 0.3), (lx, by0 + (by1 - by0) * 0.55)], col, 6, prog(t, st + 0.3, 0.3), glow=False)
      else:
        a = prog(t, st, 0.4)
        cv.stroke(pts, GREY, 3, 0.6 * a, glow=False, dash=[10, 10])
        if empty_glow > 0:
          g = 0.6 + 0.4 * math.sin(t * 4)
          cv.stroke(pts, GREEN, 5, empty_glow * g, dash=[14, 10])
  return slots


# ------------------------------------------------------------------ scenes

def tab_hook(cv, t):
  x0, y0, x1, y1 = 260, 470, 820, 1190
  feed = [(540, 330), (540, y0)]
  cv.stroke(feed, YELLOW, 6, 1.0, p=prog(t, 0.0, 0.6))
  panel(cv, t, x0, y0, x1, y1, start=0.4)
  if t > 2.4:
    cv.flow(feed, t, YELLOW, speed=200, spacing=60, r=7)
  # big "3" fades in at the side
  cv.text("3", 540, 1265, 100, YELLOW, prog(t, 2.2, 0.6), italic=False, bold=True)


def tab_place(cv, t):
  X0, Y0, X1, Y1 = 150, 470, 930, 1170
  p = prog(t, 0, 1.6)
  # outer walls with a door gap on the bottom (entrance)
  walls = [(700, Y1), (X0, Y1), (X0, Y0), (X1, Y0), (X1, Y1), (810, Y1)]
  cv.stroke(walls, WHITE, 6, 0.9, p=p)
  cv.stroke([(560, Y0), (560, 820)], WHITE, 4, 0.6, p=prog(t, 0.8, 0.6))
  cv.stroke([(X0, 820), (430, 820)], WHITE, 4, 0.6, p=prog(t, 1.0, 0.6))
  # door swing
  cv.stroke(arc_pts(700, Y1, 110, 0, -90), GREY, 3, 1.0, glow=False, p=prog(t, 1.6, 0.5), dash=[8, 8])
  cv.stroke([(700, Y1), (700, Y1 - 110)], WHITE, 5, prog(t, 1.6, 0.4))
  cv.text("entrée", 755, Y1 + 55, 40, GREY, prog(t, 1.8, 0.5))
  # panel next to the door
  a = prog(t, 2.2, 0.5)
  px0, py0, px1, py1 = 868, 1000, 918, 1100
  cv.fill(rect_pts(px0, py0, px1, py1, 6), GREEN, 0.25 * a)
  cv.stroke(rect_pts(px0, py0, px1, py1, 6), GREEN, 5, a)
  if t > 2.7:
    for k in range(3):
      ph = ((t - 2.7) * 0.8 + k / 3) % 1
      cv.stroke(arc_pts((px0 + px1) / 2, (py0 + py1) / 2, 40 + ph * 140, 0, 360, 60), GREEN, 3, (1 - ph) * 0.8, glow=False)
  path = [(755, Y1 - 30), (800, 1090), (850, 1050)]
  cv.stroke(path, YELLOW, 4, prog(t, 2.8, 0.4), glow=False, p=prog(t, 2.8, 0.6), dash=[12, 12])


def red_x(cv, cx, cy, s, p):
  cv.stroke([(cx - s, cy - s), (cx + s, cy + s)], RED, 12, 1.0, p=min(1, p * 2))
  cv.stroke([(cx + s, cy - s), (cx - s, cy + s)], RED, 12, 1.0, p=max(0, p * 2 - 1))


def tab_bad(cv, t):
  rows = [560, 840, 1120]
  # 1) shower
  st = 0.2
  a = prog(t, st, 0.6)
  cy = rows[0]
  cv.stroke([(420, cy - 120), (420, cy - 70), (500, cy - 70)], WHITE, 6, 1.0, p=a)
  cv.stroke([(470, cy - 70), (530, cy - 70), (545, cy - 45), (455, cy - 45), (470, cy - 70)], WHITE, 6, 1.0, p=a)
  if t > st + 0.4:
    for k in range(7):
      x = 465 + k * 13
      ph = ((t * 1.6) + k * 0.37) % 1
      y = cy - 35 + ph * 150
      cv.stroke([(x, y), (x - 3, y + 18)], BLUE, 4, (1 - ph) * a)
  cv.stroke(rect_pts(600, cy - 70, 660, cy + 10, 6), BLUE, 4, a)
  red_x(cv, 760, cy - 30, 55, prog(t, st + 0.8, 0.5))
  # 2) sink
  st = 1.4
  a = prog(t, st, 0.6)
  cy = rows[1]
  cv.stroke(arc_pts(500, cy - 40, 100, 0, 180), WHITE, 6, 1.0, p=a)
  cv.stroke([(400, cy - 40), (600, cy - 40)], WHITE, 6, 1.0, p=a)
  cv.stroke([(560, cy - 40), (560, cy - 110), (510, cy - 110), (510, cy - 90)], WHITE, 6, 1.0, p=a)
  if t > st + 0.5:
    ph = (t * 1.4) % 1
    cv.dot(510, cy - 80 + ph * 70, 7, BLUE, 1 - ph)
  cv.stroke(rect_pts(630, cy - 130, 680, cy - 60, 6), BLUE, 4, a)
  red_x(cv, 760, cy - 60, 55, prog(t, st + 0.8, 0.5))
  # 3) locked cupboard
  st = 2.6
  a = prog(t, st, 0.6)
  cy = rows[2]
  cv.stroke(rect_pts(400, cy - 150, 600, cy + 20, 8), WHITE, 6, 1.0, p=a)
  cv.stroke([(500, cy - 150), (500, cy + 20)], WHITE, 4, 1.0, p=a)
  cv.stroke(rect_pts(478, cy - 55, 522, cy - 20, 5), YELLOW, 5, a)
  cv.stroke(arc_pts(500, cy - 55, 16, 180, 360), YELLOW, 5, a)
  red_x(cv, 760, cy - 65, 55, prog(t, st + 0.8, 0.5))


def tab_height(cv, t):
  floor_y, ppm = 1170, 390
  y100, y180 = floor_y - ppm * 1.0, floor_y - ppm * 1.8
  cv.stroke([(120, floor_y), (960, floor_y)], WHITE, 6, 1.0, p=prog(t, 0, 0.7))
  for k in range(16):
    x = 140 + k * 52
    cv.stroke([(x, floor_y + 10), (x - 30, floor_y + 45)], GREY, 3, prog(t, 0.3 + k * 0.03, 0.3), glow=False)
  # panel between 1.00 and 1.80
  panel(cv, t, 600, y180 - 8, 900, y100 + 8, start=0.4, rows=2, cols=4, filled=8)
  # dimension 1.00 m
  p1 = prog(t, 1.4, 0.9)
  ytop = floor_y - (floor_y - y100) * p1
  cv.stroke([(500, floor_y), (500, ytop)], RED, 5, 1.0 if p1 > 0 else 0)
  if p1 > 0.98:
    cv.stroke([(485, y100 + 22), (500, y100), (515, y100 + 22)], RED, 5, 1.0, glow=False)
    cv.stroke([(500, y100), (600, y100)], RED, 3, 0.7, glow=False, dash=[10, 10])
  cv.text("1.00 m", 480, (floor_y + y100) / 2 + 20, 58, RED, prog(t, 2.0, 0.4), align="right")
  # dimension 1.80 m
  p2 = prog(t, 2.4, 1.0)
  ytop = floor_y - (floor_y - y180) * p2
  cv.stroke([(220, floor_y), (220, ytop)], RED, 5, 1.0 if p2 > 0 else 0)
  if p2 > 0.98:
    cv.stroke([(205, y180 + 22), (220, y180), (235, y180 + 22)], RED, 5, 1.0, glow=False)
    cv.stroke([(220, y180), (600, y180)], RED, 3, 0.7, glow=False, dash=[10, 10])
  cv.text("1.80 m", 240, y180 - 30, 58, RED, prog(t, 3.2, 0.4))
  # allowed band
  a = prog(t, 3.6, 0.6)
  cv.fill(rect_pts(520, y180, 960, y100), GREEN, 0.10 * a * (0.8 + 0.2 * math.sin(t * 3)))


def tab_size(cv, t):
  slots = panel(cv, t, 200, 500, 880, 1110, start=0.0, filled=8,
                empty_glow=prog(t, 2.6, 0.5))
  cv.text("+20%", 540, 1235, 96, GREEN, prog(t, 2.8, 0.5), italic=False, bold=True)
  _ = slots


def tab_future(cv, t):
  x0, y0, x1, y1 = 140, 520, 640, 1040
  slots = panel(cv, t, x0, y0, x1, y1, start=-10, filled=8, appear=False, pulse=False,
                highlight=8 if t > 1.6 else None)
  # the new breaker slides into slot 8
  bx0, by0, bx1, by1 = slots[8]
  p = prog(t, 0.5, 1.1)
  dx = (1 - p) * 700
  col = GREEN if p >= 1 else BLUE
  pts = rect_pts(bx0 + dx, by0, bx1 + dx, by1, 8)
  cv.fill(pts, col, 0.25)
  cv.stroke(pts, col, 5, 1.0)
  lx = (bx0 + bx1) / 2 + dx
  cv.stroke([(lx, by0 + (by1 - by0) * 0.3), (lx, by0 + (by1 - by0) * 0.55)], col, 6, 1.0, glow=False)
  # loads: AC (snowflake) and water heater
  ac = (870, 640)
  wh = (870, 950)
  a = prog(t, 2.6, 0.5)
  for ang in (0, 60, 120):
    r = math.radians(ang)
    cv.stroke([(ac[0] - 70 * math.cos(r), ac[1] - 70 * math.sin(r)), (ac[0] + 70 * math.cos(r), ac[1] + 70 * math.sin(r))], BLUE, 6, a)
  cv.stroke(rect_pts(wh[0] - 55, wh[1] - 95, wh[0] + 55, wh[1] + 95, 40), RED, 6, a)
  cv.stroke(arc_pts(wh[0], wh[1] - 10, 28, 0, 360, 40), RED, 4, a, glow=False)
  out = ((bx1 + bx0) / 2, by1)
  w1 = [out, (out[0], y1 + 60), (720, y1 + 60), (720, ac[1]), (ac[0] - 80, ac[1])]
  w2 = [out, (out[0], y1 + 60), (720, y1 + 60), (720, wh[1]), (wh[0] - 60, wh[1])]
  cv.stroke(w1, YELLOW, 5, 1.0, p=prog(t, 1.8, 0.8))
  cv.stroke(w2, YELLOW, 5, 1.0, p=prog(t, 2.0, 0.8))
  if t > 2.9:
    cv.flow(w1, t, YELLOW, speed=240, spacing=90, r=7)
    cv.flow(w2, t + 0.2, YELLOW, speed=240, spacing=90, r=7)


SCENES = {f.__name__: f for f in (tab_hook, tab_place, tab_bad, tab_height, tab_size, tab_future)}


def render(name, out, seconds, preview=False):
  fn = SCENES[name]
  cv = Canvas()
  if preview:
    for ts in (1.0, 4.0):
      cv.clear()
      fn(cv, ts)
      cv.surf.write_to_png(str(out.with_name(f"{name}_t{ts:.0f}.png")))
    return
  n = int(seconds * FPS)
  proc = subprocess.Popen(
      ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgra",
       "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium",
       "-crf", "18", "-pix_fmt", "yuv420p", str(out)], stdin=subprocess.PIPE)
  for i in range(n):
    cv.clear()
    fn(cv, i / FPS)
    proc.stdin.write(cv.frame_bytes())
  proc.stdin.close()
  if proc.wait():
    sys.exit(f"ffmpeg failed for {name}")
  print(f"{name}: {out}")


def main():
  ap = argparse.ArgumentParser()
  ap.add_argument("out_dir")
  ap.add_argument("scenes", nargs="*")
  ap.add_argument("--seconds", type=float, default=10)
  ap.add_argument("--preview", action="store_true", help="write 2 PNG frames per scene instead of video")
  a = ap.parse_args()
  out = Path(a.out_dir)
  out.mkdir(parents=True, exist_ok=True)
  for name in a.scenes or SCENES:
    render(name, out / f"{name}.mp4", a.seconds, a.preview)


if __name__ == "__main__":
  main()

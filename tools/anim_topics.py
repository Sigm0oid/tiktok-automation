#!/usr/bin/env python3
"""More 3Blue1Brown-style scenes: wires, earth, RCD, sockets, air conditioner.

Usage: python3 tools/anim_topics.py OUT_DIR [scene ...] [--preview]
Uses the helpers and renderer from anim_3b1b.py (same folder).
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import anim_3b1b as A  # noqa: E402
from anim_3b1b import (BLUE, GREEN, RED, YELLOW, WHITE, GREY, arc_pts, rect_pts, prog,  # noqa: E402
                       panel, red_x)

COPPER = (0.86, 0.52, 0.25)
ALU = (0.70, 0.72, 0.75)


def rich(cv, parts, x, y, size, color, a=1.0):
  """Centered italic text with subscripts: parts = [("I", False), ("1", True), ...]."""
  if a <= 0:
    return
  import cairo
  c = cv.c
  c.select_font_face(A.SERIF, cairo.FONT_SLANT_ITALIC, cairo.FONT_WEIGHT_NORMAL)
  total = 0
  for txt, sub in parts:
    c.set_font_size(size * (0.62 if sub else 1))
    total += c.text_extents(txt).x_advance
  cx = x - total / 2
  for txt, sub in parts:
    c.set_font_size(size * (0.62 if sub else 1))
    c.move_to(cx, y + (size * 0.22 if sub else 0))
    c.set_source_rgba(*color, a)
    c.show_text(txt)
    cx += c.text_extents(txt).x_advance


# ------------------------------------------------------------------ icons

def circle(cv, cx, cy, r, color, width=5, alpha=1.0, p=1.0, glow=True):
  cv.stroke(arc_pts(cx, cy, r, -90, 270, 72), color, width, alpha, p=p, glow=glow)


def disk(cv, cx, cy, r, color, alpha):
  cv.fill(arc_pts(cx, cy, r, 0, 360, 72), color, alpha)


def check(cv, cx, cy, s, p):
  cv.stroke([(cx - s, cy), (cx - s * 0.3, cy + s * 0.7), (cx + s, cy - s * 0.8)], GREEN, 12, 1.0, p=p)


def bulb(cv, cx, cy, s, color, a):
  cv.stroke(arc_pts(cx, cy, s, 140, 400, 50), color, 5, a)
  cv.stroke([(cx - s * 0.45, cy + s * 0.75), (cx - s * 0.45, cy + s * 1.2), (cx + s * 0.45, cy + s * 1.2),
             (cx + s * 0.45, cy + s * 0.75)], color, 5, a)


def socket_icon(cv, cx, cy, s, color, a, earth=True):
  cv.stroke(rect_pts(cx - s, cy - s, cx + s, cy + s, s * 0.3), color, 5, a)
  circle(cv, cx, cy, s * 0.62, color, 3, a, glow=False)
  cv.dot(cx - s * 0.27, cy, s * 0.09, color, a)
  cv.dot(cx + s * 0.27, cy, s * 0.09, color, a)
  if earth:
    cv.stroke([(cx, cy - s * 0.62), (cx, cy - s * 0.38)], color, 4, a, glow=False)


def plate(cv, cx, cy, s, color, a):
  cv.stroke(rect_pts(cx - s, cy - s * 0.7, cx + s, cy + s * 0.7, 10), color, 5, a)
  circle(cv, cx - s * 0.45, cy, s * 0.32, color, 4, a)
  circle(cv, cx + s * 0.45, cy, s * 0.32, color, 4, a)


def washer(cv, cx, cy, s, color, a, p=1.0):
  cv.stroke(rect_pts(cx - s, cy - s * 1.15, cx + s, cy + s * 1.15, 18), color, 6, a, p=p)
  circle(cv, cx, cy + s * 0.15, s * 0.6, color, 5, a, p=p)
  cv.stroke([(cx - s * 0.8, cy - s * 0.8), (cx - s * 0.3, cy - s * 0.8)], color, 5, a, p=p)


def shower(cv, cx, cy, a, t):
  cv.stroke([(cx - 60, cy - 90), (cx - 60, cy - 50), (cx + 10, cy - 50)], WHITE, 6, a)
  cv.stroke([(cx - 10, cy - 50), (cx + 40, cy - 50), (cx + 55, cy - 25), (cx - 25, cy - 25), (cx - 10, cy - 50)], WHITE, 6, a)
  for k in range(6):
    ph = ((t * 1.6) + k * 0.37) % 1
    x = cx - 12 + k * 12
    y = cy - 15 + ph * 120
    cv.stroke([(x, y), (x - 3, y + 16)], BLUE, 4, (1 - ph) * a)


def person(cv, x, y, s, color, a, p=1.0):
  circle(cv, x, y - s * 1.6, s * 0.28, color, 5, a, p=p)
  cv.stroke([(x, y - s * 1.3), (x, y - s * 0.4)], color, 6, a, p=p)
  cv.stroke([(x - s * 0.45, y + s * 0.4), (x, y - s * 0.4), (x + s * 0.45, y + s * 0.4)], color, 6, a, p=p)


def ground_sym(cv, x, y, color, a):
  cv.stroke([(x, y - 50), (x, y)], color, 5, a)
  for k, w in enumerate((50, 32, 14)):
    cv.stroke([(x - w, y + k * 16), (x + w, y + k * 16)], color, 5, a)


def ac_unit(cv, cx, cy, w, a, t=0.0, air=True):
  h = w * 0.32
  cv.stroke(rect_pts(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2, 22), WHITE, 6, a)
  cv.stroke([(cx - w * 0.38, cy + h * 0.25), (cx + w * 0.38, cy + h * 0.25)], GREY, 4, a, glow=False)
  for ang in (0, 60, 120):
    r = math.radians(ang)
    cv.stroke([(cx + w * 0.33 - 22 * math.cos(r), cy - h * 0.1 - 22 * math.sin(r)),
               (cx + w * 0.33 + 22 * math.cos(r), cy - h * 0.1 + 22 * math.sin(r))], BLUE, 4, a, glow=False)
  if air:
    for k in range(4):
      ph = ((t * 0.7) + k * 0.25) % 1
      x0 = cx - w * 0.3 + k * w * 0.2
      y0 = cy + h * 0.6 + ph * 260
      pts = [(x0 + 18 * math.sin((y0 + j * 12) / 30), y0 + j * 12) for j in range(8)]
      cv.stroke(pts, BLUE, 4, a * (1 - ph), glow=False)


def breaker(cv, cx, cy, tripped, color, a):
  cv.stroke(rect_pts(cx - 40, cy - 70, cx + 40, cy + 70, 10), color, 5, a)
  ly = cy + 25 if tripped else cy - 25
  cv.stroke([(cx, cy), (cx, ly)], color, 9, a, glow=False)
  cv.dot(cx, ly, 10, color, a)


def multiplug(cv, x, y, a, hot=0.0, t=0.0):
  cv.stroke(rect_pts(x, y, x + 260, y + 70, 16), WHITE, 5, a)
  for k in range(3):
    circle(cv, x + 50 + k * 80, y + 35, 18, WHITE, 3, a, glow=False)
  if hot > 0:
    g = 0.5 + 0.5 * math.sin(t * 7)
    cv.stroke(rect_pts(x - 8, y - 8, x + 268, y + 78, 22), RED, 10, hot * g)


def spark(cv, x, y, s, a, t):
  if a <= 0:
    return
  j = (math.sin(t * 23) + 1) * 0.5
  cv.stroke([(x, y), (x + s * 0.5, y - s * (0.4 + 0.3 * j)), (x + s * 0.2, y - s * 0.5),
             (x + s * 0.8, y - s * 1.1)], YELLOW, 6, a)


# ------------------------------------------------------------------ wires (الخيوط)

def wire_wavy(y, x0=100, x1=980, amp=14):
  return [(x, y + amp * math.sin(x / 70)) for x in range(x0, x1 + 1, 20)]


def w_hook(cv, t):
  for k, (y, col) in enumerate(((680, BLUE), (830, YELLOW), (980, RED))):
    pts = wire_wavy(y)
    cv.stroke(pts, col, 14, 1.0, p=prog(t, 0.2 + k * 0.4, 1.2))
    if col == YELLOW:
      cv.stroke(pts, GREEN, 14, 1.0, glow=False, p=prog(t, 0.2 + k * 0.4, 1.2), dash=[26, 26])
    if t > 2.2:
      cv.flow(pts, t + k * 0.3, WHITE, speed=220, spacing=150, r=6, alpha=0.8)
  cv.text("3", 540, 1220, 100, YELLOW, prog(t, 2.0, 0.5), italic=False, bold=True)


def w_gauge(cv, t):
  items = [(250, 1.5, bulb), (540, 2.5, socket_icon), (830, 6, plate)]
  for k, (x, mm, icon) in enumerate(items):
    st = 0.2 + k * 0.8
    a = prog(t, st, 0.5)
    r_cu = 26 * math.sqrt(mm)
    circle(cv, x, 880, r_cu + 26, GREY, 5, a)
    disk(cv, x, 880, r_cu * prog(t, st + 0.2, 0.5), COPPER, 0.9)
    circle(cv, x, 880, r_cu, COPPER, 3, a)
    icon(cv, x, 610, 60, WHITE, prog(t, st + 0.4, 0.4))
    cv.text(f"{mm:g} mm²", x, 1060, 52, COPPER, prog(t, st + 0.5, 0.4))
    cv.stroke([(x, 700), (x, 790)], GREY, 3, prog(t, st + 0.4, 0.4), glow=False, dash=[8, 8])


def w_colors(cv, t):
  rows = [(640, BLUE, "N"), (830, YELLOW, "PE"), (1020, RED, "L")]
  for k, (y, col, lab) in enumerate(rows):
    st = 0.2 + k * 0.7
    pts = [(120, y), (800, y)]
    cv.stroke(pts, col, 26, 1.0, p=prog(t, st, 0.7))
    if col == YELLOW:
      cv.stroke(pts, GREEN, 26, 1.0, glow=False, p=prog(t, st, 0.7), dash=[34, 34])
    cv.text(lab, 900, y + 20, 70, col if col != YELLOW else GREEN, prog(t, st + 0.6, 0.4))
    if t > 3:
      cv.flow(pts, t + k, WHITE, speed=180, spacing=160, r=5, alpha=0.7)


def w_quality(cv, t):
  a = prog(t, 0.2, 0.6)
  circle(cv, 300, 820, 150, GREY, 6, a)
  disk(cv, 300, 820, 118 * prog(t, 0.5, 0.6), COPPER, 0.9)
  cv.text("Cu", 300, 1050, 64, COPPER, prog(t, 0.9, 0.4))
  check(cv, 300, 1160, 45, prog(t, 1.2, 0.5))
  b = prog(t, 1.6, 0.6)
  circle(cv, 780, 820, 150, GREY, 6, b)
  disk(cv, 780, 820, 60 * prog(t, 1.9, 0.5), ALU, 0.9)
  circle(cv, 780, 820, 62, COPPER, 5, b)
  if t > 2.6:
    g = 0.5 + 0.5 * math.sin(t * 6)
    circle(cv, 780, 820, 165, RED, 8, 0.7 * g)
  cv.text("Al + Cu", 780, 1050, 64, ALU, prog(t, 2.3, 0.4))
  red_x(cv, 780, 1160, 40, prog(t, 2.6, 0.5))


def w_end(cv, t):
  slots = panel(cv, t, 300, 460, 780, 900, start=0.0, filled=10)
  for k, (dx, col) in enumerate(((-120, BLUE), (0, YELLOW), (120, RED))):
    pts = [(540 + dx, 900), (540 + dx, 1000), (540 + dx * 2.6, 1120), (540 + dx * 2.6, 1240)]
    cv.stroke(pts, col, 9, 1.0, p=prog(t, 1.4 + k * 0.2, 0.8))
    if col == YELLOW:
      cv.stroke(pts, GREEN, 9, 1.0, glow=False, p=prog(t, 1.4 + k * 0.2, 0.8), dash=[18, 18])
    if t > 2.6:
      cv.flow(pts, t, WHITE, speed=160, spacing=80, r=5, alpha=0.8)
  _ = slots


# ------------------------------------------------------------------ earth (الأرض)

def e_hook(cv, t):
  washer(cv, 540, 800, 170, WHITE, 1.0, p=prog(t, 0.2, 1.2))
  spark(cv, 720, 740, 120, prog(t, 1.4, 0.2), t)
  cv.text("?", 540, 1230, 140, YELLOW, prog(t, 2.0, 0.5), italic=False, bold=True)


def e_no(cv, t):
  fault = prog(t, 1.0, 0.5)
  g = 0.6 + 0.4 * math.sin(t * 6)
  washer(cv, 380, 800, 150, WHITE, 1.0)
  cv.stroke(rect_pts(230, 628, 530, 972, 18), RED, 8, fault * g)
  person(cv, 760, 1150, 170, WHITE, prog(t, 0.3, 0.8))
  cv.stroke([(760, 1010), (650, 900), (532, 900)], WHITE, 6, prog(t, 0.6, 0.6))
  cv.stroke([(80, 1150), (1000, 1150)], GREY, 4, 1.0, glow=False)
  path = [(532, 900), (650, 900), (760, 1010), (760, 1080), (760, 1150), (760, 1220)]
  if t > 1.8:
    cv.stroke(path, RED, 7, 0.9)
    cv.flow(path, t, RED, speed=220, spacing=60, r=8)
  ground_sym(cv, 760, 1240, GREY, prog(t, 0.8, 0.4))


def e_yes(cv, t):
  washer(cv, 380, 800, 150, WHITE, 1.0)
  person(cv, 760, 1150, 170, WHITE, 1.0)
  cv.stroke([(80, 1150), (1000, 1150)], GREY, 4, 1.0, glow=False)
  pe = [(260, 972), (260, 1080), (180, 1080), (180, 1180)]
  cv.stroke(pe, YELLOW, 9, 1.0, p=prog(t, 0.3, 0.8))
  cv.stroke(pe, GREEN, 9, 1.0, glow=False, p=prog(t, 0.3, 0.8), dash=[16, 16])
  ground_sym(cv, 180, 1200, GREEN, prog(t, 0.9, 0.4))
  if t > 1.3:
    cv.flow(pe, t, YELLOW, speed=240, spacing=60, r=8, alpha=1.0 if t < 2.6 else 0.3)
  breaker(cv, 820, 560, t > 2.4, GREEN if t > 2.4 else BLUE, prog(t, 0.6, 0.4))
  cv.text("OFF", 820, 690, 44, GREEN, prog(t, 2.5, 0.3), italic=False, bold=True)
  check(cv, 860, 900, 40, prog(t, 2.8, 0.5))


def e_socket(cv, t):
  a = prog(t, 0.2, 0.8)
  socket_icon(cv, 540, 760, 230, WHITE, a, earth=False)
  g = 0.6 + 0.4 * math.sin(t * 4)
  pin = prog(t, 1.2, 0.5)
  cv.stroke([(540, 618), (540, 690)], GREEN, 16, pin * g)
  pe = [(540, 990), (540, 1110), (760, 1110), (760, 1230)]
  cv.stroke(pe, YELLOW, 9, 1.0, p=prog(t, 1.8, 0.8))
  cv.stroke(pe, GREEN, 9, 1.0, glow=False, p=prog(t, 1.8, 0.8), dash=[16, 16])
  cv.text("PE", 860, 1200, 60, GREEN, prog(t, 2.5, 0.4))


def e_rod(cv, t):
  soil_y = 860
  cv.stroke([(80, soil_y), (1000, soil_y)], WHITE, 5, prog(t, 0, 0.6))
  for k in range(6):
    y = soil_y + 70 + k * 65
    cv.stroke([(80, y), (1000, y)], COPPER, 2, 0.25 * prog(t, 0.3 + k * 0.08, 0.4), glow=False, dash=[30, 20])
  depth = prog(t, 0.8, 1.2)
  cv.stroke([(540, soil_y - 80), (540, soil_y - 80 + 420 * depth)], ALU, 16, 1.0)
  pe = [(540, soil_y - 80), (540, 560), (320, 560)]
  cv.stroke(pe, YELLOW, 8, 1.0, p=prog(t, 2.0, 0.6))
  cv.stroke(pe, GREEN, 8, 1.0, glow=False, p=prog(t, 2.0, 0.6), dash=[16, 16])
  cv.text("R < 100 Ω", 760, 760, 64, GREEN, prog(t, 2.6, 0.5))


# ------------------------------------------------------------------ RCD (الديفرنسيال)

def d_hook(cv, t):
  panel(cv, t, 260, 470, 820, 1150, start=0.2, highlight=0)
  cv.text("30 mA", 540, 1250, 80, GREEN, prog(t, 2.2, 0.5))


def toroid(cv, t, leak):
  circle(cv, 540, 760, 120, BLUE, 16, 1.0, p=prog(t, 0.1, 0.8))
  L = [(500, 420), (500, 1250)]
  N = [(580, 1250), (580, 420)]
  cv.stroke(L, RED, 7, 1.0, p=prog(t, 0.5, 0.7))
  cv.stroke(N, BLUE, 7, 1.0, p=prog(t, 0.7, 0.7))
  if t > 1.4:
    cv.flow(L, t, RED, speed=230, spacing=90, r=7)
    cv.flow(N, t, BLUE, speed=230 * (0.6 if leak else 1.0), spacing=90, r=7)
  rich(cv, [("I", False), ("1", True)], 440, 480, 60, RED, prog(t, 1.2, 0.4))
  rich(cv, [("I", False), ("2", True)], 650, 480, 60, BLUE, prog(t, 1.2, 0.4))


def d_how(cv, t):
  toroid(cv, t, False)
  rich(cv, [("I", False), ("1", True), (" = I", False), ("2", True)], 820, 980, 70, WHITE, prog(t, 2.0, 0.5))


def d_leak(cv, t):
  toroid(cv, t, True)
  br = [(500, 1000), (780, 1000), (780, 1120)]
  cv.stroke(br, RED, 6, 1.0, p=prog(t, 0.8, 0.6))
  ground_sym(cv, 780, 1140, RED, prog(t, 1.2, 0.3))
  if t > 1.4:
    cv.flow(br, t, RED, speed=200, spacing=70, r=7)
  rich(cv, [("I", False), ("1", True), (" − I", False), ("2", True), (" > 30 mA", False)], 540, 380, 58, YELLOW, prog(t, 1.8, 0.5))
  breaker(cv, 860, 700, t > 2.6, GREEN if t > 2.6 else BLUE, prog(t, 1.0, 0.4))


def d_30(cv, t):
  cx, cy, r = 540, 1080, 340
  cv.stroke(arc_pts(cx, cy, r, 180, 360, 80), GREY, 8, prog(t, 0, 0.8))
  cv.stroke(arc_pts(cx, cy, r, 180, 198, 20), GREEN, 16, prog(t, 0.6, 0.4))
  for k in range(11):
    ang = math.radians(180 + k * 18)
    cv.stroke([(cx + (r - 30) * math.cos(ang), cy + (r - 30) * math.sin(ang)),
               (cx + r * math.cos(ang), cy + r * math.sin(ang))], GREY, 4, prog(t, 0.4, 0.5), glow=False)
  sweep = prog(t, 1.0, 1.2)
  ang = math.radians(180 + 18 * sweep)
  cv.stroke([(cx, cy), (cx + (r - 50) * math.cos(ang), cy + (r - 50) * math.sin(ang))], YELLOW, 8, prog(t, 0.9, 0.3))
  cv.dot(cx, cy, 14, YELLOW, prog(t, 0.9, 0.3))
  cv.text("30 mA", 300, 1170, 64, GREEN, prog(t, 2.0, 0.4))
  cv.text("300 mA", 820, 1170, 52, GREY, prog(t, 2.3, 0.4))
  red_x(cv, 820, 1240, 26, prog(t, 2.6, 0.4))


def d_where(cv, t):
  rows = [560, 830, 1100]
  shower(cv, 420, rows[0] + 40, prog(t, 0.2, 0.5), t)
  check(cv, 720, rows[0], 45, prog(t, 0.8, 0.4))
  plate(cv, 420, rows[1], 90, WHITE, prog(t, 1.2, 0.5))
  check(cv, 720, rows[1], 45, prog(t, 1.8, 0.4))
  washer(cv, 420, rows[2], 80, WHITE, prog(t, 2.2, 0.5))
  check(cv, 720, rows[2], 45, prog(t, 2.8, 0.4))


# ------------------------------------------------------------------ sockets (البريزات)

def s_hook(cv, t):
  socket_icon(cv, 220, 760, 80, WHITE, prog(t, 0.2, 0.5))
  cv.stroke([(300, 760), (380, 760), (380, 860)], WHITE, 5, prog(t, 0.6, 0.4))
  multiplug(cv, 300, 860, prog(t, 0.8, 0.5), hot=prog(t, 2.0, 0.5), t=t)
  cv.stroke([(510, 930), (510, 1010)], WHITE, 5, prog(t, 1.2, 0.4))
  multiplug(cv, 440, 1010, prog(t, 1.4, 0.5), hot=prog(t, 2.2, 0.5), t=t)
  spark(cv, 720, 1000, 90, prog(t, 2.4, 0.2), t)


def s_count(cv, t):
  X0, Y0, X1, Y1, MX = 120, 480, 960, 1180, 600
  cv.stroke([(X0, Y0), (X1, Y0), (X1, Y1), (X0, Y1), (X0, Y0)], WHITE, 6, 0.9, p=prog(t, 0, 1.2))
  cv.stroke([(MX, Y0), (MX, Y1)], WHITE, 4, 0.6, p=prog(t, 0.8, 0.5))
  spots = [(X0 + 18, 620), (X0 + 18, 980), (300, Y1 - 18), (480, Y0 + 18), (MX - 18, 860),
           (MX + 18, 700), (X1 - 18, 640), (800, Y1 - 18)]
  for k, (x, y) in enumerate(spots):
    a = prog(t, 1.2 + k * 0.18, 0.3)
    cv.fill(rect_pts(x - 18, y - 18, x + 18, y + 18, 6), YELLOW, 0.3 * a)
    cv.stroke(rect_pts(x - 18, y - 18, x + 18, y + 18, 6), YELLOW, 4, a)
  cv.text("×5", 360, 860, 80, YELLOW, prog(t, 2.8, 0.4))
  cv.text("×3", 780, 940, 80, YELLOW, prog(t, 3.0, 0.4))


def s_height(cv, t):
  floor_y = 1160
  cv.stroke([(100, floor_y), (980, floor_y)], WHITE, 6, prog(t, 0, 0.6))
  # water on the floor
  if t > 0.8:
    ph = (t * 0.8) % 1
    pts = [(x, floor_y - 10 - 6 * math.sin(x / 25 + t * 4)) for x in range(110, 520, 10)]
    cv.stroke(pts, BLUE, 5, 0.8, glow=False)
    _ = ph
  socket_icon(cv, 300, floor_y - 45, 38, WHITE, prog(t, 0.4, 0.4))
  red_x(cv, 300, floor_y - 160, 40, prog(t, 1.2, 0.5))
  y30 = floor_y - 330
  socket_icon(cv, 760, y30, 55, WHITE, prog(t, 1.8, 0.4))
  p = prog(t, 2.2, 0.8)
  cv.stroke([(600, floor_y), (600, floor_y - (floor_y - y30) * p)], RED, 5, 1.0 if p > 0 else 0)
  if p > 0.98:
    cv.stroke([(585, y30 + 22), (600, y30), (615, y30 + 22)], RED, 5, 1.0, glow=False)
  cv.text("30 cm", 580, (floor_y + y30) / 2 + 20, 56, RED, prog(t, 2.8, 0.4), align="right")
  check(cv, 760, y30 - 140, 40, prog(t, 3.0, 0.4))


def s_kitchen(cv, t):
  cy = 1000
  cv.stroke([(100, cy), (980, cy)], WHITE, 8, prog(t, 0, 0.6))
  for k in range(4):
    cv.stroke(rect_pts(110 + k * 218, cy + 20, 310 + k * 218, cy + 240, 10), GREY, 3, prog(t, 0.3 + k * 0.1, 0.4), glow=False)
  cv.stroke(arc_pts(220, cy, 90, 0, 180), WHITE, 5, prog(t, 0.6, 0.5))
  cv.stroke([(260, cy), (260, cy - 80), (220, cy - 80)], WHITE, 5, prog(t, 0.6, 0.5))
  plate(cv, 840, cy - 40, 100, WHITE, prog(t, 0.8, 0.5))
  socket_icon(cv, 470, cy - 160, 45, WHITE, prog(t, 1.4, 0.4))
  socket_icon(cv, 610, cy - 160, 45, WHITE, prog(t, 1.6, 0.4))
  check(cv, 540, cy - 300, 40, prog(t, 2.0, 0.4))
  socket_icon(cv, 220, cy - 200, 40, GREY, prog(t, 2.4, 0.4))
  red_x(cv, 220, cy - 200, 50, prog(t, 2.7, 0.4))
  socket_icon(cv, 840, cy - 230, 40, GREY, prog(t, 2.6, 0.4))
  red_x(cv, 840, cy - 230, 50, prog(t, 2.9, 0.4))


def s_multi(cv, t):
  multiplug(cv, 80, 800, prog(t, 0.2, 0.5), hot=prog(t, 0.8, 0.5), t=t)
  spark(cv, 300, 790, 70, prog(t, 1.0, 0.2), t)
  red_x(cv, 210, 1010, 45, prog(t, 1.2, 0.5))
  for k in range(3):
    socket_icon(cv, 820, 620 + k * 190, 60, WHITE, prog(t, 1.8 + k * 0.3, 0.4))
  check(cv, 820, 1210, 45, prog(t, 2.9, 0.4))


# ------------------------------------------------------------------ air conditioner (الكليماتيزور)

def c_hook(cv, t):
  ac_unit(cv, 540, 640, 640, prog(t, 0.2, 0.8), t, air=t > 1.2)
  cv.text("3", 540, 1240, 100, YELLOW, prog(t, 2.0, 0.5), italic=False, bold=True)


def c_line(cv, t):
  slots = panel(cv, t, 100, 560, 420, 900, start=-10, appear=False, rows=2, cols=3, filled=6,
                highlight=5 if t > 1.5 else None)
  s1 = slots[0]
  out1 = [((s1[0] + s1[2]) / 2, 900), ((s1[0] + s1[2]) / 2, 1080), (640, 1080)]
  cv.stroke(out1, WHITE, 5, prog(t, 0.2, 0.6), p=prog(t, 0.2, 0.8))
  for k in range(3):
    socket_icon(cv, 700 + k * 110, 1080, 38, WHITE, prog(t, 0.6 + k * 0.15, 0.3))
  s5 = slots[5]
  out2 = [((s5[0] + s5[2]) / 2, 560), ((s5[0] + s5[2]) / 2, 460), (540, 460), (540, 560)]
  ac_unit(cv, 760, 620, 380, prog(t, 1.2, 0.5), t, air=t > 2.4)
  out2 = [((s5[0] + s5[2]) / 2, 560), ((s5[0] + s5[2]) / 2, 450), (570, 450), (570, 620)]
  cv.stroke(out2, YELLOW, 6, 1.0, p=prog(t, 1.6, 0.8))
  if t > 2.4:
    cv.flow(out2, t, YELLOW, speed=200, spacing=70, r=7)


def c_breaker(cv, t):
  slots = panel(cv, t, 240, 560, 840, 1120, start=0.0, filled=10, highlight=4)
  bx0, by0, bx1, by1 = slots[4]
  cv.text("AC", (bx0 + bx1) / 2, by0 - 30, 52, GREEN, prog(t, 2.0, 0.4), italic=False, bold=True)
  ac_unit(cv, 540, 430, 360, prog(t, 2.2, 0.5), t, air=False)


def c_gauge(cv, t):
  a = prog(t, 0.2, 0.6)
  circle(cv, 540, 800, 190, GREY, 6, a)
  disk(cv, 540, 800, 26 * math.sqrt(2.5) * 3.2 * prog(t, 0.6, 0.6), COPPER, 0.9)
  cv.text("min 2.5 mm²", 540, 1100, 80, COPPER, prog(t, 1.4, 0.5))
  cv.stroke(arc_pts(540, 800, 230, -90, 270, 72), YELLOW, 4, 0.6 * prog(t, 2.0, 0.4), glow=False, dash=[14, 14])


def c_end(cv, t):
  ac_unit(cv, 540, 620, 640, 1.0, t, air=True)
  check(cv, 540, 1150, 60, prog(t, 1.0, 0.5))


SCENES = {f.__name__: f for f in (
    w_hook, w_gauge, w_colors, w_quality, w_end,
    e_hook, e_no, e_yes, e_socket, e_rod,
    d_hook, d_how, d_leak, d_30, d_where,
    s_hook, s_count, s_height, s_kitchen, s_multi,
    c_hook, c_line, c_breaker, c_gauge, c_end)}

if __name__ == "__main__":
  A.SCENES.clear()
  A.SCENES.update(SCENES)
  A.main()

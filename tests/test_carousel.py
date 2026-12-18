#!/usr/bin/env python3
"""Unit and integration tests for `tools/carousel.py`."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import carousel  # noqa: E402
import cover_styles  # noqa: E402


REAL_SCRIPT_DARK = ROOT / "videos" / "2026-12-13" / "ghaltat_bannaya" / "script.json"
REAL_SCRIPT_LIGHT = ROOT / "videos" / "2026-12-13" / "kifech_tekhtar_electricien" / "script.json"


class TestCarouselHelpers(unittest.TestCase):
  def test_carousel_dir_isolation_and_aliases(self):
    p = ROOT / "videos" / "2026-12-13" / "demo" / "script.json"
    self.assertEqual(carousel.carousel_dir(p, "3b1b"), p.parent / "frames")
    self.assertEqual(carousel.carousel_dir(p, "swiss-poster"), p.parent / "frames" / "swiss-poster")
    self.assertEqual(carousel.carousel_dir(p, "swiss-motion"), p.parent / "frames" / "swiss-poster")
    self.assertEqual(carousel.carousel_dir(p, "blueprint"), p.parent / "frames" / "blueprint-schematic")

  def test_rtl_ass_preserves_ltr_phone_number(self):
    line = r"{\an5\pos(540,1704)}تحب استشارة؟ كلّم محمد: 55 39 03 51"
    out = carousel._rtl_ass(line)
    self.assertTrue(out.startswith(r"{\an5\pos(540,1704)}" + "\u202b"))
    self.assertIn("\u202a55 39 03 51\u202c", out)
    self.assertTrue(out.endswith("\u202c"))

  def test_wrap_arabic_keeps_tatweel_prefix_glued(self):
    txt = "الأولى: تعملّي schéma واضح وتسمّي كل disjoncteur في الـ tableau متاعك"
    wrapped = carousel._wrap_arabic_lines(txt, max_chars=26, max_lines=3)
    # Never leave a dangling `الـ` at the end of a line
    for ln in wrapped.split("\n"):
      self.assertFalse(ln.rstrip().endswith("الـ"), f"Dangling prefix in line: {ln!r}")
    self.assertIn("الـ tableau", wrapped)

  def test_select_slides_default_4_preserves_all_3_points(self):
    script = json.loads(REAL_SCRIPT_DARK.read_text(encoding="utf-8"))
    slides = carousel.select_slides(script, count=4, include_outro=False)
    self.assertEqual(len(slides), 4)
    self.assertEqual([s["kind"] for s in slides], ["cover", "point", "point", "point"])
    self.assertTrue(slides[0]["scene"].get("hook"))
    titles = [s["scene"].get("title", "") for s in slides[1:]]
    self.assertTrue(titles[0].startswith("الأولى"))
    self.assertTrue(titles[1].startswith("الثانية"))
    self.assertTrue(titles[2].startswith("الثالثة"))

  def test_select_slides_include_outro_5(self):
    script = json.loads(REAL_SCRIPT_DARK.read_text(encoding="utf-8"))
    slides = carousel.select_slides(script, count=5, include_outro=True)
    self.assertEqual(len(slides), 5)
    self.assertEqual([s["kind"] for s in slides], ["cover", "point", "point", "point", "outro"])
    self.assertIsNone(slides[-1]["scene"])

  def test_select_slides_no_hook_and_clamping(self):
    script = {
        "name": "mini",
        "topic": "موضوع تجريبي",
        "scenes": [
            {"title": "مقدمة", "voice": "مرحبا", "anim": []},
            {"title": "الأولى: نقطة", "voice": "شرح أول", "anim": []},
        ],
    }
    slides_min = carousel.select_slides(script, count=1, include_outro=False)
    self.assertEqual(len(slides_min), 2)
    self.assertEqual(slides_min[0]["kind"], "cover")
    self.assertEqual(slides_min[1]["kind"], "point")

    # Requesting more slides than scenes appends photo outro automatically
    slides_more = carousel.select_slides(script, count=3, include_outro=False)
    self.assertEqual(len(slides_more), 3)
    self.assertEqual(slides_more[-1]["kind"], "outro")


class TestCarouselEndToEnd(unittest.TestCase):
  def _assert_valid_carousel(self, res, expected_count, expected_style):
    self.assertEqual(res["style"], expected_style)
    self.assertEqual(res["count"], expected_count)
    self.assertEqual(len(res["slides"]), expected_count)
    self.assertTrue(res["preview"].exists(), "frames_preview.png missing")
    self.assertTrue(res["manifest"].exists(), "manifest.json missing")

    for i, sp in enumerate(res["slides"], 1):
      self.assertEqual(sp.name, f"slide_{i:02d}.jpg")
      self.assertTrue(sp.exists(), f"{sp} missing")
      with Image.open(sp) as im:
        self.assertEqual(im.format, "JPEG", f"{sp.name} must be JPEG for TikTok Photo Mode")
        self.assertEqual(im.size, (1080, 1920))
        self.assertEqual(im.mode, "RGB")

    manifest = json.loads(res["manifest"].read_text(encoding="utf-8"))
    self.assertEqual(manifest["style"], expected_style)
    self.assertEqual(manifest["count"], expected_count)
    self.assertEqual(manifest["preview"], "frames_preview.png")
    self.assertEqual(len(manifest["slides"]), expected_count)
    for entry in manifest["slides"]:
      self.assertEqual(entry["width"], 1080)
      self.assertEqual(entry["height"], 1920)
      self.assertGreater(entry["bytes"], 5000)

  def test_build_carousel_dark_3b1b_and_stale_cleanup(self):
    with tempfile.TemporaryDirectory(prefix="test_carousel_3b1b_") as td:
      out_dir = Path(td)
      # Pre-create a stale slide_05.jpg to verify cleanup when count=4
      stale = out_dir / "slide_05.jpg"
      stale.write_bytes(b"stale")
      res = carousel.build_carousel(
          REAL_SCRIPT_DARK, style="3b1b", count=4, include_outro=False, out_dir=out_dir
      )
      self._assert_valid_carousel(res, 4, "3b1b")
      self.assertFalse(stale.exists(), "Stale slide_05.jpg should be removed")

  def test_build_carousel_light_swiss_poster(self):
    with tempfile.TemporaryDirectory(prefix="test_carousel_swiss_") as td:
      res = carousel.build_carousel(
          REAL_SCRIPT_LIGHT, style="swiss-motion", count=4, include_outro=False, out_dir=Path(td)
      )
      self._assert_valid_carousel(res, 4, "swiss-poster")

  def test_build_carousel_with_photo_outro(self):
    with tempfile.TemporaryDirectory(prefix="test_carousel_outro_") as td:
      res = carousel.build_carousel(
          REAL_SCRIPT_DARK, style="blueprint", count=5, include_outro=True, out_dir=Path(td)
      )
      self._assert_valid_carousel(res, 5, "blueprint-schematic")
      manifest = json.loads(res["manifest"].read_text(encoding="utf-8"))
      self.assertEqual(manifest["slides"][-1]["kind"], "outro")


  def test_build_carousel_prefers_screen_over_voice_and_swipe_right(self):
    script = {
        "name": "screen_pref",
        "topic": "موضوع تجريبي",
        "scenes": [
            {"hook": True, "hook_text": "صبّت الشتاء وقصّ الضو؟", "voice": "صبّت الشتاء", "anim": []},
            {
                "title": "الأولى: الـ différentiel",
                "voice": "الديفرنسيال يقصّ باش يحميك",
                "screen": "الـ différentiel يقصّ باش يحميك",
                "anim": [],
            },
        ],
    }
    with tempfile.TemporaryDirectory(prefix="test_carousel_screen_") as td:
      sp = Path(td) / "script.json"
      sp.write_text(json.dumps(script, ensure_ascii=False), encoding="utf-8")
      res = carousel.build_carousel(sp, style="3b1b", count=2, include_outro=False, out_dir=Path(td) / "out")
      self._assert_valid_carousel(res, 2, "3b1b")
      manifest = json.loads(res["manifest"].read_text(encoding="utf-8"))
      self.assertEqual(manifest["swipe_cta"], "اسحب لليمين")
      self.assertEqual(manifest["slides"][1]["text"], "الـ différentiel يقصّ باش يحميك")


  def test_build_carousel_with_scene_photo_and_photo_dir(self):
    with tempfile.TemporaryDirectory(prefix="test_carousel_photo_") as td:
      root_d = Path(td)
      photos_d = root_d / "photos"
      photos_d.mkdir()
      # Distinct synthetic RGB test photos (teal center for slide 1, warm amber for slide 2)
      Image.new("RGB", (1200, 1600), (42, 168, 152)).save(photos_d / "tv_mess.jpg", "JPEG")
      Image.new("RGB", (1600, 1200), (218, 134, 54)).save(photos_d / "slide_02.png", "PNG")

      script = {
          "name": "photo_demo",
          "topic": "حيط التلفزة في الصالون",
          "scenes": [
              {
                  "hook": True,
                  "hook_text": "خيوط التلفزة مشربكة؟",
                  "voice": "خيوط التلفزة مشربكة؟",
                  "photo": "photos/tv_mess.jpg",
                  "anim": [],
              },
              {
                  "title": "الأولى: مجرى مخبّي للـ HDMI",
                  "screen": "خلّي مجرى عريض مخبّي داخل الحيط لخيوط الـ HDMI والـ fibre.",
                  "voice": "خلّي مجرى عريض مخبّي داخل الحيط.",
                  "anim": [],
              },
          ],
      }
      sp = root_d / "script.json"
      sp.write_text(json.dumps(script, ensure_ascii=False), encoding="utf-8")

      # Test scene['photo'] on Slide 1 + photo_dir fallback on Slide 2 (even on a light style!)
      res = carousel.build_carousel(
          sp, style="storybook-isometric", count=2, include_outro=False,
          out_dir=root_d / "out", photo_dir=photos_d,
      )
      self._assert_valid_carousel(res, 2, "storybook-isometric")
      manifest = json.loads(res["manifest"].read_text(encoding="utf-8"))
      self.assertEqual(manifest["slides"][0]["photo"], "tv_mess.jpg")
      self.assertEqual(manifest["slides"][1]["photo"], "slide_02.png")

      # Verify middle hero band (y=800, x=540) stays crisp & unobstructed (matches source photo hue)
      with Image.open(res["slides"][0]) as im0:
        r, g, b = im0.getpixel((540, 800))
        self.assertGreater(g, r + 60, f"Center hero band should stay unobstructed teal, got {(r, g, b)}")
      with Image.open(res["slides"][1]) as im1:
        r, g, b = im1.getpixel((540, 800))
        self.assertGreater(r, b + 80, f"Center hero band should stay unobstructed amber, got {(r, g, b)}")

      # Also verify cover_styles.render_cover(..., photo_path=...) works cleanly
      cov = cover_styles.render_cover(
          "خيوط التلفزة مشربكة؟",
          "حيط التلفزة في الصالون",
          "photo-overlay",
          root_d / "custom_cover.jpg",
          photo_path=photos_d / "tv_mess.jpg",
      )
      with Image.open(cov) as cim:
        self.assertEqual(cim.format, "JPEG")
        self.assertEqual(cim.size, (1080, 1920))
        self.assertEqual(cim.mode, "RGB")


class TestCoverStyles(unittest.TestCase):
  def test_aliases_and_all_4_cover_styles(self):
    self.assertEqual(cover_styles.resolve_cover_style("meme"), "bold-meme")
    self.assertEqual(cover_styles.resolve_cover_style("chalkboard"), "chalk-cafe")
    self.assertEqual(cover_styles.resolve_cover_style("pastel"), "soft-pastel-card")
    self.assertEqual(cover_styles.resolve_cover_style("magazine"), "photo-overlay")

    with tempfile.TemporaryDirectory(prefix="test_covers_") as td:
      out_dir = Path(td)
      paths = []
      for st in cover_styles.COVER_STYLES:
        p = cover_styles.render_cover(
            "صبّت الشتاء وقصّ الضو؟",
            "علاش الضو يقصّ وقت تصبّ الشتاء؟",
            st,
            out_dir / f"{st}.jpg",
        )
        self.assertTrue(p.exists())
        with Image.open(p) as im:
          self.assertEqual(im.format, "JPEG")
          self.assertEqual(im.size, (1080, 1920))
          self.assertEqual(im.mode, "RGB")
        paths.append(p)
      gal = cover_styles.stitch_gallery(paths, list(cover_styles.COVER_STYLES), out_dir / "gallery.png")
      self.assertTrue(gal.exists())
      with Image.open(gal) as gim:
        self.assertEqual(gim.format, "PNG")
        self.assertGreater(gim.width, 1000)

  def test_full_4_slide_carousels_in_all_4_preferred_styles(self):
    script_p = ROOT / "videos" / "2026-12-15" / "chta_ytayyah_dhaw" / "script.json"
    for st in cover_styles.COVER_STYLES:
      with tempfile.TemporaryDirectory(prefix=f"test_pref_{st}_") as td:
        res = carousel.build_carousel(script_p, style=st, count=4, include_outro=False, out_dir=Path(td))
        self.assertEqual(res["style"], st)
        self.assertEqual(res["count"], 4)
        self.assertEqual(len(res["slides"]), 4)
        self.assertTrue(res["preview"].exists())
        self.assertTrue(res["manifest"].exists())
        for sp in res["slides"]:
          with Image.open(sp) as im:
            self.assertEqual(im.format, "JPEG")
            self.assertEqual(im.size, (1080, 1920))
            self.assertEqual(im.mode, "RGB")
        if st == "photo-overlay":
          manifest = json.loads(res["manifest"].read_text(encoding="utf-8"))
          # Fallback photo (assets/outro_bg.jpg) used when script has no photos/ dir
          self.assertTrue(all(sl.get("photo") for sl in manifest["slides"]))


if __name__ == "__main__":
  unittest.main()

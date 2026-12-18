#!/usr/bin/env python3
"""Unit tests for frames output format, config/env overrides, and TikTok Video + Photo Mode draft push."""

import argparse
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
  sys.path.insert(0, str(ROOT))

import shorts  # noqa: E402


def _make_sample_script(folder: Path, name="demo_short", style=None):
  data = {
      "name": name,
      "topic": "الستاغ و الـ frigo",
      "caption": "الستاغ قصّت و رجعت؟ احمي الـ frigo متاعك ⚡\n\nتحب استشارة محترفة؟ كلّم محمد على 55 39 03 51 ولا ابعثلنا في الإنبوكس.",
      "hashtags": ["#كهرباء", "#تونس"],
      "scenes": [
          {"hook": True, "hook_style": "pattern_interrupt",
           "hook_text": "الستاغ قصّت… والـ frigo؟",
           "voice": "الضو رجع و الفريجيدار ما رجعش!"},
          {"title": "الأولى: حماية الـ frigo",
           "screen": "حطّ relais de tension باش الـ frigo يستنّى شوية قبل ما يرجع.",
           "voice": "حطّ رولي دو تونسيون باش الفريجيدار يستنّى شوية قبل ما يرجع."},
      ],
  }
  if style:
    data["style"] = style
  sp = folder / "script.json"
  sp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
  return sp


class TestTikTokPipeline(unittest.TestCase):
  def setUp(self):
    self.tmp = Path(tempfile.mkdtemp(prefix="test_tt_pipe_"))

  def tearDown(self):
    shutil.rmtree(self.tmp, ignore_errors=True)

  def test_config_example_has_frames_and_tiktok_fields(self):
    ex = json.loads((ROOT / "config.example.json").read_text(encoding="utf-8"))
    self.assertEqual(ex["output_format"], "video")
    self.assertEqual(ex["frames"]["count"], 4)
    self.assertFalse(ex["frames"]["include_outro"])
    self.assertEqual(ex["frames"]["quality"], 92)
    self.assertEqual(ex["frames"]["swipe_cta"], "اسحب لليمين")
    tk = ex["tiktok"]
    self.assertFalse(tk["auto_push"])
    self.assertEqual(tk["mode"], "inbox")
    self.assertEqual(tk["media_type"], "auto")
    self.assertEqual(tk["scopes"], ["user.info.basic", "video.upload", "video.publish"])
    self.assertEqual(tk["client_key"], "")
    self.assertEqual(tk["client_secret"], "")
    self.assertEqual(tk["refresh_token"], "")
    self.assertEqual(tk["access_token"], "")
    self.assertEqual(tk["photo_base_url"], "")
    self.assertEqual(tk["photo_upload_cmd"], "")
    self.assertEqual(tk["photo_cover_index"], 0)
    self.assertTrue(tk["auto_add_music"])

  def test_load_config_env_overrides(self):
    env_patch = {
        "OUTPUT_FORMAT": "frames",
        "TIKTOK_AUTO_PUSH": "true",
        "TIKTOK_MODE": "inbox",
        "TIKTOK_MEDIA_TYPE": "photos",
        "TIKTOK_SCOPES": "user.info.basic,video.upload",
        "TIKTOK_PHOTO_BASE_URL": "https://cdn.example.tn/shorts",
        "TIKTOK_PHOTO_UPLOAD_CMD": "echo upload {dir} {stem}",
        "TIKTOK_PHOTO_COVER_INDEX": "1",
        "TIKTOK_AUTO_ADD_MUSIC": "false",
    }
    with mock.patch.dict(os.environ, env_patch, clear=False):
      cfg = shorts.load_config(required=False)
    self.assertEqual(cfg["output_format"], "frames")
    tk = cfg["tiktok"]
    self.assertTrue(tk["auto_push"])
    self.assertEqual(tk["mode"], "inbox")
    self.assertEqual(tk["media_type"], "photos")
    self.assertEqual(tk["scopes"], ["user.info.basic", "video.upload"])
    self.assertEqual(tk["photo_base_url"], "https://cdn.example.tn/shorts")
    self.assertEqual(tk["photo_upload_cmd"], "echo upload {dir} {stem}")
    self.assertEqual(tk["photo_cover_index"], 1)
    self.assertFalse(tk["auto_add_music"])

  def test_tiktok_auth_uses_configured_scopes(self):
    fake_cfg = {
        "tiktok": {
            **shorts._default_tiktok_cfg(),
            "client_key": "ck_dummy",
            "client_secret": "cs_dummy",
            "redirect_uri": "https://example.tn/cb",
            "scopes": ["user.info.basic", "video.upload"],
        }
    }
    buf = io.StringIO()
    with mock.patch.object(shorts, "load_config", return_value=fake_cfg), redirect_stdout(buf):
      shorts.cmd_tiktok_auth(argparse.Namespace(code=None, scopes=None))
    out = buf.getvalue()
    self.assertIn("https://www.tiktok.com/v2/auth/authorize/?", out)
    self.assertIn("scope=user.info.basic%2Cvideo.upload", out)
    self.assertNotIn("video.publish&", out)
    self.assertIn("video.upload", out)

  def test_tiktok_video_dry_run_uses_styled_mp4(self):
    vdir = self.tmp / "vid_styled"
    vdir.mkdir()
    sp = _make_sample_script(vdir, name="my_topic", style="swiss-poster")
    mp4 = vdir / "my_topic_swiss-poster.mp4"
    mp4.write_bytes(b"\x00" * 4096)

    fake_cfg = {
        "language": "derja",
        "output_format": "video",
        "tiktok": {**shorts._default_tiktok_cfg(), "mode": "inbox"},
    }
    buf = io.StringIO()
    with mock.patch.object(shorts, "load_config", return_value=fake_cfg), \
         mock.patch.object(shorts, "tiktok_token", side_effect=AssertionError("no token in dry-run")), \
         mock.patch.object(shorts, "http", side_effect=AssertionError("no network in dry-run")), \
         redirect_stdout(buf):
      shorts.cmd_tiktok(argparse.Namespace(
          script=str(sp), media="auto", style=None, mode=None,
          privacy=None, dry_run=True, force=False,
      ))
    out = buf.getvalue()
    self.assertIn("[DRY-RUN] TikTok Video Mode (inbox)", out)
    self.assertIn("POST https://open.tiktokapis.com/v2/post/publish/inbox/video/init/", out)
    self.assertIn("my_topic_swiss-poster.mp4", out)
    self.assertIn('"source": "FILE_UPLOAD"', out)
    self.assertFalse((vdir / "tiktok.json").exists())

  def test_tiktok_photos_missing_base_url_error(self):
    vdir = self.tmp / "vid_no_url"
    vdir.mkdir()
    sp = _make_sample_script(vdir, name="car_topic")
    fdir = vdir / "frames"
    fdir.mkdir()
    for i in range(1, 5):
      (fdir / f"slide_{i:02d}.jpg").write_bytes(b"\xff\xd8\xff\xd9")

    fake_cfg = {
        "language": "derja",
        "output_format": "frames",
        "tiktok": {**shorts._default_tiktok_cfg(), "photo_base_url": ""},
    }
    with mock.patch.object(shorts, "load_config", return_value=fake_cfg):
      with self.assertRaises(SystemExit) as ctx:
        shorts.cmd_tiktok(argparse.Namespace(
            script=str(sp), media="photos", style="3b1b", mode="inbox",
            privacy=None, dry_run=True, force=False,
        ))
    msg = str(ctx.exception)
    self.assertIn("PULL_FROM_URL", msg)
    self.assertIn("photo_base_url", msg)

  def test_tiktok_photos_rejects_png_only(self):
    vdir = self.tmp / "vid_png"
    vdir.mkdir()
    sp = _make_sample_script(vdir, name="png_topic")
    fdir = vdir / "frames"
    fdir.mkdir()
    for i in range(1, 5):
      (fdir / f"slide_{i:02d}.png").write_bytes(b"\x89PNG")

    fake_cfg = {
        "language": "derja",
        "output_format": "frames",
        "tiktok": {**shorts._default_tiktok_cfg(), "photo_base_url": "https://cdn.example.tn/shorts"},
    }
    with mock.patch.object(shorts, "load_config", return_value=fake_cfg):
      with self.assertRaises(SystemExit) as ctx:
        shorts.cmd_tiktok(argparse.Namespace(
            script=str(sp), media="photos", style="3b1b", mode="inbox",
            privacy=None, dry_run=True, force=False,
        ))
    self.assertIn("JPEG", str(ctx.exception))

  def test_tiktok_photos_dry_run_draft_payload(self):
    vdir = self.tmp / "vid_photos"
    vdir.mkdir()
    sp = _make_sample_script(vdir, name="steg_carousel", style="blueprint-schematic")
    fdir = vdir / "frames" / "blueprint-schematic"
    fdir.mkdir(parents=True)
    for i in range(1, 5):
      (fdir / f"slide_{i:02d}.jpg").write_bytes(b"\xff\xd8\xff\xd9")

    fake_cfg = {
        "language": "derja",
        "output_format": "frames",
        "tiktok": {
            **shorts._default_tiktok_cfg(),
            "mode": "inbox",
            "photo_base_url": "https://media.example.tn/shorts",
            "photo_upload_cmd": "rclone copy {dir} r2:bucket/{stem}",
            "photo_cover_index": 0,
            "auto_add_music": True,
        },
    }
    buf = io.StringIO()
    with mock.patch.object(shorts, "load_config", return_value=fake_cfg), \
         mock.patch.object(shorts, "tiktok_token", side_effect=AssertionError("no token in dry-run")), \
         mock.patch.object(shorts, "http", side_effect=AssertionError("no network in dry-run")), \
         redirect_stdout(buf):
      shorts.cmd_tiktok(argparse.Namespace(
          script=str(sp), media="auto", style=None, mode=None,
          privacy=None, dry_run=True, force=False,
      ))
    out = buf.getvalue()
    self.assertIn("POST https://open.tiktokapis.com/v2/post/publish/content/init/", out)
    self.assertIn('"post_mode": "MEDIA_UPLOAD"', out)
    self.assertIn('"media_type": "PHOTO"', out)
    self.assertIn('"source": "PULL_FROM_URL"', out)
    self.assertIn("https://media.example.tn/shorts/steg_carousel_blueprint-schematic/slide_01.jpg", out)
    self.assertIn("https://media.example.tn/shorts/steg_carousel_blueprint-schematic/slide_04.jpg", out)
    self.assertIn("rclone copy", out)
    self.assertFalse((vdir / "tiktok_photos.json").exists())

  def test_tiktok_photos_mocked_push_writes_separate_state_file(self):
    vdir = self.tmp / "vid_push"
    vdir.mkdir()
    sp = _make_sample_script(vdir, name="push_test")
    fdir = vdir / "frames"
    fdir.mkdir()
    for i in range(1, 5):
      (fdir / f"slide_{i:02d}.jpg").write_bytes(b"\xff\xd8\xff\xd9")

    fake_cfg = {
        "language": "derja",
        "output_format": "frames",
        "tiktok": {
            **shorts._default_tiktok_cfg(),
            "mode": "inbox",
            "photo_base_url": "https://media.example.tn/shorts",
        },
    }
    api_calls = []

    def fake_tt_json(method, path, token, body=None):
      api_calls.append((method, path, body))
      if path == "/post/publish/content/init/":
        return {"publish_id": "p_pub_123"}
      if path == "/post/publish/status/fetch/":
        return {"status": "SEND_TO_USER_INBOX"}
      raise AssertionError(f"unexpected path {path}")

    with mock.patch.object(shorts, "load_config", return_value=fake_cfg), \
         mock.patch.object(shorts, "tiktok_token", return_value="tok_dummy"), \
         mock.patch.object(shorts, "_tt_json", side_effect=fake_tt_json):
      shorts.cmd_tiktok(argparse.Namespace(
          script=str(sp), media="photos", style="3b1b", mode="inbox",
          privacy=None, dry_run=False, force=False,
      ))
      # Second call without --force must skip without calling API again
      shorts.cmd_tiktok(argparse.Namespace(
          script=str(sp), media="photos", style="3b1b", mode="inbox",
          privacy=None, dry_run=False, force=False,
      ))

    self.assertEqual(len(api_calls), 2)
    self.assertEqual(api_calls[0][1], "/post/publish/content/init/")
    self.assertEqual(api_calls[0][2]["post_mode"], "MEDIA_UPLOAD")
    self.assertEqual(api_calls[0][2]["media_type"], "PHOTO")
    state = json.loads((vdir / "tiktok_photos.json").read_text(encoding="utf-8"))
    self.assertEqual(state["publish_id"], "p_pub_123")
    self.assertEqual(state["status"], "SEND_TO_USER_INBOX")
    self.assertFalse((vdir / "tiktok.json").exists())

  def test_make_frames_skips_tts_and_triggers_draft_push(self):
    vdir = self.tmp / "vid_make_frames"
    vdir.mkdir()
    out_dir = self.tmp / "out"
    sp = _make_sample_script(vdir, name="make_frames_demo")

    def fake_build_carousel(script_path, style="bold-meme", count=4, include_outro=False,
                            quality=92, swipe_cta="اسحب لليمين", cfg=None, out_dir=None, photo_dir=None):
      d = Path(script_path).parent / ("frames" if style == "3b1b" else f"frames/{style}")
      d.mkdir(parents=True, exist_ok=True)
      slides = []
      for i in range(1, count + 1):
        p = d / f"slide_{i:02d}.jpg"
        p.write_bytes(b"\xff\xd8\xff\xd9")
        slides.append(p)
      prev = d / "frames_preview.png"
      prev.write_bytes(b"\x89PNG")
      man = d / "manifest.json"
      man.write_text("{}", encoding="utf-8")
      return {"slides": slides, "preview": prev, "manifest": man, "dir": d, "style": style, "count": count}

    fake_carousel = mock.MagicMock()
    fake_carousel.build_carousel.side_effect = fake_build_carousel

    fake_cfg = {
        "language": "derja",
        "output_format": "video",
        "frames": shorts._default_frames_cfg(),
        "tiktok": {**shorts._default_tiktok_cfg(), "auto_push": True, "mode": "inbox"},
    }
    pushed = []

    with mock.patch.object(shorts, "load_config", return_value=fake_cfg), \
         mock.patch.object(shorts, "_carousel_module", return_value=fake_carousel), \
         mock.patch.object(shorts, "cmd_animate", side_effect=AssertionError("animate must be skipped")), \
         mock.patch.object(shorts, "cmd_voice", side_effect=AssertionError("TTS must be skipped")), \
         mock.patch.object(shorts, "cmd_build", side_effect=AssertionError("video build must be skipped")), \
         mock.patch.object(shorts, "cmd_tiktok", side_effect=lambda a: pushed.append(a)):
      shorts.cmd_make(argparse.Namespace(
          script=str(sp), format="frames", style=None, slides=4, include_outro=False,
          out=str(out_dir), skip_derja=False, fake=False, force=False, tts=None,
          tiktok=False, no_tiktok=False, tiktok_dry_run=False,
      ))
      # With --no-tiktok, auto_push must NOT trigger
      shorts.cmd_make(argparse.Namespace(
          script=str(sp), format="frames", style=None, slides=4, include_outro=False,
          out=str(out_dir), skip_derja=False, fake=False, force=False, tts=None,
          tiktok=False, no_tiktok=True, tiktok_dry_run=False,
      ))

    self.assertEqual(len(pushed), 1)
    self.assertEqual(pushed[0].media, "photos")
    self.assertEqual(pushed[0].mode, "inbox")
    self.assertFalse(pushed[0].force)
    exported = sorted(p.name for p in (out_dir / "make_frames_demo_bold-meme_frames").glob("slide_*.jpg"))
    self.assertEqual(exported, ["slide_01.jpg", "slide_02.jpg", "slide_03.jpg", "slide_04.jpg"])
    self.assertTrue((out_dir / "make_frames_demo_bold-meme_frames" / "frames_preview.png").exists())

  def test_frames_preferred_styles_default_and_photo_dir_autodetect(self):
    cfg = {"frames": shorts._default_frames_cfg()}
    # Default frames style when none set -> bold-meme
    self.assertEqual(shorts.resolve_frames_style(cfg, {}, None), "bold-meme")
    for st in ("bold-meme", "chalk-cafe", "soft-pastel-card", "photo-overlay", "3b1b", "swiss-poster"):
      self.assertEqual(shorts.resolve_frames_style(cfg, {"style": st}, None), st)

    # Auto-pass photo_dir=<vdir>/photos when folder exists
    vdir = self.tmp / "vid_with_photos"
    vdir.mkdir()
    pdir = vdir / "photos"
    pdir.mkdir()
    (pdir / "slide_01.jpg").write_bytes(b"\xff\xd8\xff\xd9")
    sp = _make_sample_script(vdir, name="photo_demo", style="photo-overlay")

    captured = {}
    def fake_bc(script_path, style="bold-meme", count=4, include_outro=False,
                quality=92, swipe_cta="اسحب لليمين", cfg=None, out_dir=None, photo_dir=None):
      captured["style"] = style
      captured["photo_dir"] = photo_dir
      d = Path(script_path).parent / "frames" / style
      d.mkdir(parents=True, exist_ok=True)
      slides = []
      for i in range(1, count + 1):
        p = d / f"slide_{i:02d}.jpg"
        p.write_bytes(b"\xff\xd8\xff\xd9")
        slides.append(p)
      return {"slides": slides, "preview": d / "frames_preview.png", "manifest": d / "manifest.json",
              "dir": d, "style": style, "count": count}

    fake_carousel = mock.MagicMock()
    fake_carousel.build_carousel = fake_bc
    with mock.patch.object(shorts, "load_config", return_value={"language": "derja", "frames": shorts._default_frames_cfg()}), \
         mock.patch.object(shorts, "_carousel_module", return_value=fake_carousel):
      shorts.cmd_frames(argparse.Namespace(
          script=str(sp), style=None, slides=4, include_outro=False,
          photo_dir=None, out=None, skip_derja=True,
      ))
    self.assertEqual(captured["style"], "photo-overlay")
    self.assertEqual(Path(captured["photo_dir"]).resolve(), pdir.resolve())

    # TikTok photo dry-run also resolves preferred carousel styles cleanly
    buf = io.StringIO()
    fake_cfg = {
        "language": "derja",
        "output_format": "frames",
        "frames": shorts._default_frames_cfg(),
        "tiktok": {**shorts._default_tiktok_cfg(), "photo_base_url": "https://cdn.example.tn/shorts"},
    }
    with mock.patch.object(shorts, "load_config", return_value=fake_cfg), redirect_stdout(buf):
      shorts.cmd_tiktok(argparse.Namespace(
          script=str(sp), media="auto", style=None, mode="inbox",
          privacy=None, dry_run=True, force=False,
      ))
    self.assertIn("photo_demo_photo-overlay/slide_01.jpg", buf.getvalue())

  def test_shell_scripts_and_cli_help(self):
    for sh in ("run_all.sh", "inspire_flow.sh"):
      r = subprocess.run(["bash", "-n", str(ROOT / sh)], capture_output=True, text=True)
      self.assertEqual(r.returncode, 0, f"bash -n {sh} failed: {r.stderr}")
    for sub, flags in [
        (["frames", "--help"], ["--style", "--slides", "--include-outro", "--out", "--skip-derja"]),
        (["make", "--help"], ["--format", "--slides", "--include-outro", "--tiktok", "--no-tiktok"]),
        (["batch", "--help"], ["--format", "--slides", "--include-outro", "--tiktok", "--no-tiktok"]),
        (["tiktok", "--help"], ["--media", "--style", "--mode", "--privacy", "--dry-run", "--force"]),
        (["tiktok-auth", "--help"], ["--code", "--scopes"]),
    ]:
      r = subprocess.run([sys.executable, str(ROOT / "shorts.py"), *sub],
                         capture_output=True, text=True, check=True)
      for fl in flags:
        self.assertIn(fl, r.stdout, f"missing {fl} in {sub}")


if __name__ == "__main__":
  unittest.main()

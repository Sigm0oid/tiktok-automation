#!/usr/bin/env python3
"""Unit tests for tools/derja_lexicon.json, tools/derja_check.py, and tools/hooks.py."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
  sys.path.insert(0, str(ROOT))

from tools import derja_check as dc  # noqa: E402
from tools import hooks  # noqa: E402


SCREEN_CLEAN_HOOKS = [
    ("ghaltat_bannaya", "البنّاي ولّى électricien؟!", "البنّاي ولّى إلكتريسيان؟ يا ستّار!"),
    ("kifech_tekhtar_electricien", "électricien ولا مغامر؟", "قبل ما تعطيه المفتاح، اسألو هالسؤال."),
    ("prises_jardin_exterieur", "prise في الجنينة؟ تي لا!", "الما و الضو؟ هاذوما ما يتلاقاوش!"),
    ("parafoudre_surtension", "الرعد ما يستأذنش!", "الرعد يضرب، و التلفزة تمشي معاه."),
    ("coupure_steg_frigo", "الستاغ قصّت… و frigo؟", "الضو رجع… و الفريجيدار ما رجعش!"),
    ("eclairage_led_maison", "الـ W موش هو الضو!", "تشري الليد بالواط؟ غلطت يا خويا."),
    ("renovation_dar_qdima", "دار جديدة، خيوط جدّك!", "الدار جديدة، و الخيوط من وقت جدّك!"),
    ("chauffe_eau_securite", "سخّان بمسمار؟ لا لا!", "السخّان ثقيل، ما تعلّقوش بمسمار!"),
    ("panneaux_solaires_steg", "panneaux وحدهم ما يكفيوش", "قبل البانوات، احسب الفاتورة يا بطل."),
    ("portail_interphone_gaine", "تحفر توّا و تكسّر غدوة؟", "تحفر توّا، و تكسّر غدوة؟ عدّي الخيوط!"),
]


class TestDerjaCheck(unittest.TestCase):
  def test_steg_detection_and_autofix(self):
    cases = [
        ("ضو الـ STEG قص", "ضو الستاغ قص"),
        ("فاتورة الـ STEG غالية", "فاتورة الستاغ غالية"),
        ("متاع الـ STEG", "متاع الستاغ"),
        ("قصّان STEG يضر", "قصّان الستاغ يضر"),
        ("مشكل مع S.T.E.G في الدار", "مشكل مع الستاغ في الدار"),
        ("والـ STEG قصّت الضو", "والستاغ قصّت الضو"),
        ("بالـ STEG و للـ STEG", "بالستاغ و للستاغ"),
        ("لِلـ STEG في الدار", "للستاغ في الدار"),
        ("بِالـ STEG و وَالـ STEG", "بالستاغ و والستاغ"),
        ("لِلـ الستاغ و الـ الستاغ", "للستاغ و الستاغ"),
        ("الالستاغ قصّت", "الستاغ قصّت"),
        ("فاتورة ستيغ غالية", "فاتورة الستاغ غالية"),
        ("الستيغ قصّت الضو", "الستاغ قصّت الضو"),
        ("شركة إس تي إي جي", "شركة الستاغ"),
        ("فاتورة س ت ا غ", "فاتورة الستاغ"),
    ]
    for src, expected in cases:
      issues = []
      dc.check_text_fields(src, "test", issues)
      self.assertTrue(any(i["code"] == "steg_spelling" for i in issues), f"Missed STEG in: {src}")
      fixed, changes = dc.fix_text(src)
      self.assertEqual(fixed, expected, f"Bad STEG fix for {src!r}: got {fixed!r}")
      self.assertNotIn("الـ الستاغ", fixed)
      self.assertNotIn("الالستاغ", fixed)
      self.assertTrue(len(changes) >= 1)
      after = []
      dc.check_text_fields(fixed, "test", after)
      self.assertEqual(after, [], f"Issues remain after STEG fix of {src!r}: {after}")

  def test_steg_in_anim_untouched(self):
    script = {
        "name": "steg_anim_ok",
        "topic": "حماية الـ frigo وقت قصّان ضو الـ STEG",
        "caption": "ضو الـ STEG قص.",
        "scenes": [
            {
                "title": "ضو الستاغ",
                "voice": "ضو الستاغ قص و الفريجيدار سلم.",
                "anim": [
                    {"type": "text", "s": "STEG", "x": 300, "y": 600},
                    {"type": "text", "s": "CONSO STEG", "x": 540, "y": 800},
                ],
            }
        ],
    }
    fixed, changes = dc.fix_script(script)
    self.assertEqual(fixed["topic"], "حماية الـ frigo وقت قصّان ضو الستاغ")
    self.assertEqual(fixed["caption"], "ضو الستاغ قص.")
    self.assertEqual(fixed["scenes"][0]["anim"][0]["s"], "STEG")
    self.assertEqual(fixed["scenes"][0]["anim"][1]["s"], "CONSO STEG")
    self.assertEqual(dc.check_script(fixed), [])

  def test_msa_rules_and_autofix(self):
    cases = [
        ("راقب الخيوط قبل تسكير الحيوط", "ثبّت الخيوط قبل تسكير الحيوط"),
        ("اسأل الإلكتريسيان قبل ما تبدا", "اسألو الإلكتريسيان قبل ما تبدا"),
        ("الماء والضو خطر كبير", "الماء والضو خطير برشا"),
        ("ضربة رعد تحرق أجهزتك", "ضربة رعد تحرق الماكينات متاعك"),
        ("دارك القديمة تنجّم تكون خطيرة", "دارك القديمة تنجّم تولّي خطيرة"),
        ("يجب معرفة لماذا الآن يوجد خطر جدا", "لازم معرفة علاش توّا فمّا خطر برشا"),
        ("ليس هكذا سوف نخدم", "موش هكّا باش نخدم"),
        ("القاطع التفاضلي و القاطع الكهربائي", "الديفرنسيال و الديجونكتور"),
        ("لوحة الكهرباء و المقبس و المكيّف و الثلاجة", "الطابلو و البريز و الكليماتيزور و الفريجيدار"),
        ("مانع الصواعق و التأريض و العدّاد الكهربائي و الألواح الشمسية", "البارافودر و الأرض و الكونتور و البانوات"),
        ("عيّط لـ الكهربائي", "عيّط لـ الإلكتريسيان"),
    ]
    for src, expected in cases:
      issues = []
      dc.check_text_fields(src, "test", issues)
      self.assertTrue(len(issues) >= 1, f"Expected MSA issue in: {src}")
      fixed, _ = dc.fix_text(src)
      self.assertEqual(fixed, expected, f"MSA fix mismatch for {src!r}: got {fixed!r}")

    allowed_voice = [
        "ثبّت قبل تسكير الحيوط يا خويا",
        "اسألو هالسؤال قبل ما تبدا",
        "إسأل الإلكتريسيان مليح",
        "ديجونكتور ديفرنسيال بريز طابلو كليماتيزور السخّان الفريجيدار الليد البانوات الفاز النوتر الأرض إلكتريسيان الستاغ",
    ]
    for ok_txt in allowed_voice:
      issues = []
      dc.check_text_fields(ok_txt, "scene 1 voice", issues, is_screen=False)
      self.assertEqual(issues, [], f"False positive on allowed voice text {ok_txt!r}: {issues}")

  def test_moroccan_and_other_dialects_lint_and_autofix(self):
    moroccan_pairs = [
        ("ماشي", "موش"),
        ("ديال", "متاع"),
        ("كاين", "فمّا"),
        ("بزاف", "برشا"),
        ("دابا", "توّا"),
        ("دبا", "توّا"),
        ("مزيان", "باهي"),
        ("فين", "وين"),
        ("شحال", "قدّاش"),
        ("خاصك", "لازمك"),
        ("هادي", "هذي"),
        ("واش", "زعمة"),
        ("حيت", "خاطر"),
        ("غادي", "باش"),
        ("فاش", "وقتاش"),
        ("زوين", "باهي"),
        ("عافاك", "يعيشك"),
        ("ماكاينش", "ما فمّاش"),
        ("بحال", "كيما"),
        ("بغيتي", "تحب"),
        ("الضالة", "السقف"),
        ("اللياسة", "تسكير الحيوط"),
        ("التلبيس", "تسكير الحيوط"),
        ("تلبيس", "تسكير الحيوط"),
        ("بالتلبيس", "بتسكير الحيوط"),
        ("للتلبيس", "لتسكير الحيوط"),
        ("البغلي", "تسكير الحيوط"),
        ("بغلي", "تسكير الحيوط"),
        ("بالبغلي", "بتسكير الحيوط"),
        ("للبغلي", "لتسكير الحيوط"),
        ("والبغلي", "وتسكير الحيوط"),
        ("السباكة", "البلومبري"),
        ("كيعمل", "يعمل"),
        ("كيكون", "يكون"),
        ("كتصب", "تصب"),
    ]
    for bad, good in moroccan_pairs:
      issues = []
      dc.check_text_fields(bad, "test", issues)
      self.assertTrue(any(i["code"] == "foreign_dialect" for i in issues), f"Missed dialect word: {bad}")
      fixed, _ = dc.fix_text(bad)
      self.assertEqual(fixed, good, f"Bad dialect fix for {bad!r}: got {fixed!r}")

    diac_issues = []
    dc.check_text_fields("مَاشِي دِيَالْ كَايِنْ بِزَّافْ دَابَا مِزْيَانْ فِينْ شْحَالْ خَاصِّكْ هَادِي", "test", diac_issues)
    self.assertEqual(len([i for i in diac_issues if i["code"] == "foreign_dialect"]), 10)

    other_issues = []
    dc.check_text_fields("إزاي كده عشان بتاع عايز دلوقتي مفيش شو ليش هيك كتير منيح بدي هلأ مشان وش أبغى شلون", "test", other_issues)
    self.assertEqual(len([i for i in other_issues if i["code"] == "foreign_dialect"]), 18)

  def test_baghli_and_talbis_banned_and_replaced_by_taskir_el_hiyout(self):
    lex = dc.load_lexicon()
    self.assertNotIn(dc._norm_ar("البغلي"), lex["allowed_tunisian"])
    self.assertNotIn(dc._norm_ar("بغلي"), lex["allowed_tunisian"])

    cases = [
        ("البنّاي بدا البغلي؟ استنّى!", "البنّاي بدا تسكير الحيوط؟ استنّى!"),
        ("قبل البغلي ثبّت الخيوط", "قبل تسكير الحيوط ثبّت الخيوط"),
        ("ثبّت قبل بغلي الحيط", "ثبّت قبل تسكير الحيوط الحيط"),
        ("مخنوقة بالبغلي و والبغلي", "مخنوقة بتسكير الحيوط و وتسكير الحيوط"),
        ("تعدّي الخيوط للبغلي", "تعدّي الخيوط لتسكير الحيوط"),
        ("قبل ما يشيح البَغْلِي", "قبل ما يشيح تسكير الحيوط"),
        ("البنّاي بدا التلبيس؟ استنّى!", "البنّاي بدا تسكير الحيوط؟ استنّى!"),
        ("قبل التلبيس ثبّت الخيوط", "قبل تسكير الحيوط ثبّت الخيوط"),
        ("التكسير قبل تلبيس الحيط", "التكسير قبل تسكير الحيوط الحيط"),
        ("مخنوقة بالتلبيس و والتلبيس", "مخنوقة بتسكير الحيوط و وتسكير الحيوط"),
        ("تعدّي الخيوط للتلبيس", "تعدّي الخيوط لتسكير الحيوط"),
        ("قبل ما يشيح التَّلْبِيسْ", "قبل ما يشيح تسكير الحيوط"),
        ("قبل اللياسة و لياسة الحيط", "قبل تسكير الحيوط و تسكير الحيوط الحيط"),
    ]
    for src, expected in cases:
      for is_screen in (False, True):
        issues = []
        dc.check_text_fields(src, "test", issues, is_screen=is_screen)
        fd = [i for i in issues if i["code"] == "foreign_dialect"]
        self.assertTrue(len(fd) >= 1, f"Missed البغلي/التلبيس in {src!r} (is_screen={is_screen})")
        for it in fd:
          self.assertNotIn("بغلي", it.get("suggestion", ""), f"Suggestion must never contain بغلي: {it}")
          self.assertIn("تسكير الحيوط", it.get("suggestion", ""), f"Expected تسكير الحيوط suggestion: {it}")
          self.assertIn("قبل ما تسكّر الحيط", it.get("message", ""), f"Expected alternative in message: {it}")
      fixed, changes = dc.fix_text(src)
      self.assertEqual(fixed, expected, f"Bad fix for {src!r}: got {fixed!r}")
      self.assertNotIn("بغلي", fixed)
      self.assertTrue(len(changes) >= 1)
      after = []
      dc.check_text_fields(fixed, "test", after, is_screen=True)
      self.assertEqual(after, [], f"Issues remain after fix of {src!r}: {after}")

  def test_forbidden_gaine_rule(self):
    for bad in ("حطّ الغين في الحيط", "لازم غين عريضة", "التكسير والغينات قبل تسكير الحيوط", "عدّي الـ gaine في السقف", "gaines séparées"):
      for is_screen in (False, True):
        issues = []
        dc.check_text_fields(bad, "test", issues, is_screen=is_screen)
        g_errs = [i for i in issues if i["code"] == "forbidden_gaine"]
        self.assertTrue(len(g_errs) >= 1, f"Missed gaine in {bad!r} (is_screen={is_screen})")
        self.assertIn("الخيوط في الحيط", g_errs[0]["message"])

    # Latin GAINE inside anim must stay allowed (anim is never checked)
    script = {
        "name": "gaine_anim_ok",
        "topic": "الخيوط في الحيط قبل تسكير الحيوط",
        "caption": "عدّي الخيوط في الحيط قبل ما تسكّر الحيط.",
        "scenes": [
            {
                "title": "الخيوط في الحيط",
                "voice": "عدّي الخيوط في الحيط قبل ما تسكّر.",
                "screen": "عدّي الخيوط في الحيط قبل ما تسكّر الحيط.",
                "anim": [{"type": "text", "s": "GAINE ICTA", "x": 540, "y": 600}],
            }
        ],
    }
    self.assertEqual(dc.check_script(script), [])

  def test_unclear_tunisian_mdallia_rule(self):
    for bad in ("خيوط التلفزة مدلّية في الصالون؟", "تكره الخيوط المدلّية؟", "خيوط مدلية في الحيط"):
      issues = []
      dc.check_text_fields(bad, "test", issues, is_screen=True)
      u_errs = [i for i in issues if i["code"] == "unclear_tunisian"]
      self.assertEqual(len(u_errs), 1, f"Missed مدلّية in {bad!r}: {issues}")
      self.assertEqual(u_errs[0]["suggestion"], "مشربكة")

  def test_power_cut_verbs_lint_and_autofix(self):
    cases = [
        ("صبّت الشتاء وطاح الضو؟", "صبّت الشتاء وقصّ الضو؟"),
        ("علاش الضو يطيح في الدار؟", "علاش الضو يقصّ في الدار؟"),
        ("الديفرنسيال يطيّح باش يحميك", "الديفرنسيال يقصّ باش يحميك"),
        ("الـ différentiel يطيّح باش يحميك", "الـ différentiel يقصّ باش يحميك"),
        ("إذا الديجونكتور يطيح وقّف السخّان", "إذا الديجونكتور يقصّ وقّف السخّان"),
        ("طيّح الضو في الطابلو", "قصّ الضو في الطابلو"),
    ]
    for src, expected in cases:
      issues = []
      dc.check_text_fields(src, "scene 1 voice", issues, is_screen=False)
      self.assertTrue(any(i["code"] == "power_cut_verb" for i in issues), f"Missed power verb in: {src}")
      fixed, changes = dc.fix_text(src)
      self.assertEqual(fixed, expected, f"Bad power verb fix for {src!r}: got {fixed!r}")
      self.assertTrue(any(c["code"] == "power_cut_verb" for c in changes))
      after = []
      dc.check_text_fields(fixed, "scene 1 voice", after, is_screen=False)
      self.assertEqual(after, [], f"Issues remain after power verb fix of {src!r}: {after}")

    # Non-power context must NOT false-positive
    non_power = []
    dc.check_text_fields("طيّح المسمار في القاع", "test", non_power)
    self.assertEqual(non_power, [])

  def test_screen_fields_flag_arabic_letter_french_but_voice_allows_it(self):
    sample_terms = [
        ("ديجونكتور", "disjoncteur"),
        ("الديفرنسيال", "différentiel"),
        ("بريز", "prise"),
        ("الطابلو", "tableau"),
        ("الكليماتيزور", "climatiseur"),
        ("فو بلافون", "faux plafond"),
        ("الفو بلافون", "الـ faux plafond"),
        ("ميلتيبريز", "multiprise"),
        ("رالونج", "rallonge"),
        ("ثيرموسطا", "thermostat"),
        ("شوفاج", "chauffage"),
        ("الفريجيدار", "frigo"),
        ("إلكتريسيان", "électricien"),
    ]
    for ar_term, expected_lat in sample_terms:
      # Flagged on screen fields
      scr_issues = []
      dc.check_text_fields(f"ثبّت {ar_term} مليح", "scene 2 screen", scr_issues, is_screen=True)
      sf = [i for i in scr_issues if i["code"] == "screen_french_tech"]
      self.assertEqual(len(sf), 1, f"Expected screen_french_tech for {ar_term!r}, got {scr_issues}")
      self.assertEqual(sf[0]["suggestion"], expected_lat)

      # Allowed in voice (TTS)
      vo_issues = []
      dc.check_text_fields(f"ثبّت {ar_term} مليح", "scene 2 voice", vo_issues, is_screen=False)
      self.assertEqual(vo_issues, [], f"Voice should allow {ar_term!r}, got {vo_issues}")

    # Full script check across topic, caption, title, hook_text, screen, takeaway vs voice
    bad_screen_script = {
        "name": "screen_check",
        "topic": "الطابلو في الدار",
        "caption": "ثبّت الديجونكتور. ولا ابعثلنا في الإنبوكس.",
        "scenes": [
            {"hook": True, "hook_text": "سخّان في ميلتيبريز؟", "voice": "تشبّك السخّان في ميلتيبريز؟"},
            {
                "title": "الأولى: الديفرنسيال و الفو بلافون",
                "screen": "ممنوع الرالونج وبلا ثيرموسطا في الكليماتيزور.",
                "takeaway": "شبّكو في بريز نظيف.",
                "voice": "شبّكو في بريز نظيف بديجونكتور وديفرنسيال وطابلو وكليماتيزور وثيرموسطا.",
            },
        ],
    }
    issues = dc.check_script(bad_screen_script)
    fields = {i["field"] for i in issues if i["code"] == "screen_french_tech"}
    self.assertEqual(fields, {"topic", "caption", "scene 1 hook_text", "scene 2 title", "scene 2 screen", "scene 2 takeaway"})
    # Voice lines had ZERO errors, and الإنبوكس was NOT flagged!
    self.assertFalse(any("voice" in i["field"] for i in issues))
    self.assertFalse(any("إنبوكس" in i["token"] or "الإنبوكس" in i["token"] for i in issues))

    # Clean screen script (Latin French on screen + الستاغ + السخّان + بيت البانو + الإنبوكس; Arabic-letter French in voice)
    clean_script = {
        "name": "clean_screen",
        "topic": "الـ tableau و الـ différentiel في الدار",
        "caption": "الستاغ قصّت الضو! ثبّت الـ disjoncteur في بيت البانو و السخّان.\n\nتحب استشارة محترفة؟ كلّم محمد على 55 39 03 51 ولا ابعثلنا في الإنبوكس.",
        "scenes": [
            {
                "title": "الأولى: الـ disjoncteur و الـ prise",
                "screen": "شبّك السخّان ديريكت في prise نظيفة بـ disjoncteur مناسب وبلا multiprise.",
                "voice": "خويا لازم تحط ديفرنسيال وديجونكتور في الطابلو باش تحمي الفريجيدار والكليماتيزور والسخّان والبريز.",
            }
        ],
    }
    self.assertEqual(dc.check_script(clean_script), [])

  def test_all_10_screen_clean_hooks_pass_zero_errors_and_unique_openers(self):
    with tempfile.TemporaryDirectory() as td:
      day_dir = Path(td) / "2026-12-16"
      paths = []
      for slug, hook_text, voice in SCREEN_CLEAN_HOOKS:
        vdir = day_dir / slug
        vdir.mkdir(parents=True)
        sp = vdir / "script.json"
        data = {
            "name": slug,
            "topic": "سلامة الضو في الدار",
            "caption": "تحب استشارة محترفة؟ كلّم محمد على 55 39 03 51 ولا ابعثلنا في الإنبوكس.",
            "scenes": [
                {"hook": True, "hook_style": "pattern_interrupt", "hook_text": hook_text, "voice": voice},
                {"title": "الأولى", "screen": "هذي قاعدة واضحة في الـ installation.", "voice": "هذي قاعدة واضحة في الانستالاسيون."},
            ],
        }
        sp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        paths.append(sp)

      for sp in paths:
        issues = dc.check_file(sp, check_siblings=True)
        self.assertEqual(issues, [], f"Hook {sp.parent.name} had unexpected issues: {issues}")

  def test_repeated_same_day_hook_opener_detection(self):
    with tempfile.TemporaryDirectory() as td:
      day_dir = Path(td) / "2026-12-13"
      for slug, ht in [("vid_a", "وقّف! هكّا غالط"), ("vid_b", "وقّف! ثبّت قبل التسكير")]:
        vdir = day_dir / slug
        vdir.mkdir(parents=True)
        data = {
            "name": slug,
            "topic": "سلامة الضو في الدار",
            "caption": "شوف مليح يا خويا.",
            "scenes": [{"hook": True, "hook_style": "pattern_interrupt", "hook_text": ht, "voice": "ثبّت مليح قبل ما تبدا."}],
        }
        (vdir / "script.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

      issues_a = dc.check_file(day_dir / "vid_a" / "script.json", check_siblings=True)
      warns = [i for i in issues_a if i["code"] == "repeated_hook_opener"]
      self.assertEqual(len(warns), 1)
      self.assertEqual(warns[0]["severity"], "warning")
      self.assertIn("vid_b", warns[0]["message"])

  def test_outro_check_and_report_writer(self):
    bad_cfg = {
        "language": "derja",
        "outro": {"voice": "راقب فاتورة الـ STEG بزاف.", "card": ["كلّم محمد"]},
    }
    issues = dc.check_outro(bad_cfg)
    codes = {i["code"] for i in issues}
    self.assertTrue({"msa_word", "steg_spelling", "foreign_dialect"}.issubset(codes))

    msa_cfg = {**bad_cfg, "language": "msa"}
    self.assertEqual(dc.check_outro(msa_cfg), [])

    with tempfile.TemporaryDirectory() as td:
      rp = Path(td) / "derja_report.md"
      dc.write_derja_report(issues, rp, script_path="test/script.json")
      txt = rp.read_text(encoding="utf-8")
      self.assertIn("FAIL", txt)
      self.assertIn("steg_spelling", txt)

  def test_write_derja_report_never_leaks_absolute_paths(self):
    with tempfile.TemporaryDirectory() as td:
      # 1. Absolute path inside the repo -> repo-relative videos/.../script.json
      repo_abs = ROOT / "videos" / "2026-12-16" / "demo_slug" / "script.json"
      rp1 = Path(td) / "r1.md"
      dc.write_derja_report([], rp1, script_path=repo_abs)
      txt1 = rp1.read_text(encoding="utf-8")
      self.assertIn("- **Script**: `videos/2026-12-16/demo_slug/script.json`", txt1)
      self.assertNotIn(str(ROOT), txt1)

      # 2. Foreign absolute path with videos/ -> stripped to videos/...
      foreign_abs = Path("/Users/alice/Desktop/electrician_shorts/videos/2026-12-16/slug/script.json")
      rp2 = Path(td) / "r2.md"
      dc.write_derja_report([], rp2, script_path=foreign_abs)
      txt2 = rp2.read_text(encoding="utf-8")
      self.assertIn("- **Script**: `videos/2026-12-16/slug/script.json`", txt2)
      self.assertNotIn("/Users/alice", txt2)

      # 3. Arbitrary absolute path outside repo without videos/ -> <parent>/<file>, never leading /
      other_abs = Path("/home/alice/private/my_slug/script.json")
      rp3 = Path(td) / "r3.md"
      dc.write_derja_report([], rp3, script_path=other_abs)
      txt3 = rp3.read_text(encoding="utf-8")
      self.assertIn("- **Script**: `my_slug/script.json`", txt3)
      self.assertNotIn("/home/alice", txt3)

  def test_hooks_vary_openers_and_pass_derja_check(self):
    with tempfile.TemporaryDirectory() as td:
      day_dir = Path(td) / "2026-12-16"
      topics = [
          "غلطات البنّايا في الـ installation",
          "كيفاش تختار الـ électricien قبل ما تبدا",
          "حماية الـ frigo وقت قصّان ضو الستاغ",
          "الـ parafoudre ضد الرعد في الـ tableau",
          "الـ LED في الدار قبل ما تشري",
      ]
      openers = set()
      for idx, top in enumerate(topics):
        vdir = day_dir / f"vid_{idx}"
        vdir.mkdir(parents=True)
        sp = vdir / "script.json"
        sp.write_text(json.dumps({"name": f"vid_{idx}", "topic": top, "caption": "", "scenes": []}, ensure_ascii=False), encoding="utf-8")
        props = hooks.propose(top, n=3, language="derja", script_path=sp)
        self.assertEqual(props[0]["style"], "pattern_interrupt")
        hooks.apply(sp, props[0], language="derja")
        sc0 = json.loads(sp.read_text(encoding="utf-8"))["scenes"][0]
        self.assertNotIn("STEG", sc0["hook_text"])
        self.assertNotIn("STEG", sc0["voice"])
        issues = dc.check_file(sp, check_siblings=True)
        self.assertEqual(issues, [], f"Generated hook for '{top}' had issues: {issues}")
        openers.add(dc._hook_opener(sc0["hook_text"]))
      self.assertEqual(len(openers), len(topics), f"Expected {len(topics)} unique openers, got {openers}")


if __name__ == "__main__":
  unittest.main()

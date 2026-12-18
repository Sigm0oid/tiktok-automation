#!/usr/bin/env python3
"""Tunisian Derja lint, deterministic auto-fix, and report generator for electrician_shorts.

Rules live in tools/derja_lexicon.json:
  - Flags & auto-fixes MSA/Fusha phrases and words, Moroccan/Algerian/Egyptian/Levantine/Gulf
    dialectisms, English technical terms in Arabic prose, digits in voice, and oversized hooks.
  - Enforces the permanent STEG rule: always write الستاغ in voice/title/hook_text/caption
    (never STEG, S.T.E.G, الـ STEG, ستيغ, إس تي إي جي, س ت ا غ); Latin "STEG" stays allowed in anim.
  - Keeps French technical words written in Arabic letters in voice (ديجونكتور، ديفرنسيال، بريز، طابلو،
    كليماتيزور، السخّان، الفريجيدار، الليد، البانوات، الفاز، النوتر، الأرض، إلكتريسيان، الستاغ)
    and does NOT require full Arabic Tashkeel.
  - Checks config.json outro when language == "derja" and warns on repeated same-day hook openers.

Python API:
  load_lexicon(path=None) -> dict
  strip_diacritics(text) -> str
  check_script(data, script_path=None, config=None, check_siblings=True) -> list[dict]
  check_file(path, config=None, check_siblings=True) -> list[dict]
  check_outro(config) -> list[dict]
  fix_text(text, lexicon=None) -> tuple[str, list[dict]]
  fix_script(data, lexicon=None, script_path=None) -> tuple[dict, list[dict]]
  fix_file(path, write=True, lexicon=None) -> tuple[dict, list[dict]]
  format_report(issues, label="") -> str
  write_derja_report(issues, report_path, script_path=None, fixes=None, data=None) -> Path

CLI:
  python3 tools/derja_check.py videos/DATE/slug/script.json [--fix] [--strict]
          [--report derja_report.md] [--config config.json] [--json]
"""

import argparse
import copy
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

LEXICON_PATH = Path(__file__).resolve().with_name("derja_lexicon.json")
REPO_ROOT = Path(__file__).resolve().parents[1]

DIACRITICS_RE = re.compile(r"[\u064B-\u065F\u0670]")
DIACRITICS_CLASS = r"[\u064B-\u065F\u0670\u0640]*"
ARABIC_LETTER_RE = re.compile(r"[\u0621-\u063A\u0641-\u064A]")
DIGIT_RE = re.compile(r"[0-9\u0660-\u0669\u06F0-\u06F9]")
ARABIC_WORD_RE = re.compile(r"[\u0621-\u064A\u064B-\u065F\u0670\u0640]+")
# Arabic prefix attached via tatweel before a Latin word (e.g. الـ frigo).
FRENCH_PREFIX_RE = re.compile(r"^(?:[وبفل])?(?:ال|لل|بال|فال|وال)?\u0640+$")
PUNCT_TRIM_RE = re.compile(r"^[\s!؟?.,،؛:\"'«»()\[\]{}…\-–—]+|[\s!؟?.,،؛:\"'«»()\[\]{}…\-–—]+$")

MAX_HOOK_TEXT_WORDS = 5
MAX_HOOK_VOICE_WORDS = 7

_LEXICON_CACHE = {}


def strip_diacritics(text):
  """Remove Arabic diacritical marks (Tashkeel: U+064B..U+065F, U+0670)."""
  return DIACRITICS_RE.sub("", str(text or ""))


def _norm_ar(token, fold_alef=True):
  """Normalize an Arabic token for lookup (strip diacritics & tatweel; optionally fold alef variants)."""
  s = strip_diacritics(token).replace("\u0640", "")
  if fold_alef:
    s = s.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
  return s


def _ar_flex_regex(phrase, fold_alef=True):
  """Build a regex matching an Arabic word/phrase regardless of diacritics/tatweel."""
  parts = []
  for ch in strip_diacritics(phrase).replace("\u0640", ""):
    if ch.isspace():
      parts.append(r"\s+")
    elif fold_alef and ch in ("ا", "أ", "إ", "آ"):
      parts.append(r"[اأإآ]" + DIACRITICS_CLASS)
    else:
      parts.append(re.escape(ch) + DIACRITICS_CLASS)
  return "".join(parts)


# ------------------------------------------------------------------ lexicon loading

def load_lexicon(path=None):
  """Load and compile tools/derja_lexicon.json."""
  p = Path(path).resolve() if path else LEXICON_PATH
  key = str(p)
  mtime = p.stat().st_mtime
  cached = _LEXICON_CACHE.get(key)
  if cached and cached[0] == mtime:
    return cached[1]

  raw = json.loads(p.read_text(encoding="utf-8"))

  # Compile STEG patterns (longest/most-specific first, preserving leading clitics و/ب/ل/ف cleanly).
  # Matches: (optional clitic و/ب/ل/ف + optional الـ/ال + space) + STEG / S.T.E.G.
  # or Arabic spelled-out/transliterated variants: إس تي إي جي, س ت ا غ, الستيغ, ستيغ, ستيج, ستاج.
  steg_latin_re = re.compile(
      r"(?<![A-Za-z0-9_#])"
      r"(?:(?P<clitic>[وبفل])" + DIACRITICS_CLASS + r")?"
      r"(?:(?P<art>ال" + DIACRITICS_CLASS + r")\s+)?"
      r"(?P<core>S\.?\s*T\.?\s*E\.?\s*G\.?)"
      r"(?![A-Za-z0-9_])",
      re.IGNORECASE,
  )
  # Separate explicit check for standalone Latin STEG / S.T.E.G (never inside hashtags #STEG).
  # Also handle Arabic clitic+الـ like بالـ STEG / والـ STEG / للـ STEG / الـ STEG.
  steg_ar_prefix_latin_re = re.compile(
      r"(?<![\u0621-\u064AA-Za-z0-9_#])"
      r"(?:(?P<clitic>[وبفل])" + DIACRITICS_CLASS + r")?"
      r"(?P<art>(?:ا" + DIACRITICS_CLASS + r"ل|ل" + DIACRITICS_CLASS + r"ل)" + DIACRITICS_CLASS + r"\s+)?"
      r"(?P<core>S\.\s*T\.\s*E\.\s*G\.?|STEG)"
      r"(?![A-Za-z0-9_])",
      re.IGNORECASE,
  )
  steg_doubled_ar_re = re.compile(
      r"(?<![\u0621-\u064A])"
      r"(?:(?P<clitic>[وبفل])" + DIACRITICS_CLASS + r")?"
      r"(?P<art>(?:ا" + DIACRITICS_CLASS + r"ل|ل" + DIACRITICS_CLASS + r"ل)" + DIACRITICS_CLASS + r"\s*)"
      r"(?:" + _ar_flex_regex("الستاغ") + r")"
      r"(?![\u0621-\u064A])"
  )
  steg_spaced_ar_re = re.compile(
      r"(?<![\u0621-\u064A])"
      r"(?:" + _ar_flex_regex("إس تي إي جي") + r"|"
      + _ar_flex_regex("س ت ا غ") + r"|"
      + r"س" + DIACRITICS_CLASS + r"\.\s*ت" + DIACRITICS_CLASS + r"\.\s*ا" + DIACRITICS_CLASS + r"\.\s*غ" + DIACRITICS_CLASS
      + r")(?![\u0621-\u064A])"
  )
  steg_ar_word_re = re.compile(
      r"(?<![\u0621-\u064A])"
      r"(?P<clitic>[وبفل])?" + DIACRITICS_CLASS +
      r"(?:ال" + DIACRITICS_CLASS + r")?"
      r"(?:" + _ar_flex_regex("ستيغ") + r"|" + _ar_flex_regex("ستيج") + r"|" + _ar_flex_regex("ستاج") + r")"
      r"(?![\u0621-\u064A])"
  )

  # Compile MSA phrases
  msa_phrases = []
  for item in raw.get("msa_phrases", []):
    pat = item["pattern"]
    rx = re.compile(r"(?<![\u0621-\u064A])" + _ar_flex_regex(pat) + r"(?![\u0621-\u064A])")
    msa_phrases.append({
        "pattern": pat,
        "regex": rx,
        "replace": item["replace"],
        "alternatives": item.get("alternatives", []),
        "label": item.get("label", "MSA"),
    })

  # Compile MSA single words
  msa_words_folded = {}
  msa_words_exact_alef = {}
  for item in raw.get("msa_words", []):
    entry = {
        "word": item["word"],
        "replace": item["replace"],
        "alternatives": item.get("alternatives", []),
        "label": item.get("label", "MSA"),
        "exact_alef": bool(item.get("exact_alef", False)),
    }
    if entry["exact_alef"]:
      msa_words_exact_alef[_norm_ar(item["word"], fold_alef=False)] = entry
    else:
      msa_words_folded[_norm_ar(item["word"], fold_alef=True)] = entry

  # Compile foreign dialect words
  foreign_dialect = {}
  exact_only_dialect = set()
  for k, v in raw.get("foreign_dialect", {}).items():
    nk = _norm_ar(k)
    foreign_dialect[nk] = {
        "word": k,
        "dialect": v["dialect"],
        "replace": v["replace"],
        "alternatives": v.get("alternatives", []),
        "exact_only": bool(v.get("exact_only", False)),
    }
    if v.get("exact_only"):
      exact_only_dialect.add(nk)

  # Compile English tech terms
  english_tech = [
      (re.compile(r"(?<![A-Za-zÀ-ÿ0-9_#-])" + re.escape(eng) + r"(?![A-Za-zÀ-ÿ0-9_-])", re.IGNORECASE), eng, sug)
      for eng, sug in raw.get("english_tech", [])
  ]

  # Compile forbidden gaine rule (never use الغين / غين / gaine in any Arabic or spoken field)
  fg = raw.get("forbidden_gaine", {})
  gaine_ar_words = {_norm_ar(w) for w in fg.get("arabic_words", [])}
  gaine_latin_list = fg.get("latin_words", [])
  gaine_latin_re = (
      re.compile(r"(?<![A-Za-zÀ-ÿ0-9_#-])(?:" + "|".join(re.escape(w) for w in gaine_latin_list) + r")(?![A-Za-zÀ-ÿ0-9_-])", re.IGNORECASE)
      if gaine_latin_list else None
  )

  # Compile unclear Tunisian words (e.g. مدلّية -> مشربكة)
  unclear_tunisian = {}
  for k, v in raw.get("unclear_tunisian", {}).items():
    unclear_tunisian[_norm_ar(k)] = {
        "word": k,
        "replace": v["replace"],
        "alternatives": v.get("alternatives", []),
    }

  # Compile power-cut verb rule (طاح / يطيح / يطيّح / طيّح -> قصّ / يقصّ in power context)
  pcv = raw.get("power_cut_verbs", {})
  power_context_ar = {_norm_ar(w) for w in pcv.get("context_keywords", []) if ARABIC_LETTER_RE.search(w)}
  power_context_latin = [w.lower() for w in pcv.get("context_keywords", []) if not ARABIC_LETTER_RE.search(w)]
  power_cut_map = {_norm_ar(k): v for k, v in pcv.get("replacements", {}).items()}

  # Compile on-screen Arabic-letter French tech rule (flagged on screen fields, allowed in voice)
  screen_french_phrases = []
  for item in raw.get("screen_french_tech_phrases", []):
    pat = item["pattern"]
    rx = re.compile(r"(?<![\u0621-\u064A])" + _ar_flex_regex(pat) + r"(?![\u0621-\u064A])")
    screen_french_phrases.append({"pattern": pat, "regex": rx, "suggest": item["suggest"]})
  screen_french_words = {_norm_ar(k): v for k, v in raw.get("screen_french_tech_words", {}).items()}

  compiled = {
      "raw": raw,
      "tunisian_particles": list(raw.get("tunisian_particles", [])),
      "allowed_tunisian": {_norm_ar(w) for w in raw.get("allowed_tunisian", [])},
      "allowed_french_in_arabic": {_norm_ar(w) for w in raw.get("allowed_french_in_arabic", [])},
      "steg_replacement": raw.get("steg_rule", {}).get("replacement", "الستاغ"),
      "steg_ar_prefix_latin_re": steg_ar_prefix_latin_re,
      "steg_doubled_ar_re": steg_doubled_ar_re,
      "steg_spaced_ar_re": steg_spaced_ar_re,
      "steg_ar_word_re": steg_ar_word_re,
      "msa_phrases": msa_phrases,
      "msa_words_folded": msa_words_folded,
      "msa_words_exact_alef": msa_words_exact_alef,
      "foreign_dialect": foreign_dialect,
      "exact_only_dialect": exact_only_dialect,
      "english_tech": english_tech,
      "gaine_ar_words": gaine_ar_words,
      "gaine_latin_re": gaine_latin_re,
      "gaine_suggestion": fg.get("suggestion", "الخيوط في الحيط"),
      "gaine_message": fg.get("message", "rephrase (e.g. الخيوط في الحيط)"),
      "unclear_tunisian": unclear_tunisian,
      "power_context_ar": power_context_ar,
      "power_context_latin": power_context_latin,
      "power_cut_map": power_cut_map,
      "screen_french_phrases": screen_french_phrases,
      "screen_french_words": screen_french_words,
  }
  _LEXICON_CACHE[key] = (mtime, compiled)
  return compiled


# ------------------------------------------------------------------ STEG helpers

def _steg_replacement_for_match(clitic, art, base="الستاغ"):
  """Produce grammatically clean Tunisian الستاغ with optional clitic, never الـ الستاغ or الالستاغ."""
  c = strip_diacritics(clitic or "").replace("\u0640", "")
  a = strip_diacritics(art or "").replace("\u0640", "").strip()
  # للـ STEG -> للستاغ
  if a == "لل" or (c == "ل" and a == "ال"):
    return "للستاغ"
  if c == "ل":
    return "للستاغ"
  if c in ("و", "ب", "ف"):
    return c + base
  return base


def _find_steg_matches(text, lex):
  """Return non-overlapping list of (start, end, matched_text, replacement) for STEG variants."""
  matches = []
  # Skip hashtag tokens like #STEG
  hashtag_spans = [(m.start(), m.end()) for m in re.finditer(r"#\S+", text)]

  def overlaps(s, e):
    if any(a <= s < b or a < e <= b for a, b in hashtag_spans):
      return True
    return any(not (e <= ms or s >= me) for ms, me, _, _ in matches)

  base = lex["steg_replacement"]

  for m in lex["steg_ar_prefix_latin_re"].finditer(text):
    if overlaps(m.start(), m.end()):
      continue
    rep = _steg_replacement_for_match(m.group("clitic"), m.group("art"), base)
    matches.append((m.start(), m.end(), m.group(0), rep))

  for m in lex["steg_doubled_ar_re"].finditer(text):
    if overlaps(m.start(), m.end()):
      continue
    rep = _steg_replacement_for_match(m.group("clitic"), m.group("art"), base)
    matches.append((m.start(), m.end(), m.group(0), rep))

  for m in lex["steg_spaced_ar_re"].finditer(text):
    if overlaps(m.start(), m.end()):
      continue
    matches.append((m.start(), m.end(), m.group(0), base))

  for m in lex["steg_ar_word_re"].finditer(text):
    if overlaps(m.start(), m.end()):
      continue
    rep = _steg_replacement_for_match(m.group("clitic"), "", base)
    matches.append((m.start(), m.end(), m.group(0), rep))

  matches.sort(key=lambda x: x[0])
  return matches


# ------------------------------------------------------------------ core checks

def _issue(severity, code, field, token, message, suggestion=None):
  d = {"severity": severity, "code": code, "field": field, "token": token, "message": message}
  if suggestion:
    d["suggestion"] = suggestion
  return d


def _clitic_stems(norm_tok, min_stem_len=3):
  """Yield (clitic, stem) candidates for Arabic nouns/adjectives with optional attached prefixes."""
  seen = set()
  cands = [("", norm_tok)]
  for pref in ("وال", "فال", "بال", "لل", "ال", "و", "ب", "ل", "ف"):
    if norm_tok.startswith(pref) and len(norm_tok) - len(pref) >= min_stem_len:
      cands.append((pref, norm_tok[len(pref):]))
  for pref, stem in cands:
    if stem not in seen:
      seen.add(stem)
      yield pref, stem


def _has_power_context(text, lex):
  """Return True if text mentions electricity/power-cut terms so طاح/يطيح means power cutting out."""
  low = str(text or "").lower()
  if any(kw in low for kw in lex["power_context_latin"]):
    return True
  for m in ARABIC_WORD_RE.finditer(text):
    norm = _norm_ar(m.group(0))
    for _, stem in _clitic_stems(norm, min_stem_len=2):
      if stem in lex["power_context_ar"]:
        return True
  return False


def _match_power_cut_verb(raw_tok, lex):
  """Match طاح/يطيح/يطيّح/طيّح/تطيح (plus optional leading و) -> replacement verb or None."""
  norm = _norm_ar(raw_tok)
  if norm in lex["power_cut_map"]:
    return lex["power_cut_map"][norm]
  if norm.startswith("و") and norm[1:] in lex["power_cut_map"]:
    return "و" + lex["power_cut_map"][norm[1:]]
  return None


def _match_word_rule(raw_tok, lex):
  """Check one Arabic word token against MSA word rules and foreign dialect rules.
  Returns (code, label, suggestion, clitic_prefix) or None."""
  exact_no_diac = _norm_ar(raw_tok, fold_alef=False)
  folded = _norm_ar(raw_tok, fold_alef=True)
  if not folded:
    return None

  # 1. Exact-alef MSA words (e.g. standalone اسأل — NOT إسأل and NOT اسألو)
  if exact_no_diac in lex["msa_words_exact_alef"]:
    ent = lex["msa_words_exact_alef"][exact_no_diac]
    return ("msa_word", ent["label"], ent["replace"], "", ent.get("alternatives", []))
  if exact_no_diac.startswith("و") and exact_no_diac[1:] in lex["msa_words_exact_alef"]:
    ent = lex["msa_words_exact_alef"][exact_no_diac[1:]]
    return ("msa_word", ent["label"], ent["replace"], "و", ent.get("alternatives", []))

  # 2. Folded MSA words
  if folded in lex["msa_words_folded"]:
    ent = lex["msa_words_folded"][folded]
    return ("msa_word", ent["label"], ent["replace"], "", ent.get("alternatives", []))
  if folded.startswith("و") and len(folded) > 3 and folded[1:] in lex["msa_words_folded"]:
    ent = lex["msa_words_folded"][folded[1:]]
    return ("msa_word", ent["label"], ent["replace"], "و", ent.get("alternatives", []))

  # 3. Foreign dialect words
  if folded in lex["foreign_dialect"]:
    ent = lex["foreign_dialect"][folded]
    return ("foreign_dialect", ent["dialect"], ent["replace"], "", ent.get("alternatives", []))
  if folded.startswith("و") and len(folded) > 3:
    stem = folded[1:]
    if stem in lex["foreign_dialect"] and stem not in lex["exact_only_dialect"]:
      ent = lex["foreign_dialect"][stem]
      return ("foreign_dialect", ent["dialect"], ent["replace"], "و", ent.get("alternatives", []))
  if folded.startswith("ال") and len(folded) > 4:
    stem = folded[2:]
    if stem in lex["foreign_dialect"] and stem not in lex["exact_only_dialect"]:
      ent = lex["foreign_dialect"][stem]
      return ("foreign_dialect", ent["dialect"], ent["replace"], "", ent.get("alternatives", []))

  return None


def check_text_fields(text, field, issues, check_digits=False, lexicon=None, is_screen=False):
  """Run STEG, gaine, unclear-Tunisian, power-cut verb, MSA, foreign dialect, screen-French, English tech, and digit checks."""
  if not text or not isinstance(text, str):
    return
  lex = lexicon or load_lexicon()
  consumed_spans = []
  hashtag_spans = [(m.start(), m.end()) for m in re.finditer(r"#\S+", text)]

  def is_consumed(s, e):
    return any(not (e <= cs or s >= ce) for cs, ce in consumed_spans)

  def in_hashtag(s, e):
    return any(not (e <= hs or s >= he) for hs, he in hashtag_spans)

  # 1. STEG permanent rule (Part D)
  for s, e, matched, rep in _find_steg_matches(text, lex):
    consumed_spans.append((s, e))
    issues.append(_issue(
        "error", "steg_spelling", field, matched,
        f"{field}: write '{rep}' instead of '{matched}' (permanent STEG rule)",
        suggestion=rep,
    ))

  # 1b. Forbidden 'gaine' / 'الغين' in Latin (never in anim — anim is not passed here)
  if lex["gaine_latin_re"]:
    for m in lex["gaine_latin_re"].finditer(text):
      if is_consumed(m.start(), m.end()) or in_hashtag(m.start(), m.end()):
        continue
      consumed_spans.append((m.start(), m.end()))
      issues.append(_issue(
          "error", "forbidden_gaine", field, m.group(0),
          f"{field}: avoid '{m.group(0)}' -> {lex['gaine_message']}",
          suggestion=lex["gaine_suggestion"],
      ))

  # 2. Multi-word MSA phrases
  for ph in lex["msa_phrases"]:
    for m in ph["regex"].finditer(text):
      if is_consumed(m.start(), m.end()):
        continue
      consumed_spans.append((m.start(), m.end()))
      alts = f" (or: {', '.join(ph['alternatives'])})" if ph["alternatives"] else ""
      issues.append(_issue(
          "error", "msa_phrase", field, m.group(0),
          f"{field}: {ph['label']} phrase '{m.group(0)}' -> use Tunisian '{ph['replace']}'{alts}",
          suggestion=ph["replace"],
      ))

  # 2b. On-screen multi-word Arabic-letter French tech phrases (screen fields only; allowed in voice)
  if is_screen:
    for ph in lex["screen_french_phrases"]:
      for m in ph["regex"].finditer(text):
        if is_consumed(m.start(), m.end()) or in_hashtag(m.start(), m.end()):
          continue
        consumed_spans.append((m.start(), m.end()))
        issues.append(_issue(
            "error", "screen_french_tech", field, m.group(0),
            f"{field}: on-screen Arabic-letter French tech '{m.group(0)}' -> write in French Latin '{ph['suggest']}'",
            suggestion=ph["suggest"],
        ))

  power_ctx = _has_power_context(text, lex)

  # 3. Single Arabic tokens: gaine, unclear Tunisian, power-cut verbs, MSA words, foreign dialectisms, screen French tech
  for m in ARABIC_WORD_RE.finditer(text):
    if is_consumed(m.start(), m.end()) or in_hashtag(m.start(), m.end()):
      continue
    raw = m.group(0)
    if FRENCH_PREFIX_RE.match(raw) or not ARABIC_LETTER_RE.search(raw):
      continue
    norm = _norm_ar(raw)

    # 3a. Forbidden Arabic غين / الغين / غينات
    if any(stem in lex["gaine_ar_words"] for _, stem in _clitic_stems(norm, min_stem_len=3)):
      issues.append(_issue(
          "error", "forbidden_gaine", field, raw,
          f"{field}: avoid '{raw}' -> {lex['gaine_message']}",
          suggestion=lex["gaine_suggestion"],
      ))
      continue

    # 3b. Unclear Tunisian (e.g. مدلّية / المدلّية -> مشربكة)
    unclear_hit = None
    for _, stem in _clitic_stems(norm, min_stem_len=4):
      if stem in lex["unclear_tunisian"]:
        unclear_hit = lex["unclear_tunisian"][stem]
        break
    if unclear_hit:
      alts = f" (or: {', '.join(unclear_hit['alternatives'])})" if unclear_hit["alternatives"] else ""
      issues.append(_issue(
          "error", "unclear_tunisian", field, raw,
          f"{field}: '{raw}' is unclear in Tunisian -> use '{unclear_hit['replace']}'{alts}",
          suggestion=unclear_hit["replace"],
      ))
      continue

    # 3c. Power-cut verbs (طاح / يطيح / يطيّح / طيّح -> قصّ / يقصّ in power context)
    if power_ctx:
      pc_rep = _match_power_cut_verb(raw, lex)
      if pc_rep:
        issues.append(_issue(
            "error", "power_cut_verb", field, raw,
            f"{field}: for power cuts use '{pc_rep}' instead of '{raw}'",
            suggestion=pc_rep,
        ))
        continue

    # 3d. MSA words & foreign dialectisms
    hit = _match_word_rule(raw, lex)
    if hit:
      code, label, repl, clitic, alts = hit
      full_repl = (clitic + repl) if clitic and not repl.startswith(clitic) else repl
      alt_txt = f" (or: {', '.join(alts)})" if alts else ""
      kind = f"non-Tunisian ({label})" if code == "foreign_dialect" else label
      issues.append(_issue(
          "error", code, field, raw,
          f"{field}: {kind} word '{raw}' -> use Tunisian '{full_repl}'{alt_txt}",
          suggestion=full_repl,
      ))
      continue

    # 3e. On-screen Arabic-letter French technical words (flagged on screen, allowed in voice)
    if is_screen:
      sf_hit = None
      for _, stem in _clitic_stems(norm, min_stem_len=3):
        if stem in lex["screen_french_words"]:
          sf_hit = lex["screen_french_words"][stem]
          break
      if sf_hit:
        issues.append(_issue(
            "error", "screen_french_tech", field, raw,
            f"{field}: on-screen Arabic-letter French tech '{raw}' -> write in French Latin '{sf_hit}'",
            suggestion=sf_hit,
        ))

  # 4. English technical words in Arabic prose (skip hashtags)
  cleaned_for_eng = re.sub(r"#\S+", lambda m: " " * len(m.group(0)), text)
  eng_spans = []
  for rx, eng, sug in lex["english_tech"]:
    for m in rx.finditer(cleaned_for_eng):
      if is_consumed(m.start(), m.end()):
        continue
      if any(not (m.end() <= a or m.start() >= b) for a, b in eng_spans):
        continue
      eng_spans.append((m.start(), m.end()))
      issues.append(_issue(
          "error", "english_tech", field, m.group(0),
          f"{field}: English technical term '{m.group(0)}' -> use Tunisian/French '{sug}'",
          suggestion=sug,
      ))

  # 5. Digits in voice
  if check_digits:
    digs = DIGIT_RE.findall(text)
    if digs:
      issues.append(_issue(
          "error", "digits_in_voice", field, "".join(digs),
          f"{field}: digits found in voice text ({', '.join(sorted(set(digs)))}) -> spell numbers in Tunisian words",
      ))


def _hook_opener(hook_text):
  """Normalized first word of hook_text (diacritics & punctuation stripped) for sibling dedup."""
  s = str(hook_text or "").strip()
  if not s:
    return ""
  first = s.split()[0]
  first = PUNCT_TRIM_RE.sub("", first)
  return _norm_ar(first)


def check_sibling_hooks(data, script_path, issues):
  """Warn if another script.json in the same date folder starts its hook with the exact same opener."""
  if not script_path:
    return
  sp = Path(script_path).resolve()
  scenes = data.get("scenes", []) if isinstance(data, dict) else []
  hook = next((sc for sc in scenes if isinstance(sc, dict) and sc.get("hook")), None)
  if not hook:
    return
  opener = _hook_opener(hook.get("hook_text", ""))
  if not opener:
    return

  date_dir = sp.parent.parent
  if not date_dir.is_dir():
    return
  dups = []
  for sib in sorted(date_dir.glob("*/script.json")):
    if sib.resolve() == sp:
      continue
    try:
      sd = json.loads(sib.read_text(encoding="utf-8"))
    except (OSError, ValueError):
      continue
    sh = next((sc for sc in sd.get("scenes", []) if isinstance(sc, dict) and sc.get("hook")), None)
    if sh and _hook_opener(sh.get("hook_text", "")) == opener:
      dups.append(sib.parent.name)

  if dups:
    shown = ", ".join(dups[:4])
    extra = f" (+{len(dups) - 4} more)" if len(dups) > 4 else ""
    first_raw = str(hook.get("hook_text", "")).strip().split()[0]
    issues.append(_issue(
        "warning", "repeated_hook_opener", "scene 1 hook_text", first_raw,
        f"scene 1 hook_text: repeated same-day hook opener '{first_raw}' also used by {shown}{extra} — vary openers across the day",
    ))


def check_outro(config, lexicon=None):
  """Check config.json outro.voice and outro.card when config language == 'derja'."""
  if not isinstance(config, dict):
    return []
  lang = (config.get("language") or "derja").strip().lower()
  if lang != "derja":
    return []
  outro = config.get("outro")
  if not isinstance(outro, dict):
    return []
  lex = lexicon or load_lexicon()
  issues = []
  if outro.get("voice"):
    check_text_fields(outro["voice"], "outro voice", issues, check_digits=True, lexicon=lex, is_screen=False)
  card = outro.get("card")
  if isinstance(card, str):
    check_text_fields(card, "outro card", issues, check_digits=False, lexicon=lex, is_screen=True)
  elif isinstance(card, list):
    for i, line in enumerate(card, start=1):
      if isinstance(line, str):
        check_text_fields(line, f"outro card line {i}", issues, check_digits=False, lexicon=lex, is_screen=True)
  return issues


def check_script(data, script_path=None, config=None, check_siblings=True, lexicon=None):
  """Inspect a parsed script.json dict and return a list of structured issue dicts."""
  if not isinstance(data, dict):
    return [_issue("error", "invalid_script", "root", "", "script.json root must be a JSON object")]

  lex = lexicon or load_lexicon()
  issues = []
  check_text_fields(data.get("topic", ""), "topic", issues, lexicon=lex, is_screen=True)
  check_text_fields(data.get("caption", ""), "caption", issues, lexicon=lex, is_screen=True)
  if data.get("tiktok_caption"):
    check_text_fields(data.get("tiktok_caption", ""), "tiktok_caption", issues, lexicon=lex, is_screen=True)

  scenes = data.get("scenes", [])
  if not isinstance(scenes, list):
    issues.append(_issue("error", "invalid_script", "scenes", "", "'scenes' must be a JSON list"))
    return issues

  for idx, sc in enumerate(scenes, start=1):
    if not isinstance(sc, dict):
      continue
    is_hook = bool(sc.get("hook"))
    voice = sc.get("voice", "")
    title = sc.get("title", "")
    hook_text = sc.get("hook_text", "")
    screen_txt = sc.get("screen", "")
    takeaway_txt = sc.get("takeaway", "")

    check_text_fields(title, f"scene {idx} title", issues, lexicon=lex, is_screen=True)
    check_text_fields(voice, f"scene {idx} voice", issues, check_digits=True, lexicon=lex, is_screen=False)
    if hook_text:
      check_text_fields(hook_text, f"scene {idx} hook_text", issues, lexicon=lex, is_screen=True)
    if screen_txt:
      check_text_fields(screen_txt, f"scene {idx} screen", issues, lexicon=lex, is_screen=True)
    if takeaway_txt:
      check_text_fields(takeaway_txt, f"scene {idx} takeaway", issues, lexicon=lex, is_screen=True)

    if is_hook:
      ht_words = len(str(hook_text).split())
      if ht_words > MAX_HOOK_TEXT_WORDS:
        issues.append(_issue(
            "error", "hook_words", f"scene {idx} hook_text", hook_text,
            f"scene {idx} hook_text: {ht_words} words (max {MAX_HOOK_TEXT_WORDS} words)",
        ))
      v_str = str(voice or "").strip()
      if v_str:
        spoken_words = len(re.sub(r"\b(?:[وبفل])?ال\u0640\s+", "الـ", v_str).split())
        if spoken_words > MAX_HOOK_VOICE_WORDS:
          issues.append(_issue(
              "error", "hook_words", f"scene {idx} voice", v_str,
              f"scene {idx} hook voice: {spoken_words} spoken words (max {MAX_HOOK_VOICE_WORDS} words)",
          ))

  if check_siblings and script_path:
    check_sibling_hooks(data, script_path, issues)

  if config is not None:
    issues.extend(check_outro(config, lexicon=lex))

  return issues


def check_file(path, config=None, check_siblings=True, lexicon=None):
  """Load a script.json file from disk and run check_script()."""
  p = Path(path)
  data = json.loads(p.read_text(encoding="utf-8"))
  return check_script(data, script_path=p, config=config, check_siblings=check_siblings, lexicon=lexicon)


# ------------------------------------------------------------------ deterministic auto-fix

def fix_text(text, lexicon=None):
  """Deterministically auto-fix STEG spelling, MSA phrases/words, and foreign dialectisms in text.
  Returns (fixed_text, changes_list)."""
  if not text or not isinstance(text, str):
    return text, []
  lex = lexicon or load_lexicon()
  changes = []
  out = text

  # Pass 1: STEG permanent rule (replace right-to-left to preserve indices)
  steg_matches = _find_steg_matches(out, lex)
  for s, e, matched, rep in reversed(steg_matches):
    out = out[:s] + rep + out[e:]
    changes.append({"code": "steg_spelling", "from": matched, "to": rep})
  changes.reverse()

  # Pass 2: MSA phrases
  for ph in lex["msa_phrases"]:
    def _rep_phrase(m, _ph=ph):
      changes.append({"code": "msa_phrase", "from": m.group(0), "to": _ph["replace"]})
      return _ph["replace"]
    out = ph["regex"].sub(_rep_phrase, out)

  # Pass 3: Single Arabic word rules (power-cut verbs in power context, MSA words, foreign dialectisms)
  power_ctx = _has_power_context(out, lex)

  def _rep_word(m):
    raw = m.group(0)
    if FRENCH_PREFIX_RE.match(raw) or not ARABIC_LETTER_RE.search(raw):
      return raw
    if power_ctx:
      pc_rep = _match_power_cut_verb(raw, lex)
      if pc_rep:
        changes.append({"code": "power_cut_verb", "from": raw, "to": pc_rep})
        return pc_rep
    hit = _match_word_rule(raw, lex)
    if not hit:
      return raw
    code, _, repl, clitic, _ = hit
    full_repl = (clitic + repl) if clitic and not repl.startswith(clitic) else repl
    changes.append({"code": code, "from": raw, "to": full_repl})
    return full_repl

  out = ARABIC_WORD_RE.sub(_rep_word, out)

  # Collapse accidental double spaces created around replacements (preserving newlines)
  out = re.sub(r" {2,}", " ", out)
  return out, changes


def fix_script(data, lexicon=None, script_path=None):
  """Return (fixed_data_copy, changes) after deterministically fixing text fields (never touches anim)."""
  lex = lexicon or load_lexicon()
  fixed = copy.deepcopy(data)
  all_changes = []

  def _apply_field(obj, key, label):
    if isinstance(obj.get(key), str) and obj[key]:
      new_val, ch = fix_text(obj[key], lexicon=lex)
      if ch:
        obj[key] = new_val
        for c in ch:
          all_changes.append({**c, "field": label})

  _apply_field(fixed, "topic", "topic")
  _apply_field(fixed, "caption", "caption")
  _apply_field(fixed, "tiktok_caption", "tiktok_caption")

  for idx, sc in enumerate(fixed.get("scenes", []), start=1):
    if not isinstance(sc, dict):
      continue
    _apply_field(sc, "title", f"scene {idx} title")
    _apply_field(sc, "voice", f"scene {idx} voice")
    _apply_field(sc, "hook_text", f"scene {idx} hook_text")
    _apply_field(sc, "screen", f"scene {idx} screen")
    _apply_field(sc, "takeaway", f"scene {idx} takeaway")
    if isinstance(sc.get("hook_i18n"), dict):
      ht_i18n = sc["hook_i18n"].get("hook_text")
      if isinstance(ht_i18n, dict) and isinstance(ht_i18n.get("derja"), str):
        ht_i18n["derja"], _ = fix_text(ht_i18n["derja"], lexicon=lex)
      vo_i18n = sc["hook_i18n"].get("voice")
      if isinstance(vo_i18n, dict) and isinstance(vo_i18n.get("derja"), str):
        vo_i18n["derja"], _ = fix_text(vo_i18n["derja"], lexicon=lex)

  return fixed, all_changes


def fix_file(path, write=True, lexicon=None):
  """Auto-fix a script.json file on disk (never touches anim). Returns (fixed_data, changes)."""
  p = Path(path)
  data = json.loads(p.read_text(encoding="utf-8"))
  fixed, changes = fix_script(data, lexicon=lexicon, script_path=p)
  if write and changes:
    p.write_text(json.dumps(fixed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
  return fixed, changes


# ------------------------------------------------------------------ reporting

def format_report(issues, label=""):
  """Format check_script() issues as a concise human-readable report."""
  head = f"Derja check ({label}): " if label else "Derja check: "
  if not issues:
    return f"{head}OK (0 issues)"
  errs = sum(1 for i in issues if i.get("severity") == "error")
  warns = len(issues) - errs
  lines = [f"{head}{errs} error(s), {warns} warning(s)"]
  for it in issues:
    tag = "ERROR" if it.get("severity") == "error" else "WARN"
    lines.append(f"  [{tag}:{it['code']}] {it['message']}")
  return "\n".join(lines)


def _particles_found(data, lex):
  if not isinstance(data, dict):
    return []
  corpus_parts = [str(data.get("topic", "")), str(data.get("caption", ""))]
  for sc in data.get("scenes", []):
    if isinstance(sc, dict):
      corpus_parts.extend([str(sc.get("title", "")), str(sc.get("voice", "")), str(sc.get("hook_text", ""))])
  norm_tokens = {_norm_ar(m.group(0)) for m in ARABIC_WORD_RE.finditer(" ".join(corpus_parts))}
  return [p for p in lex["tunisian_particles"] if _norm_ar(p) in norm_tokens]


def _portable_script_label(script_path, data=None):
  """Return a repo-relative / portable display path for derja_report.md (never leaks absolute machine paths)."""
  if not script_path:
    return str((data or {}).get("name", "unknown"))
  p = Path(script_path)
  try:
    return p.resolve().relative_to(REPO_ROOT).as_posix()
  except ValueError:
    pass
  if not p.is_absolute():
    return p.as_posix().lstrip("./") or p.name
  parts = p.parts
  if "videos" in parts:
    idx = len(parts) - 1 - parts[::-1].index("videos")
    return Path(*parts[idx:]).as_posix()
  if p.parent.name:
    return f"{p.parent.name}/{p.name}"
  return p.name


def write_derja_report(issues, report_path, script_path=None, fixes=None, data=None, lexicon=None):
  """Write a structured Markdown derja_report.md for a video folder."""
  lex = lexicon or load_lexicon()
  rp = Path(report_path)
  rp.parent.mkdir(parents=True, exist_ok=True)
  errs = [i for i in issues if i.get("severity") == "error"]
  warns = [i for i in issues if i.get("severity") != "error"]
  status = "PASS" if not errs else "FAIL"
  ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
  script_label = _portable_script_label(script_path, data=data)

  lines = [
      f"# Tunisian Derja Check Report — {status}",
      "",
      f"- **Script**: `{script_label}`",
      f"- **Checked**: {ts}",
      f"- **Summary**: {len(errs)} error(s), {len(warns)} warning(s)",
  ]
  if data is not None:
    found_p = _particles_found(data, lex)
    lines.append(f"- **Tunisian particles detected**: {', '.join(found_p) if found_p else '(none)'}")
  lines.append("")

  if fixes:
    lines.append("## Auto-fixes Applied")
    for f in fixes:
      lines.append(f"- `{f.get('field', '?')}` (`{f['code']}`): `{f['from']}` -> `{f['to']}`")
    lines.append("")

  if errs:
    lines.append("## Errors (blocks voice generation)")
    for e in errs:
      lines.append(f"- **[{e['code']}]** {e['message']}")
    lines.append("")

  if warns:
    lines.append("## Warnings")
    for w in warns:
      lines.append(f"- **[{w['code']}]** {w['message']}")
    lines.append("")

  if not errs and not warns:
    lines.append("All automated Tunisian Derja, STEG (`الستاغ`), and dialect checks passed with 0 issues.")
    lines.append("")

  lines.extend([
      "## Step 2 — Native Tunisian Review Checklist",
      "- Natural spoken Tunisian word order (sounds like a Tunisian electrician speaking to a neighbour).",
      "- Technical terms written in Arabic letters for TTS (`ديجونكتور، ديفرنسيال، بريز، طابلو، كليماتيزور، السخّان، الفريجيدار، الليد، البانوات، الفاز، النوتر، الأرض، الستاغ`) and in French Latin on screen.",
      "- Hook opener distinct from other same-day videos.",
      "",
  ])
  rp.write_text("\n".join(lines), encoding="utf-8")
  return rp


# ------------------------------------------------------------------ CLI

def _load_optional_config(cfg_path):
  if not cfg_path:
    return None
  p = Path(cfg_path)
  if not p.exists():
    return None
  try:
    return json.loads(p.read_text(encoding="utf-8"))
  except (OSError, ValueError):
    return None


def main(argv=None):
  ap = argparse.ArgumentParser(
      description="Lint & deterministically auto-fix script.json for Tunisian Derja purity and the permanent STEG rule."
  )
  ap.add_argument("scripts", nargs="+", help="Path(s) to script.json")
  ap.add_argument("--fix", action="store_true", help="Auto-fix STEG, MSA, and non-Tunisian dialect terms in place (anim untouched)")
  ap.add_argument("--strict", action="store_true", help="Exit 1 on any error or warning (default: exit 1 on errors)")
  ap.add_argument("--report", help="Write Markdown derja_report.md here (or 'auto' for <script_dir>/derja_report.md)")
  ap.add_argument("--config", help="Optional config.json path to also lint outro when language == 'derja'")
  ap.add_argument("--no-siblings", action="store_true", help="Skip same-day sibling hook opener check")
  ap.add_argument("--json", action="store_true", help="Output structured JSON")
  args = ap.parse_args(argv)

  cfg = _load_optional_config(args.config)
  lex = load_lexicon()
  all_results = {}
  exit_code = 0

  for sp in args.scripts:
    p = Path(sp)
    fixes = []
    data = None
    try:
      if args.fix:
        data, fixes = fix_file(p, write=True, lexicon=lex)
      else:
        data = json.loads(p.read_text(encoding="utf-8"))
      issues = check_script(data, script_path=p, config=cfg, check_siblings=not args.no_siblings, lexicon=lex)
    except (OSError, ValueError) as e:
      issues = [_issue("error", "read_error", sp, "", f"cannot read {sp}: {e}")]

    all_results[sp] = {"issues": issues, "fixes": fixes} if args.fix else issues
    has_err = any(i.get("severity") == "error" for i in issues)
    if has_err or (args.strict and issues):
      exit_code = 1

    if args.report:
      rpath = p.parent / "derja_report.md" if args.report == "auto" else Path(args.report)
      write_derja_report(issues, rpath, script_path=p, fixes=fixes, data=data, lexicon=lex)

    if not args.json:
      if fixes:
        print(f"Derja auto-fix ({sp}): applied {len(fixes)} fix(es)")
      print(format_report(issues, sp))

  if args.json:
    payload = all_results if len(args.scripts) > 1 else all_results[args.scripts[0]]
    print(json.dumps(payload, ensure_ascii=False, indent=2))
  return exit_code


if __name__ == "__main__":
  sys.exit(main())

# Upload Log & Pending Redo Queue

Tracks which videos from `output/` have already been uploaded vs. which need an audio/voice redo before upload.
Status tags are mirrored in `TOPICS.md` (`[UPLOADED]` vs `[NEEDS REDO]`).

---

## Uploaded (6 videos + 5 carousels — DONE)

### `output/2026-12-11/` (all 4 uploaded)
| # | Slug | Output MP4 | Script Path | Status |
|---:|---|---|---|---|
| 1 | `drouj_couloir` | `output/2026-12-11/drouj_couloir.mp4` | `videos/2026-12-11/drouj_couloir/script.json` | **UPLOADED** |
| 2 | `gaine_boites` | `output/2026-12-11/gaine_boites.mp4` | `videos/2026-12-11/gaine_boites/script.json` | **UPLOADED** |
| 3 | `kuzina_khotout` | `output/2026-12-11/kuzina_khotout.mp4` | `videos/2026-12-11/kuzina_khotout/script.json` | **UPLOADED** |
| 4 | `khyout_3b1b` | `output/2026-12-11/khyout_3b1b.mp4` | `videos/khyout_3b1b/script.json` | **UPLOADED** |

### `output/2026-12-13/` (2 uploaded: #1 & #5)
| # | Slug | Style | Output MP4 | Script Path | Status |
|---:|---|---|---|---|---|
| 1 | `ghaltat_bannaya` | `3b1b` | `output/2026-12-13/ghaltat_bannaya.mp4` | `videos/2026-12-13/ghaltat_bannaya/script.json` | **UPLOADED** |
| 5 | `coupure_steg_frigo` | `storybook-isometric` | `output/2026-12-13/coupure_steg_frigo_storybook-isometric.mp4` | `videos/2026-12-13/coupure_steg_frigo/script.json` | **UPLOADED** |

### `output/2026-12-15/` Uploaded Carousels (all 5 uploaded)
| # | Slug | Style | Output Folder (`slide_01..04.jpg`) | Script Path | Status |
|---:|---|---|---|---|---|
| 1 | `dhaw_wala_ma_qbal` | `bold-meme` | `output/2026-12-15/dhaw_wala_ma_qbal_bold-meme_frames/` | `videos/2026-12-15/dhaw_wala_ma_qbal/script.json` | **UPLOADED** |
| 2 | `chta_ytayyah_dhaw` | `bold-meme` | `output/2026-12-15/chta_ytayyah_dhaw_bold-meme_frames/` | `videos/2026-12-15/chta_ytayyah_dhaw/script.json` | **UPLOADED** |
| 3 | `dalle_wala_faux_plafond` | `chalk-cafe` | `output/2026-12-15/dalle_wala_faux_plafond_chalk-cafe_frames/` | `videos/2026-12-15/dalle_wala_faux_plafond/script.json` | **UPLOADED** |
| 4 | `chauffage_electrique_chta` | `soft-pastel-card` | `output/2026-12-15/chauffage_electrique_chta_soft-pastel-card_frames/` | `videos/2026-12-15/chauffage_electrique_chta/script.json` | **UPLOADED** |
| 5 | `salon_tv_prises_propre` | `photo-overlay` | `output/2026-12-15/salon_tv_prises_propre_photo-overlay_frames/` | `videos/2026-12-15/salon_tv_prises_propre/script.json` | **UPLOADED** |

---

## Pending Redo (11 videos in `output/2026-12-13/` — DO NOT UPLOAD YET)

*Do not re-voice or rebuild until the user gives the go-ahead. When redoing, keep existing animation clips (`clips/`) and redo body/script `voice` cleanly in one consistent ElevenLabs voice (`rLV8Kl2ZMHc6XGR1u7PE`), plus verify `assets/outro_voice.wav` matches the same voice.*

| # | Slug | Style | Output MP4 | Known Issues (verified on disk) |
|---:|---|---|---|---|
| 2 | `kifech_tekhtar_electricien` | `swiss-poster` | `output/2026-12-13/kifech_tekhtar_electricien_swiss-poster.mp4` | Latin French + heavy Tashkeel in body `voice` (scenes `1..5`); untrimmed dead-air gaps; outro voice is Google `Koda` vs ElevenLabs body |
| 3 | `prises_jardin_exterieur` | `blueprint-schematic` | `output/2026-12-13/prises_jardin_exterieur_blueprint-schematic.mp4` | Latin French + heavy Tashkeel in body `voice` (scenes `1..5`); untrimmed dead-air gaps; outro voice mismatch |
| 4 | `parafoudre_surtension` | `marker-whiteboard` | `output/2026-12-13/parafoudre_surtension_marker-whiteboard.mp4` | Latin French + heavy Tashkeel in body `voice` (scenes `1..5`); untrimmed dead-air gaps; outro voice mismatch |
| 6 | `eclairage_led_maison` | `keynote-dark` | `output/2026-12-13/eclairage_led_maison_keynote-dark.mp4` | **Stale pre-`الستاغ` WAVs** (scenes `2, 5` still speak `STEG`); **mixed providers** (scene `0` ElevenLabs + scenes `1..5` Google `Koda`); Latin French + heavy Tashkeel in scenes `1..5`; untrimmed dead-air gaps |
| 7 | `renovation_dar_qdima` | `transit-map` | `output/2026-12-13/renovation_dar_qdima_transit-map.mp4` | Latin French + heavy Tashkeel in body `voice` (scenes `1..5`); untrimmed dead-air gaps; outro voice mismatch |
| 8 | `chauffe_eau_securite` | `halftone-dossier` | `output/2026-12-13/chauffe_eau_securite_halftone-dossier.mp4` | **Stale pre-`الستاغ` WAV** (scene `3` still speaks `STEG`); Latin French + heavy Tashkeel in body `voice` (scenes `1..5`); untrimmed dead-air gaps; outro voice mismatch |
| 9 | `panneaux_solaires_steg` | `paper-cutout` | `output/2026-12-13/panneaux_solaires_steg_paper-cutout.mp4` | **Stale pre-`الستاغ` WAVs** (scenes `1, 4` still speak `STEG`); Latin French + heavy Tashkeel in body `voice` (scenes `1..5`); untrimmed dead-air gaps; outro voice mismatch |
| 10 | `portail_interphone_gaine` | `screencast-zoom` | `output/2026-12-13/portail_interphone_gaine_screencast-zoom.mp4` | Latin French + heavy Tashkeel in body `voice` (scenes `1..5`); untrimmed dead-air gaps; outro voice mismatch |
| 11 | `qbal_tasqir_hyoot` | `paper-cutout` | `output/2026-12-13/qbal_tasqir_hyoot_paper-cutout.mp4` | Legacy Google `Koda` voice (scenes `0..5`) instead of ElevenLabs; Latin French + heavy Tashkeel in all scenes `0..5`; older hook (`stop_doing` instead of clean Derja `pattern_interrupt`); untrimmed dead-air after outro re-mux |
| 12 | `haddar_darek_mostaqbel` | `transit-map` | `output/2026-12-13/haddar_darek_mostaqbel_transit-map.mp4` | **`fake` silent WAVs** on scenes `4, 5`; mixed Google `Koda` (`0..3`) + `fake` (`4..5`); Latin French + heavy Tashkeel in all scenes `0..5`; older hook (`countdown_3`); untrimmed dead-air after outro re-mux |
| 13 | `compteur_steg_puissance` | `screencast-zoom` | `output/2026-12-13/compteur_steg_puissance_screencast-zoom.mp4` | **`fake` silent WAVs on ALL scenes `0..5`**; **stale pre-`الستاغ` stamps** on scenes `1, 4, 5`; Latin French + heavy Tashkeel in all scenes `0..5`; older hook (`price_shock`); untrimmed dead-air after outro re-mux |

---

## 4-Point Audio QA Checklist (Mandatory Before Marking Any Video Ready to Upload)

Every redo and every future video MUST pass ALL 4 checks before moving to **Uploaded**:

1. **Clean voice-over script & single consistent voice:**
   - Rewrite every `voice` line in authentic spoken Tunisian Derja with French technical terms written in **Arabic letters** (e.g. `ديجونكتور، ديفرنسيال، بريز، طابلو، كليماتيزور، السخّان، الفريجيدار، الليد، البانوات، الفاز، النوتر، الأرض، إلكتريسيان، الستاغ`), **zero Latin words in `voice`**, and **no full Tashkeel clutter**.
   - Voice every scene + `assets/outro_voice.wav` with **one consistent ElevenLabs voice** (`rLV8Kl2ZMHc6XGR1u7PE`, `"tts": {"order": ["elevenlabs"]}`) — never mix Google `Koda` and ElevenLabs inside the same video.
2. **Zero stale `STEG` pronunciations:**
   - Confirm `script.json` uses **`الستاغ`** everywhere in `voice`/`title`/`hook_text`/`caption` (`shorts.py check --strict` = 0 issues), AND verify every `work/voice_*.stamp.json` `"text"` matches the current `script.json` `"voice"` with **zero stale `"STEG"` strings** (force-revoice any scene whose text was updated so no cached WAV still says `S-T-E-G`).
3. **Zero missing, silent, or `fake` scenes:**
   - Inspect every `work/voice_*.stamp.json` and `assets/outro_voice.stamp.json`: **0 `"fake"` stamps**.
   - Check `ffprobe` duration and `volumedetect` on every individual scene WAV: confirm real non-silent speech (`mean_volume > -35 dB`, reasonable duration matching word count) and audio-spot-check rendered scenes.
4. **Zero empty dead-air / silent gaps:**
   - Run `python3 shorts.py trim <script> --style <style> --replace` (or verify with `ffmpeg silencedetect`) so there are no awkward silent gaps or over-padded empty seconds without speech anywhere in the final MP4, and confirm `max_volume <= -1.0 dB` (no clipping).

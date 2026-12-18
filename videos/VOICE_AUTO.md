# Automatic voice for all the videos (ElevenLabs API)

One command generates the voice for every scene (and the outro, once), syncs the captions to the words,
and builds the final videos. Run it on your laptop (the work cloudtop has no internet access to ElevenLabs).

## 1. Get the key and the voice (5 min, one time)
1. https://elevenlabs.io, then profile (bottom left), **API Keys**, **Create API key**. Copy it.
   - You need the **Starter** plan ($6) for commercial use. The free plan works for testing.
2. **Voices**: pick (or clone) the voice you want, open it, then **Copy voice ID**.
3. Put the voice ID in `config.json`, in place of `PUT_VOICE_ID_HERE`.

## 2. Run (all 6 videos)
Mac / Linux:
```
cd electrician_shorts
export ELEVENLABS_API_KEY="sk_..."
python3 shorts.py batch videos/tableau_3b1b/script.json videos/khyout_3b1b/script.json videos/ard_3b1b/script.json videos/differentiel_3b1b/script.json videos/brizat_3b1b/script.json videos/climatiseur_3b1b/script.json
```
Windows (PowerShell):
```
cd electrician_shorts
$env:ELEVENLABS_API_KEY="sk_..."
python shorts.py batch videos/tableau_3b1b/script.json videos/khyout_3b1b/script.json videos/ard_3b1b/script.json videos/differentiel_3b1b/script.json videos/brizat_3b1b/script.json videos/climatiseur_3b1b/script.json
```
The results: `videos/<video>/<video>.mp4` (6 videos, ~30–40 s each). It uses about 2,500 credits in total.

## 3. If a word sounds wrong
Change the text of that scene in `videos/<video>/script.json` (for example write the French word in
Latin letters, "disjoncteur"), delete `videos/<video>/work/voice_NN.wav` (NN = scene number − 1, 00 is the first
scene), then rerun the same command. Only that line gets regenerated.
To redo every voice: add `--force`.

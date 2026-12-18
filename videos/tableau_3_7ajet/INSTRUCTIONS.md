# Video: 3 حاجات على طابلو الضو

Ready to go: the script, captions, titles, outro, the Facebook caption and the edit.
What's left for you: the 6 voice lines (and the outro once), 6 Veo clips, running one command, and the upload.
Count about 30–40 minutes the first time.

The facts in the video are: panel near the entrance; never in the bathroom, above the sink, or shut away
in a locked cupboard; breakers between 1 m and 1.80 m from the floor; leave about 20% of the space free.
These come from the French NF C 15-100 rules. You're the electrician, so check they match what you
actually do in Tunisia, and tell me if anything needs changing before you record.

---

## Step 0. One-time setup on your laptop (10 min, only the first time)

1. Clone the repository onto your laptop:
   ```
   git clone https://github.com/Sigm0oid/tiktok-automation.git ~/electrician_shorts
   ```
   (Or copy/zip the folder however you like.)
2. Install Python 3 and ffmpeg:
   - Mac: `brew install python ffmpeg`
   - Windows: `winget install Python.Python.3.12 Gyan.FFmpeg`, then close and reopen the terminal.
3. Check that it works: `ffmpeg -version` and `python3 --version` should both print a version.
4. In the folder: `cp config.example.json config.json` (you don't need to change anything in it for this video).

---

## Step 1. Voice over in ElevenLabs (10 min)

1. Open https://elevenlabs.io and log in, then go to **Text to Speech**.
2. Settings (right-hand panel):
   - Voice: your cloned voice, or a male Arabic voice you like.
   - Model: **Eleven Multilingual v2**
   - Speed 1.05 · Stability 45% · Similarity 85% · Style 25%
3. Paste the **first line only** below, click **Generate**, listen, then **Download** (mp3).
4. Rename the file **exactly** as shown and put it in
   `electrician_shorts/videos/tableau_3_7ajet/voice_in/`
5. Do the same for every line.

| File | Paste this text |
|---|---|
| `01.mp3` | ثلاثة حاجات لازم تعرفهم على طابلو الضو، قبل ما تبدا الإنستالاسيون في دارك. |
| `02.mp3` | الأولى: البلاصة. حطّو قريب من باب الدار، في بلاصة تشوفها و توصلها بالساهل. |
| `03.mp3` | ما تحطّوش في بيت البانو، و لا فوق البيلة، و ما تخبّيهش في خزانة مسكّرة. |
| `04.mp3` | الثانية: العلو. الديجونكتورات لازم يكونو بين متر و متر و ثمانين من القاعة، باش أي واحد في الدار يوصلهم. |
| `05.mp3` | الثالثة: القدّ. احسب الديجونكتورات الكل، و زيد عليهم عشرين في المية بلاصة فارغة. |
| `06.mp3` | هكا نهار اللي تزيد كليماتيزور ولا سخّان، تلقى وين تركّبو، و ما تبدّلش الطابلو الكل. |

**Outro (only once, it gets reused in every video):** save it as `electrician_shorts/assets/outro.mp3`

> و إذا تحب استشارة محترفة، كلّم محمد على خمسة و خمسين، تسعة و ثلاثين، صفر ثلاثة، واحد و خمسين. ولا ابعثلنا في الإنبوكس متاع الصفحة.

Tips:
- If a word comes out wrong (French words like ديجونكتور especially), try writing it in Latin letters
  (disjoncteur) or with more vowel marks, and generate again.
- If you don't like the result, click Generate again. The free plan has 10 min, enough for many tries.
- You don't need to remove the pauses, the script does it.

---

## Step 2. Clips in Google Flow (15 min)

1. Open https://labs.google/flow, then **New project**.
2. Settings: **Veo 3.1 Lite** (cheapest) · aspect **9:16 (portrait)** · 1 output per prompt to save credits.
3. Paste prompt 1, Generate, and if you like it, **Download** (mp4, 720p is enough).
4. Rename the file exactly as shown and put it in `electrician_shorts/library/tableau/`
5. Same for the other 5. The clip's own sound is dropped automatically, no need to worry about it.

| File | Prompt (paste as is) |
|---|---|
| `01_hook.mp4` | Vertical 9:16 realistic smartphone video. A Tunisian electrician's hands open the white plastic door of a home electrical distribution panel mounted on a white painted wall, revealing neat rows of circuit breakers. Slow push-in, soft daylight, shallow depth of field. No text, no logos. |
| `02_entree.mp4` | Vertical 9:16 realistic video. The entrance hallway of a modern Tunisian apartment: front door, ceramic tile floor, white walls, and a small white electrical panel mounted on the wall right next to the door at chest height. Slow camera glide from the door toward the panel. Natural light. No text, no people. |
| `03_ghalta.mp4` | Vertical 9:16 realistic video. A small bathroom with white tiles, a shower running and water splashing, steam in the air; next to the shower an electrical breaker panel is wrongly installed on the wet wall, water droplets on its cover. Dramatic, slightly dark lighting. No text. |
| `04_3olw.mp4` | Vertical 9:16 realistic video. An electrician pulls a yellow tape measure from the tiled floor up a white wall to the bottom of a wall-mounted electrical panel, close-up on the tape. Steady handheld camera, bright daylight. No text, no logos. |
| `05_9add.mp4` | Vertical 9:16 realistic close-up of an open residential breaker panel: two rows of white circuit breakers with a few empty slots covered by blank white filler plates. Slow pan from left to right, crisp detail, soft light. No text, no brand names. |
| `06_zyada.mp4` | Vertical 9:16 realistic close-up. An electrician's hands clip a new white circuit breaker onto the DIN rail in an empty slot of a home electrical panel and tighten the screw with a screwdriver. Shallow depth of field, warm light. No text, no logos. |

If a clip comes out bad (wrong panel, deformed hands, text in the image), generate it again.
Filming it yourself on a job also works: shoot it vertical and give it the same file name.

---

## Step 3. Build the video (1 command, 1–2 min)

In a terminal, inside the `electrician_shorts` folder:

```
python3 shorts.py make videos/tableau_3_7ajet/script.json
```

- If it says a file is missing, it shows the exact name and folder. Add it and run again.
- The result: `videos/tableau_3_7ajet/tableau_3_7ajet.mp4`
- Watch it all the way through on your phone. If something's off (a word, a clip), fix the file and run the
  command again; it only redoes what changed. To redo the voice: add `--force`.

---

## Step 4. Upload to Facebook (5 min)

1. Open https://business.facebook.com, choose the page, then **Create Reel** (or from the page: **Reel**).
2. Upload `tableau_3_7ajet.mp4`.
3. Description: copy this:

   ```
   3 حاجات لازم تعرفهم على طابلو الضو قبل ما تبدا الإنستالاسيون ⚡

   تحب استشارة محترفة؟ كلّم محمد على 55 39 03 51 ولا ابعثلنا في الإنبوكس.

   #كهرباء #تونس #طابلو #electricite #tunisie #tableau_electrique
   ```
4. Cover: pick a frame with the title "طابلو الضو: 3 حاجات".
5. Publish, or **Schedule** for the evening (19:00–21:00 Tunisian time gets the most views).

When you have the ElevenLabs API key and the Facebook token, steps 1 and 4 become automatic too.

---

## Note on the original source
The idea comes from @jamalco86 (نصائح البناء مع جمال), but the script and the clips are new and nothing from
his video is reused, so you don't need his permission. Still, if you want to thank or credit him, his
contact is in contact.md.

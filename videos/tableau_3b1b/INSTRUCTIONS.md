# Video: 3 حاجات على طابلو الضو, 3Blue1Brown style

Everything visual is already done: the 6 animated scenes are in `library/tableau_3b1b/` (rendered
with `tools/anim_3b1b.py`), along with the titles, captions, the dark outro and the Facebook caption.
**No Veo and no clips to download for this one.**

`preview_no_voice.mp4` in this folder shows the animation (no voice; the timing will follow your voice).

## What's left for you (~15 min)

### 1. The voice (ElevenLabs)
The text is exactly the same as the `tableau_3_7ajet` video.
- If you've already recorded it: copy the `videos/tableau_3_7ajet/voice_in/` folder into
  `videos/tableau_3b1b/voice_in/`.
- If not: follow Step 1 in `videos/tableau_3_7ajet/INSTRUCTIONS.md` (01.mp3 … 06.mp3, plus
  `assets/outro.mp3` if it isn't there yet), and save the files to `videos/tableau_3b1b/voice_in/`.

### 2. Build the video
```
python3 shorts.py make videos/tableau_3b1b/script.json
```
The result: `videos/tableau_3b1b/tableau_3b1b.mp4`. Watch it on your phone.

### 3. Upload to Facebook
Same as Step 4 in `videos/tableau_3_7ajet/INSTRUCTIONS.md` (the description is the same).

## To change the animation
Tell me what to change (a colour, a scene, the speed) and I'll re-render the clips. If you want to do it yourself:
`python3 tools/anim_3b1b.py library/tableau_3b1b` (needs `pip install pycairo`).

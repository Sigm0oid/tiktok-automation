# Templates (trimmed)

Reusable seekable HyperFrames scenes used by the retained MotionForge styles. Each folder has `index.html`, `params.json`, and `preview.gif`.

Scaffold one into a project:

```bash
.agents/skills/motionforge/engines/hyperframes/scripts/new-scene.sh my-scene \
  --template <name> --params values.json
```

| Template | Purpose | Used by |
|---|---|---|
| `kinetic-title` | One to three lines building word by word with accent styling | `swiss-poster`, `blueprint-schematic`, `keynote-dark` |
| `stat-counter` | Counting number with optional progress ring, label, and source line | `swiss-poster`, `keynote-dark` |
| `checklist-reveal` | Title plus items sliding in one by one with drawn check marks | `marker-whiteboard` |
| `browser-window` | Framed screenshot with tilt, scroll, guided zoom, and highlight box | `screencast-zoom` |
| `phone-ui` | Mobile screen rising in with scroll and tap highlight | `screencast-zoom` |
| `word-captions` | Word-synced captions highlighting the spoken word | shared across styles |
| `cover-still` | 1080×1920 cover layout inside the 3:4 safe crop band | shared across styles |

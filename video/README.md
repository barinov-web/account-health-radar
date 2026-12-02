# Walkthrough video

How `site/video/walkthrough.mp4` was made. All steps run on a laptop.

1. `script.json`: the narration, one sentence group per scene (`tts` holds a spelling hint for the voice where needed; the subtitles show `text`).
2. `tts.py`: voices each scene with ElevenLabs (premade voice "Eric", model `eleven_multilingual_v2`) and saves the character timings used for the subtitles and for timing the clicks.
3. `capture.py`: opens the demo in headless Chromium and records each scene as screen frames; the cursor moves to each thing when the narration names it.
4. `assemble.py`: turns the frames into 1080p video, places the narration at the start of each scene, normalises loudness and burns in subtitles (ffmpeg).

```bash
cd video
python3 -m http.server 8778 -d ../site &      # or use the live demo (default)
ELEVENLABS_API_KEY=... python3 tts.py cjVigY5qzO86Huf0OWal
DEMO_URL=http://127.0.0.1:8778/ python3 capture.py dur.json   # dur.json: seconds per scene (narration + pause)
CRF=30 python3 assemble.py dur.json walkthrough.mp4 --audio
```

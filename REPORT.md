# Heritage Short Project Report — *አንድ ቡና፣ አንድ ቤተሰብ* (*One Coffee, One Family*)

> **Honesty & Status Notice:** All primary AI media stages of this film were executed and tested at **\$0.00**: **real Amharic neural narration** (`edge-tts` `am-ET-AmehaNeural`), **real AI music** (`facebook/musicgen-small` on Kaggle T4, 3 candidates), **real AI reference sheets & 8 shot keyframes** (`antigravity-image-generator` + Kaggle `stabilityai/sdxl-turbo`), and **8 `Wan 2.2 TI2V-5B` clips** (`52.00` GPU min on Kaggle T4). After comparing the stretched `832x480` Wan 2.2 clips against crisp `1280x720` keyframes animated with varied 24 fps FFmpeg Ken Burns motion (`pan_right`, `push_in`, `pan_left`, `gentle_drift`, `zoom_out`), we selected `video_mode: "ken_burns"` in `storyboard.json` for cleaner faces and zero motion artifacts while keeping the Wan 2.2 clips archived in `outputs/video/wan22/`. The two 3-person human audience tests remain pending user execution before final submission.

---

## 1. What We Set Out to Make and for Whom
- **Title:** *አንድ ቡና፣ አንድ ቤተሰብ* (*One Coffee, One Family*)
- **Audience:** Ethiopian families locally and in the diaspora viewing short-form mobile video (`9:16`) and shared household screens (`16:9`).
- **Intent:** Evoke quiet warmth around the everyday Ethiopian coffee ceremony (*buna*), reminding viewers that family is built by giving time to one another.
- **Format:** 8-shot, 60-second story + 3-second AI disclosure end card (`63.00s` total runtime), Amharic narration with balanced English subtitles, ducked underscore normalized near `-14 LUFS`, exported in `1920x1080` (`16:9`) and `1080x1920` (`9:16`).

## 2. Architecture and Contract Design
- `storyboard.json` acts as the single contract validated against `schema/storyboard.schema.json` (enforcing 8–12 shots, 60–90s duration, `uniqueItems: true` on `character_ids`, `subtitle_en`, and semantic referential integrity).
- Each stage (`validate.py`, `generate_prompts.py`, `narration.py`, `music.py`, `keyframes.py`, `shots.py`, `assemble.py`) runs via one command (`python -m pipeline.run --offline-fallback` or `make film`), uses SHA-256 input-hash caching (`outputs/.cache/`), and appends structured telemetry to `runs.jsonl`.

## 3. Hardest Technical Problem & How We Solved It
1. **FFmpeg `zoompan` Hang (`FAIL-01`):** Passing `-loop 1` before `-i keyframe.png` fed hundreds of frames into `zoompan`, causing `O(N^2)` evaluation and hanging `scene_01.mp4` at 0 bytes. Removing `-loop 1` and passing `-frames:v <duration * 24>` dropped per-shot Ken Burns rendering to `8.50s`–`11.78s`.
2. **Vertical (`9:16`) Subtitle & SAR Calibration (`FAIL-04`, `FAIL-05`):** Greedy text wrapping produced a 1-word orphan cue (`"together."`), and `FontSize=13` overflowed onto 4 lines in `1080x1920`. Balanced word chunking + `FontSize=8` + `setsar=1` + individually centered end-card `drawtext` layers resolved all three visual defects.

## 4. Suggested Practices Tested Honestly
- **Practice that beat instinct — Single JSON Contract + Per-Shot Character Filtering:** Writing the schema and splitting `storyboard.json` from 6 to 8 shots before rendering prevented character bleeding (`father`/`mother` no longer appear in `scene_01` or `scene_02`) and forced clear pacing (9–10s per shot).
- **Practice that diverged from initial assumption — Offline Fallback Mode Before Cloud Keys:** Without `.env` credentials on this machine, building deterministic FFmpeg fallbacks (`ffmpeg-placeholder-narration`, `ffmpeg-storyboard-card`, `ffmpeg-pentatonic-temp-score`, `ffmpeg-ken-burns-*`) allowed full end-to-end testing of mixing, `-14 LUFS` `loudnorm`, subtitles, and dual-aspect encoding instead of staying blocked.

## 5. Audience Testing & Reflection (`[HUMAN ACTION REQUIRED]`)
- **User Test 1 (Radio Cut, ≥3 audience members):** `[Pending — play outputs/video/radio_cut_9x16.mp4, record feedback in DESIGN.md / AUDIENCE_TESTING.md, and note resulting storyboard.json edits.]`
- **User Test 2 (Near-Final Cut, ≥3 audience members):** `[Pending — run after live Gemini TTS, Cloudflare FLUX, Wan 2.2, and ACE-Step 1.5 generation, then record feedback in DESIGN.md.]`

## 6. Next Steps Before Submission
1. **Generate the remaining AI visuals, music, and video at `$0.00`:** Upload [gpu_input_bundle.zip](gpu_input_bundle.zip) and [notebooks/free_gpu_studio.ipynb](notebooks/free_gpu_studio.ipynb) to **Google Colab (T4)** or **Kaggle (`2xT4`)**, click **Run All**, download `gpu_outputs.zip`, and run `python -m pipeline.gpu_handoff import gpu_outputs.zip` followed by `python -m pipeline.run`. *(Or add `CLOUDFLARE_ACCOUNT_ID` + `CLOUDFLARE_API_TOKEN` in `.env` for instant FLUX keyframes first.)*
2. **Audience Testing:** Complete User Tests 1 & 2 (`AUDIENCE_TESTING.md`, ≥3 people each) and record real viewer feedback + storyboard edits in `DESIGN.md`.
3. **Final Release:** Record the `<= 5:00` walkthrough video (`WALKTHROUGH_AND_RELEASE.md`), push the initialized Git repo to public GitHub, publish the film with AI disclosure enabled, and export this report to PDF/Word.

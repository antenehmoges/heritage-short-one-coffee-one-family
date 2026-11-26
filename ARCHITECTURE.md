# Architecture

## 1. Contract-First Design (`storyboard.json`)
Every stage reads [storyboard.json](storyboard.json) (validated against [storyboard.schema.json](schema/storyboard.schema.json)) and writes deterministic artifacts into `outputs/`. No prompts, durations, seeds, or subtitles are hardcoded inside stage scripts.

```text
storyboard.json
   │
   ▼
[1. validate.py] ──► JSON Schema Draft 2020-12 + unique IDs + character_ids ref check + duration sum
   │
   ▼
[2. generate_prompts.py] ──► Per-shot character-consistent prompts (outputs/prompts/*.json)
   │
   ├──► [3. narration.py] ──► outputs/audio/narration/<shot>.wav (Gemini TTS / local fallback)
   ├──► [4. music.py]     ──► outputs/audio/music/score.wav (ACE-Step 1.5 / local fallback)
   └──► [5. keyframes.py] ──► Reference sheets + shot PNGs (Cloudflare FLUX / local fallback)
                                 │
                                 ▼
                           [6. shots.py] ──► 24 fps H.264 clips (Wan 2.2 TI2V-5B / Ken Burns zoompan)
                                 │
                                 ▼
                           [7. assemble.py] ──► subtitles.srt + sidechain ducking + 2-pass loudnorm
                                                + 3s AI end card ──► final_16x9.mp4 & final_9x16.mp4
```

## 2. Incremental Caching (`outputs/.cache/*.json`)
Each stage uses `CacheManager` in [common.py](pipeline/common.py) to store a SHA-256 digest of all inputs relevant to each item (`shot_id` or `score` or `final_bundle`):
- **Prompts:** hash of the constructed prompt object.
- **Narration:** hash of `(shot_id, narration, language, narration_style, voice, model, duration_seconds)`.
- **Keyframes:** hash of `(final_image_prompt, seed, model, assigned_ref_hashes)`. Notice that regenerating a character reference sheet invalidates only the shots that include that `character_id`.
- **Moving shots:** hash of `(source_file_sha256, using_wan, duration_seconds, motion_type, motion_prompt, seed)`.
- **Assembly:** hash of `subtitles.srt`, `score.wav`, all narration WAVs, all shot MP4s, and `end_card`.

On any re-run, if the computed hash matches `outputs/.cache/<stage>.json` **and** the output file exists on disk, the stage skips execution, logs `cache_hit: true` to `runs.jsonl`, and moves on. Editing one shot's narration or `image_prompt` regenerates only that shot and re-assembles the final edit.

## 3. Character Consistency Strategy
1. `storyboard.json` defines canonical character descriptions (`father`, `mother`, `child`) and assigns `character_ids` explicitly per shot.
2. `generate_prompts.py` injects **only** the descriptions of characters present in that shot (e.g., `scene_01` has `[]`, `scene_02` has `["child"]`), preventing character bleeding across scenes.
3. `keyframes.py` generates character reference sheets (`ref_father.png`, `ref_mother.png`, `ref_child.png`) first and conditions shot cache hashes on those reference files.

## 4. Retry, Fallback, and Secrets Handling
- **Retries:** `retry_call` wraps all external HTTP calls (`Gemini TTS`, `Cloudflare Workers AI`) with 3 attempts and exponential backoff (`1.5s`, `3.0s`).
- **Graceful Degradation:**
  - `shots.py` automatically detects Wan 2.2 TI2V-5B clips in `outputs/video/wan22/<shot_id>.mp4`. If absent (e.g. GPU quota exhausted), it renders varied 24 fps FFmpeg `zoompan` Ken Burns motion (`push_in`, `zoom_out`, `pan_right`, `gentle_drift`).
  - `--offline-fallback` enables deterministic FFmpeg placeholders for narration, music, and storyboard slates so a clone can verify the full pipeline end-to-end without cloud keys.
- **Secrets:** API keys live only in `.env` (git-ignored) and are read at runtime via `load_env()`. Keys are never written to `storyboard.json`, `outputs/`, or `runs.jsonl`.

## 5. Audio Mixing & Delivery Specification
- **Subtitles:** Generated in `outputs/video/subtitles.srt`, wrapped to `<= 40` characters per line and `<= 2` lines per cue, burned inside the bottom safe area (`MarginV=38` for 9:16, `MarginV=22` for 16:9).
- **Ducking:** `sidechaincompress=threshold=0.02:ratio=6:attack=300:release=1500` lowers the score bed cleanly whenever narration is active.
- **Loudness:** Two-pass FFmpeg `loudnorm` targeting `-14 LUFS`, `-1.0 dBTP` true peak, `LRA=11`.
- **Delivery:** Constant 24 fps H.264 (`yuv420p`) + 48 kHz AAC (`192k`) in both `1920x1080` (`16:9`) and `1080x1920` (`9:16`), ending with a 3-second visible AI-disclosure end card.

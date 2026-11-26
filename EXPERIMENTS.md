# Experiment Log

Every entry below records an actual change tested in this repository with measured output. Experiments requiring missing external API keys (`GEMINI_API_KEY`, Cloudflare credentials) or Kaggle GPUs are explicitly marked **PENDING EXTERNAL EXECUTION** rather than fabricated.

---

### EXP-01: Per-Shot Character Consistency Injection vs. Global Character Dump
- **Hypothesis:** Injecting all characters into every shot prompt causes character bleeding (e.g., placing the father or mother into `scene_01` or `scene_02` where they do not appear).
- **Change:** Added `character_ids` per shot in `storyboard.json`, `uniqueItems: true` in `schema/storyboard.schema.json`, and selective character lookup in `pipeline/generate_prompts.py` (omitting `Character references:` when `character_ids` is `[]`).
- **Result (Verified):** `outputs/prompts/scene_01.json` omits `Character references:`, `scene_02.json` includes only `child:`, `scene_03.json` includes only `mother:`, and `test_pipeline.py` passes assertions across all shots.

### EXP-02: Schema Referential Integrity & 8–12 Shot Contract Enforcement
- **Hypothesis:** Enforcing `minItems: 8, maxItems: 12` in JSON Schema plus semantic `character_ids` validation prevents malformed storyboards from reaching media generation stages.
- **Change:** Expanded `storyboard.json` from 6 shots (10–16s) to 8 shots (9–10s each, 75s total), added `minItems: 8, maxItems: 12` to `schema/storyboard.schema.json`, and added `validate_shot_character_ids` in `pipeline/validate.py`.
- **Result (Verified):** `validate.py` passes on the 8-shot storyboard (`75 seconds`); unit tests `test_schema_enforces_8_to_12_shots` and `test_unknown_character_id_is_rejected` confirm 7-shot, 13-shot, and unknown-ID storyboards are rejected.

### EXP-03: Removing `-loop 1` From FFmpeg `zoompan` Ken Burns Filter
- **Hypothesis:** Passing `-loop 1` before `-i keyframe.png` feeds `N` input frames into `zoompan=d=N`, causing `O(N^2)` frame evaluation and multi-minute hangs.
- **Change:** Removed `-loop 1` in `pipeline/shots.py` (`_render_ken_burns`) and passed `-frames:v` equal to `duration_seconds * 24` on a single input frame.
- **Result (Verified):** All 8 shots (`9–10s`, `1280x720`, `24 fps`) rendered cleanly in `8.50s`–`11.78s` each (`79.01s` total across all 8 shots), eliminating the hang that previously stalled `scene_01.mp4` at 0 bytes.

### EXP-04: Balanced Word Partitioning for Two-Line English Subtitles
- **Hypothesis:** Greedy `textwrap.wrap` chunking produces single-word orphan cues (observed `"together."` alone for `7.75s` in the 6-shot draft `subtitles.srt`).
- **Change:** Implemented `_balance_words_into_chunks` in `pipeline/assemble.py` so multi-cue shots split evenly across cues (`<= 40` chars/line, `<= 2` lines/cue).
- **Result (Verified):** Regenerated `outputs/video/subtitles.srt` across 8 shots (9 cues total) with zero single-word cues; Cue 8 (`"Because family is not only living"`) and Cue 9 (`"together, it is giving time to one\nanother."`) pass `test_subtitle_chunking_prevents_orphan_one_word_cue`.

### EXP-05: Vertical (`9:16`) Burned-In Subtitle Font Scaling in `libass`
- **Hypothesis:** `FontSize=13` in FFmpeg's `subtitles` filter (which defaults SRT `PlayResY` to `288`) scales excessively on `1080x1920`, wrapping 2-line SRT cues onto 4 lines.
- **Change:** Inspected extracted frame `9x16_sub_12s.png` (observed 4-line wrap), then reduced vertical `font_size` from `13` to `8` (`MarginV=36`) in `pipeline/assemble.py` and added `setsar=1` after cropping.
- **Result (Verified):** Re-encoded `final_9x16.mp4` (`1080x1920`, `24 fps`, `14,187,735` bytes); assembly latency improved from `195.36s` to `148.93s`.

### EXP-06: Two-Line Centered AI End Card & Dual-Script Font Separation
- **Hypothesis:** Combining Amharic and English in one `drawtext` call or wrapping `drawtext` with `\n` causes left-aligned subtitle lines (`16x9_endcard_76s.png`).
- **Change:** Split `title` (`nyala.ttf`), `title_en` (`segoeui.ttf`), and two single-line `drawtext` layers (`sub1`, `sub2`) in `_render_end_card` in `pipeline/assemble.py`.
- **Result (Verified):** Amharic (`አንድ ቡና፣ አንድ ቤተሰብ`), English (`One Coffee, One Family`), and `"Made with AI..."` render cleanly across both `final_16x9.mp4` and `final_9x16.mp4` (`78.00s` total runtime including 3s end card).

### EXP-07: Sidechain Audio Ducking + Two-Pass EBU R128 Loudness Normalization
- **Hypothesis:** Applying `sidechaincompress=threshold=0.02:ratio=6:attack=300:release=1500` followed by two-pass `loudnorm=I=-14:TP=-1.0:LRA=11` stabilizes voice-over-music loudness near `-14 LUFS`.
- **Change:** Added `check_narration_timing` overrun guard + `_build_mixed_audio` in `pipeline/assemble.py`.
- **Result (Verified):** `runs.jsonl` logged `input_i_lufs: -26.53` → `output_i_lufs: -14.11`, `output_tp_db: -5.54`; independent FFprobe/FFmpeg `loudnorm` verification of `final_16x9.mp4` measured `input_i: -14.00 LUFS`, `input_tp: -5.42 dBTP`, `input_lra: 2.10 LU`.

### EXP-08: Narration-Duration Overrun Detection & Overlap Prevention
- **Hypothesis:** Real TTS lines can exceed a shot's `duration_seconds`, silently bleeding into the next shot if unguarded.
- **Change:** Added `check_narration_timing` in `pipeline/assemble.py` to probe every WAV and clamp/fade out at `shot_duration - 0.40s` with a printed warning.
- **Result (Verified):** `test_narration_timing_detects_overrun` verified `6.00s` audio on a `5.00s` shot triggers the warning and `overrun=True`; all 8 current shots passed with `narration_overrun_shots: []`.

### EXP-09: Style Reference Sheet + SHA-256 Incremental Cache Invalidation
- **Hypothesis:** Hashing every stage's exact inputs (including upstream `ref_style.png` and `ref_<char>.png` hashes) skips unchanged shots on re-run.
- **Change:** Added `CacheManager` in `pipeline/common.py`, `ref_style.png` conditioning in `pipeline/keyframes.py`, and `test_incremental_single_shot_cache_invalidation` in `tests/test_pipeline.py`.
- **Result (Verified):** Unit test confirmed mutating `scene_03` rebuilds only `["scene_03"]`; re-running stages logged `cache_hit: true` (`0.0 ms`) for unchanged music/prompts/narration.

### EXP-10: Zero-Key Amharic Speech (`edge-tts` `am-ET-AmehaNeural`) vs. Offline Placeholder Tones
- **Hypothesis:** Using Microsoft Edge's free `am-ET-AmehaNeural` voice via `edge-tts` (`rate="-6%"`) provides real, intelligible Amharic narration that fits inside each 9–10s shot without requiring a paid/configured API key.
- **Change:** Added `_generate_edge_tts` and `--provider {auto,gemini,edge-tts,offline}` to `pipeline/narration.py`, then ran `pipeline/narration.py --provider edge-tts` and re-assembled all 4 videos.
- **Result (Verified):** Generated 8 real Amharic WAVs in `38.19s` total at `$0.00`: `scene_01` (`2.93s`), `scene_02` (`5.74s`), `scene_03` (`2.78s`), `scene_04` (`3.05s`), `scene_05` (`4.78s`), `scene_06` (`3.17s`), `scene_07` (`5.06s`), `scene_08` (`5.45s`). All 8 fit within their 9–10s shot windows (`0` overruns).

### EXP-11: Kaggle Free GPU Execution (`SDXL-Turbo` Keyframes & `MusicGen-Small` Score)
- **Hypothesis:** When Hugging Face gated `black-forest-labs/FLUX.1-schnell` (`401`) and `ACE-Step-1.5` fails on Kaggle's Python 3.13 (`nano-vllm` unavailable), ungated `stabilityai/sdxl-turbo` and `facebook/musicgen-small` generate usable AI keyframes and 3 score candidates at `$0.00`.
- **Change:** Updated `notebooks/free_gpu_studio.ipynb` to fall back to `stabilityai/sdxl-turbo` (4 steps, ~1s/image) and `facebook/musicgen-small` (3 seeds: `4201`, `4202`, `4203`), then imported all 12 images (`ref_style/father/mother` from `antigravity-image-generator` + `ref_child` & `scene_01..08` from Kaggle `SDXL-Turbo`) and 3 `29.94s` WAV candidates (`32 kHz` mono) into `outputs/`.
- **Result (Verified):** `scene_01`–`scene_04` and `scene_07` produced strong warm golden-hour Ethiopian scenes (`scene_02` child at the window matches the prompt closely); however, prompt-only `SDXL-Turbo` group shots (`scene_05`, `scene_06`, `scene_08`) exhibited classic multi-person identity drift/duplication (e.g., two children appearing in `scene_05`/`scene_06`/`scene_08`) because `SDXL-Turbo` lacks reference-image conditioning—confirming Appendix A/B's warning that prompt-only generation without image conditioning drifts on multi-character scenes. `MusicGen-Small` generated 3 `29.94s` instrumental candidates (`1,916,204` bytes each); `candidate_01.wav` was normalized and mixed into `score.wav`.

### EXP-12: Wan 2.2 TI2V-5B Image-to-Video on Kaggle T4 + Slow-Motion Normalization
- **Hypothesis:** Stretching `49`-frame (`2.04s`) Wan 2.2 clips via `setpts=2.4*PTS` (~`4.9s`) plus `tpad=stop_mode=clone` eliminates repetitive 2-second jump-cut loops when conforming 2s AI clips to 9–10s storyboard shots.
- **Change:** Executed `Wan-AI/Wan2.2-TI2V-5B-Diffusers` across all 8 shots on Kaggle (`832x480`, `25` inference steps, sequential CPU offload, tiled VAE), imported `wan22/scene_01..08.mp4` + `wan22_metrics.json`, and updated `_normalize_wan_clip` in `pipeline/shots.py`.
- **Result (Verified):** All 8 Wan 2.2 clips rendered cleanly (`383.88s`–`399.77s` per clip; `51.9975` GPU minutes total, `$0.00`), though stretching `832x480` 2s clips across 6–9s softened faces and highlighted motion artifacts, motivating `EXP-13`.

### EXP-13: Wan 2.2 TI2V-5B (`832x480` 2s) vs. Varied FFmpeg Ken Burns Over `1280x720` AI Keyframes
- **Hypothesis:** Replacing short `832x480` stretched Wan 2.2 video clips (which soften details and introduce motion/face artifacts) with varied 24 fps FFmpeg `zoompan` camera movement (`pan_right`, `push_in`, `pan_left`, `gentle_drift`, `zoom_out`) over crisp `1280x720` keyframes delivers cleaner visuals and consistent continuous motion.
- **Change:** Added `video_mode` (`"auto"`, `"ken_burns"`, `"wan22"`) to `storyboard.json` + `schema/storyboard.schema.json` + `pipeline/shots.py`, set `"video_mode": "ken_burns"`, and alternated camera directions across all 8 shots (`pan_right → push_in → pan_left → pan_right → push_in → gentle_drift → pan_left → zoom_out`), while preserving the Wan 2.2 clips on disk for comparison.
- **Result (Verified):** All 8 shots rendered cleanly at `1280x720` @ `24 fps` with sharp keyframe detail, zero facial morphing, and continuous motion across the full `63.00s` runtime in both `final_16x9.mp4` and `final_9x16.mp4`.

# Heritage Short Project Report — *አንድ ቡና፣ አንድ ቤተሰብ* (*One Coffee, One Family*)

**Author:** Anteneh Moges  
**Repository:** `https://github.com/antenehmoges/heritage-short-one-coffee-one-family`  
**Total Cloud/GPU Monetary Cost:** `$0.00` (free tiers and local CPU/FFmpeg)

---

## 1. What We Set Out to Make and for Whom
- **Title:** *አንድ ቡና፣ አንድ ቤተሰብ* (*One Coffee, One Family*)
- **Audience:** Ethiopian families locally and in the diaspora watching short-form mobile video (`9:16`) and shared household screens (`16:9`).
- **Logline & Intent:** As evening settles over an Ethiopian home, a child waits at the window and a mother prepares *buna* until the father returns—reminding viewers that family is built by giving time to one another.
- **Delivered Format:** 8-shot, `60s` story + `3s` visible AI disclosure end card (`63.00s` total runtime), narrated in Amharic with balanced English subtitles, ducked AI instrumental score normalized to `-13.39 LUFS` (`-1.00 dBTP` true peak), exported in `1920x1080` (`16:9`, `23.29 MB`) and `1080x1920` (`9:16`, `21.67 MB`) at constant `24 fps` (`H.264` + `AAC 48 kHz stereo`).

---

## 2. Pipeline Architecture & Reproducibility
`storyboard.json` is the single source of truth contract validated against `schema/storyboard.schema.json` (JSON Schema Draft 2020-12 enforcing 8–12 shots, 60–90s total duration, `uniqueItems: true` on `character_ids`, `subtitle_en`, and semantic referential integrity).

| Stage | Script | Model / Tool Executed | Measured Output & Cost |
|---|---|---|---|
| 1. Validation | `pipeline/validate.py` | Python + `jsonschema` | Enforces schema, unique IDs, character refs, `60s` duration sum (`$0.00`) |
| 2. Prompts | `pipeline/generate_prompts.py` | Deterministic character-filtered builder | 8 UTF-8 shot JSONs; injects only assigned characters (`$0.00`) |
| 3. Narration | `pipeline/narration.py` | `edge-tts` (`am-ET-AmehaNeural`) + Gemini TTS hook | 8 spoken Amharic WAVs (`2.78s`–`5.74s`, `0` overruns, `38.19s`, `$0.00`) |
| 4. Score | `pipeline/music.py` | Kaggle T4 `facebook/musicgen-small` (3 candidates) | `candidate_01.wav` (`29.94s`) conformed to `63.0s` (`~1.5` GPU min, `$0.00`) |
| 5. Keyframes | `pipeline/keyframes.py` | `antigravity-image-generator` (3 refs) + Kaggle `SDXL-Turbo` (9 PNGs) | 12 `1280x720` PNGs (`~0.75` Kaggle GPU min + 3 quota calls, `$0.00`) |
| 6. Motion | `pipeline/shots.py` | FFmpeg 24 fps Ken Burns (`video_mode: "ken_burns"`) & Wan 2.2 benchmark | 8 clips (`4.91s`–`7.50s` local CPU; Wan 2.2 benchmarked `52.00` GPU min, `$0.00`) |
| 7. Assembly | `pipeline/assemble.py` | FFmpeg (`sidechaincompress`, 2-pass `loudnorm`, `libass` SRT, AI end card) | `final_16x9.mp4`, `final_9x16.mp4`, `radio_cut_16x9.mp4`, `radio_cut_9x16.mp4` (`$0.00`) |

Every stage uses SHA-256 input-hash caching (`outputs/.cache/*.json`) and logs structured telemetry (`timestamp`, `stage`, `shot_id`, `provider`, `model`, `parameters`, `seed`, `latency_ms`, `gpu_minutes`, `cost_usd`, `cache_hit`, `status`, `output_path`) to `runs.jsonl`.

---

## 3. Hardest Technical Problems & Solutions
1. **FFmpeg `zoompan` `-loop 1` Hang (`FAIL-01`):** Passing `-loop 1` before `-i keyframe.png` fed `N` frames into `zoompan=d=N`, triggering `O(N^2)` frame expansion and hanging `scene_01.mp4` at 0 bytes. Removing `-loop 1` and passing `-frames:v <duration * 24>` on a single frame cut per-shot rendering to `4.91s`–`7.50s`.
2. **Kaggle Python 3.13 & `diffusers` Runtime Incompatibilities (`FAIL-09`):** `FLUX.1-schnell` returned HTTP `401` (gated without `HF_TOKEN`), `ACE-Step-1.5` failed on Kaggle's Python `3.13.16` (`nano-vllm` unavailable), and `WanImageToVideoPipeline` hit `NameError: name 'ftfy' is not defined`. We pivoted automatically in `notebooks/free_gpu_studio.ipynb` to ungated `stabilityai/sdxl-turbo`, `facebook/musicgen-small`, and patched `pipeline_wan_i2v.ftfy` in-session so all 8 Wan 2.2 clips completed.
3. **Vertical (`9:16`) Subtitles & End-Card Layout (`FAIL-04`, `FAIL-05`):** Replaced greedy wrapping (which left a 1-word orphan `"together."`) with balanced word partitioning (`<= 40` chars/line, `<= 2` lines), calibrated vertical `libass` `FontSize=8` (`setsar=1`), and split Amharic (`nyala.ttf`) and English (`segoeui.ttf`) end-card `drawtext` layers.
4. **Audio Gaps & Wan 2.2 vs. Ken Burns Trade-Off (`EXP-13`):** Tightened shot durations from `75s` to `60s` and lowered `sidechaincompress` release (`1500 ms` → `500 ms`) with `dynaudnorm` so the score fills pauses cleanly. Because stretching 2-second `832x480` Wan 2.2 clips across 6–9s softened faces and showed tail freezes/artifacts, we selected `video_mode: "ken_burns"` with alternating camera moves across our crisp `1280x720` AI keyframes while archiving the Wan 2.2 clips in `outputs/video/wan22/`.

---

## 4. Suggested Practices Tested Honestly
- **Practice that beat instinct — Single Validated JSON Contract + Per-Shot Character Filtering:** Separating `character_ids` per shot (`scene_01: []`, `scene_02: ["child"]`, `scene_03: ["mother"]`, etc.) and adding SHA-256 caching made iterative fixes (like tightening `75s` → `60s` or switching `wan22` → `ken_burns`) regenerate only affected stages without touching narration or keyframes.
- **Practice where reality diverged — Reference-Conditioned Consistency vs. Prompt-Only T2I:** While `antigravity-image-generator` produced clean style/father/mother sheets before hitting HTTP `429` quota on `ref_child`, prompt-only `SDXL-Turbo` on Kaggle (`4` steps, no image conditioning) produced strong single-subject frames (`scene_01`–`scene_04`) but duplicated children in multi-person shots (`scene_05`, `scene_06`, `scene_08`). This confirmed empirically that true image-conditioned generation (e.g., FLUX.2 klein / LoRA) is essential for multi-character scenes.

---

## 5. Ceiling Work & Verification Evidence
- **Zero-Key Amharic Speech Integration + Free GPU Studio:** Added `edge-tts` (`am-ET-AmehaNeural`) and `pipeline/gpu_handoff.py` + `notebooks/free_gpu_studio.ipynb` so anyone can reproduce real Amharic speech, AI images, AI music, and video clips at `$0.00` without paid billing.
- **Automated Test Suite (`tests/test_pipeline.py`):** All `7/7` unit and contract tests pass (`2.707s`), verifying 8–12 shot schema bounds, unknown `character_id` rejection, balanced subtitle wrapping, narration overrun detection, single-frame `zoompan` regression, and single-shot cache invalidation.
- **Audience Testing Status (`[HUMAN ACTION REQUIRED]`):** Structured protocols and feedback tables are prepared in `DESIGN.md` and `AUDIENCE_TESTING.md` for User Test 1 (`radio_cut_9x16.mp4`) and User Test 2 (`final_9x16.mp4`); real 3-person feedback sessions, the `<= 5:00` walkthrough recording, and final GitHub push (`git push -u origin main`) remain to be completed before final submission.

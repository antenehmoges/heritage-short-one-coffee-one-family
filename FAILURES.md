# Failure Journal

Real technical failures and external blockers encountered while building and verifying the pipeline, together with exact root causes and resolutions.

---

### FAIL-01: FFmpeg `zoompan` + `-loop 1` Hung `scene_01.mp4` (0-Byte Output)
- **Stage:** `pipeline/shots.py` (`_render_ken_burns`)
- **Symptom:** Running `shots.py` on `scene_01.png` stalled indefinitely on 100% CPU and left a `0`-byte `outputs/video/shots/scene_01.mp4` when cancelled.
- **Root Cause:** Passing `-loop 1` before `-i keyframe.png` fed 240+ frames into `scale=3840:-1,zoompan=...:d=240`, causing `zoompan` to expand every input frame into 240 output frames (`O(N^2)` work).
- **Fix:** Removed `-loop 1` so `zoompan` receives a single input frame and expands it to `-frames:v <duration * 24>`. All 8 shots subsequently rendered in `8.50s`–`11.78s` each.

### FAIL-02: Windows PowerShell 5.1 Rejected `&&` Command Chaining
- **Stage:** Local CLI / verification commands
- **Symptom:** Running `cmd1 && cmd2` raised `The token '&&' is not a valid statement separator in this version`.
- **Fix:** Switched PowerShell invocations to `; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }` and added `run_pipeline.ps1` + cross-platform `pipeline/run.py` as the primary entrypoints.

### FAIL-03: `ffmpeg` / `ffprobe` Not Found on Initial Fresh Shell Lookup
- **Stage:** `pipeline/common.py` (`find_binary`)
- **Symptom:** `Get-Command ffmpeg` returned empty in the initial environment check because WinGet installed FFmpeg under `%LOCALAPPDATA%\Microsoft\WinGet\Packages\...`.
- **Fix:** Added an explicit Windows WinGet fallback search in `find_binary` (`*FFmpeg*/**/bin/{name}.exe`) so the pipeline locates `ffmpeg.exe` and `ffprobe.exe` reliably.

### FAIL-04: Orphan Single-Word Subtitle Cue (`"together."`)
- **Stage:** `pipeline/assemble.py` (`generate_srt` / `_wrap_subtitle_chunks`)
- **Symptom:** Greedy line-splitting on `scene_05` produced Cue 6 containing only `"together."` on screen for `7.75s`.
- **Fix:** Replaced greedy chunking with `_balance_words_into_chunks`, verified by `test_subtitle_chunking_prevents_orphan_one_word_cue` and the regenerated `outputs/video/subtitles.srt`.

### FAIL-05: Vertical (`9:16`) Subtitle Oversizing & Non-Square SAR
- **Stage:** `pipeline/assemble.py` (`_assemble_aspect`)
- **Symptom:** Inspecting extracted frame `9x16_sub_12s.png` revealed `FontSize=13` caused a 2-line SRT cue to wrap onto 4 lines in `1080x1920`, and `ffprobe` reported `sample_aspect_ratio: 10240:10239`. Also `16x9_endcard_76s.png` showed left-aligned multi-line `drawtext` wrapping.
- **Fix:** Adjusted vertical subtitle `font_size` to `8`, added `setsar=1` after cropping, and split end-card disclosure text into individually centered `drawtext` lines.

### FAIL-06: Incomplete `acestep_kaggle.ipynb` Inference Cell
- **Stage:** `notebooks/acestep_kaggle.ipynb`
- **Symptom:** Initial notebook draft contained a placeholder comment instead of a runnable ACE-Step 1.5 CLI invocation.
- **Fix:** Replaced the placeholder with an explicit `python -m acestep.infer` batch loop generating `candidate_01.wav`–`candidate_03.wav` and `acestep_metrics.json`. *(Awaiting Kaggle execution.)*

### FAIL-07 (ACTIVE EXTERNAL BLOCKER): Missing Cloud API Credentials & Kaggle/Colab GPU Outputs
- **Stages:** `narration.py` (Gemini TTS), `keyframes.py` (Cloudflare FLUX), `shots.py` (Wan 2.2), `music.py` (ACE-Step 1.5)
- **Symptom:** `.env` is absent and `GEMINI_API_KEY`, `CLOUDFLARE_ACCOUNT_ID`, and `CLOUDFLARE_API_TOKEN` are unset; no Kaggle/Colab GPU outputs exist locally yet.
- **Workaround Applied:**
  1. Installed `edge-tts==7.3.1` and generated **real spoken Ethiopian Amharic narration** (`am-ET-AmehaNeural`, `$0.00`, zero API key) for all 8 shots (`outputs/audio/narration/scene_01..08.wav`).
  2. Implemented deterministic `--offline-fallback` FFmpeg generators for music (`ffmpeg-pentatonic-temp-score`), storyboard slates (`ffmpeg-storyboard-card`), and moving shots (`ffmpeg-ken-burns-*`), plus a unified `notebooks/free_gpu_studio.ipynb` + `pipeline/gpu_handoff.py` bundle (`gpu_input_bundle.zip`) ready to run at `$0.00` on Kaggle/Colab.

### FAIL-09: Kaggle Runtime Incompatibilities (`FLUX.1-schnell` 401, `ACE-Step` Python 3.13, `Wan2.2` `ftfy`)
- **Stage:** Kaggle GPU Studio (`notebooks/free_gpu_studio.ipynb`)
- **Symptoms Observed During Live Kaggle Execution:**
  1. Kaggle Dataset Upload (`gpu_input_bundle.zip`) auto-unzipped into `/kaggle/input/...`, causing initial `AssertionError` until `/kaggle/input/**` recursive discovery + embedded JSON fallback were added.
  2. `black-forest-labs/FLUX.1-schnell` returned `401 Client Error` (gated repo without `HF_TOKEN`).
  3. `ACE-Step-1.5` failed to install on Kaggle's Python `3.13.16` (`requires-python <3.13`, plus missing `nano-vllm` dependency).
  4. `WanImageToVideoPipeline` (`Wan-AI/Wan2.2-TI2V-5B-Diffusers`) downloaded (`34.2 GB`) and loaded shards, then raised `NameError: name 'ftfy' is not defined` inside `diffusers.pipelines.wan.pipeline_wan_i2v` because `ftfy` was installed after kernel import.
  5. Prompt-only `SDXL-Turbo` truncated at 77 CLIP tokens (`80 > 77` on `scene_04`) and drifted on multi-character shots (`scene_05`, `scene_06`, `scene_08`).
- **Resolutions Applied:**
  - Switched Stage A to ungated `stabilityai/sdxl-turbo` (with concise scene prompts) and kept the 3 clean Antigravity `image-generator` sheets (`ref_style`, `ref_father`, `ref_mother`).
  - Switched Stage B to ungated `facebook/musicgen-small` (generating 3 real `29.94s` candidates).
  - Patched `pipeline_wan_i2v.ftfy` in the live Kaggle session and in `notebooks/free_gpu_studio.ipynb`, after which all 8 Wan 2.2 TI2V-5B clips (`scene_01..08.mp4`, `832x480`, `49` frames) generated cleanly (`52.00` GPU minutes total).

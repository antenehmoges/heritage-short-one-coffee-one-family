# Costs, Latency, and Resource Measurement

All local timings below are **actual measured wall-clock values** recorded in [runs.jsonl](runs.jsonl) during the 8-shot `--offline-fallback` run on Windows CPU (`ffmpeg 9.1`). Cloud API and Kaggle GPU rows remain `$0.00 / unmeasured` until executed with real credentials.

## 1. Measured Local Execution (Actual Recorded Data)

| Stage | Provider / Model Used | Items | Total Latency | GPU Minutes | Actual Cost | Notes |
|---|---|---|---|---|---|---|
| Validation (`validate.py`) | Local Python + `jsonschema` | 1 storyboard (8 shots) | `< 0.5 s` | `0.0` | `\$0.00` | Schema + semantic + duration check |
| Prompt Generation (`generate_prompts.py`) | Deterministic builder | 8 shots | `68.58 ms` | `0.0` | `\$0.00` | Character-consistent prompts + UTF-8 |
| Narration (`narration.py --offline-fallback`) | `local-ffmpeg` (`ffmpeg-placeholder-narration`) | 8 WAVs | `5,320.88 ms` (`5.32 s`) | `0.0` | `\$0.00` | Placeholder cadence tones |
| Narration (`narration.py --provider edge-tts`) | `edge-tts-free` (`microsoft-edge-neural-tts`, `am-ET-AmehaNeural`) | 8 WAVs (`32.96 s` speech) | `38,187 ms` (`38.19 s`) | `0.0` | `\$0.00` | Real spoken Ethiopian Amharic neural TTS (zero API key) |
| Reference Sheets (3 images) | `antigravity-image-generator` | `ref_style`, `ref_father`, `ref_mother` | `~90 s` (3 calls) | — | `\$0.00` | Real AI reference sheets before 429 quota hit |
| Keyframes (`SDXL-Turbo` on Kaggle T4) | `kaggle-gpu` (`stabilityai/sdxl-turbo`) | 9 PNGs (`ref_child`, `scene_01..08`) | `~1.3 s/image` (~`45 s` incl. load) | `~0.75` | `\$0.00` | Real AI keyframes generated on Kaggle T4 (`4` steps) |
| Music Candidates (`MusicGen` on Kaggle T4) | `kaggle-gpu` (`facebook/musicgen-small`) | 3 WAVs (`29.94 s` each, 32 kHz) | `~1–2 min` | `~1.5` | `\$0.00` | Real AI instrumental candidates on Kaggle T4 |
| Music (`music.py --offline-fallback`) | `local-ffmpeg` (`ffmpeg-pentatonic-temp-score`) | 1 score (`78.0 s`) | `14,612.20 ms` (`14.61 s`) | `0.0` | `\$0.00` | Pentatonic temp pad; ACE-Step unexecuted |
| Keyframes (`keyframes.py --offline-fallback`) | `local-ffmpeg` (`ffmpeg-storyboard-card`) | 12 PNGs (4 refs + 8 shots) | `5,513.93 ms` (`5.51 s`) | `0.0` | `\$0.00` | Deterministic slates; Cloudflare FLUX unexecuted |
| Moving Shots (`Wan 2.2 TI2V-5B` on Kaggle T4) | `kaggle-wan22` (`Wan-AI/Wan2.2-TI2V-5B-Diffusers`) | 8 MP4s (`832x480`, 49f @ 24 fps) | `3,119,846.99 ms` (`52.00 min`) | `51.9975` | `\$0.00` | `6.40–6.66` GPU min/shot on free Kaggle T4 |
| Moving Shots (`shots.py` Ken Burns fallback) | `local-ffmpeg` (`ffmpeg-ken-burns-*`) | 8 MP4s (`75.0 s`, 24 fps) | `79,008.36 ms` (`79.01 s`) | `0.0` | `\$0.00` | Fallback used prior to Wan 2.2 clip import |
| Final Assembly (`assemble.py --mode final`) | `local-ffmpeg` (`libx264` + `aac` + `loudnorm`) | `16:9` + `9:16` (`78.0 s` each) | `148,931.27 ms` (`148.93 s`) | `0.0` | `\$0.00` | Includes `sidechaincompress` + 2-pass `loudnorm` |
| **Total Measured Local Run** | **Local CPU + FFmpeg** | **Full 8-shot film** | **`~253.5 s` (`4.22 min`)** | **`0.0`** | **`\$0.00`** | Cache re-run skips unchanged items (`0.0 ms`) |

## 2. External Cloud & GPU Free-Tier Budget (Not Yet Executed)

| Stage | Target Model / Service | Free-Tier Allowance | Actual Run Status | Estimated Commercial List-Price Equivalent (If Paid) |
|---|---|---|---|---|
| Narration (Amharic) | Gemini Flash TTS (`GEMINI_API_KEY`) | Google AI Studio free tier | **Not Run (No API Key)** | `~$0.00–$0.02` for ~100 Amharic words (negligible text/audio token cost) |
| Keyframes (12 images) | Cloudflare Workers AI (`FLUX.1 schnell` / `FLUX.2 klein`) | 10,000 free Neurons/day (~50–170 images/day) | **Not Run (No CF Credentials)** | `~$0.03–$0.12` total (~`$0.003–$0.01`/image on commercial serverless GPU) |
| Moving Shots (8 clips) | Wan 2.2 TI2V-5B on Kaggle `2xT4` | ~30 GPU hours/week (phone-verified free tier) | **Executed (51.9975 GPU min, \$0.00)** | `~$0.45–$0.90` commercial T4 equivalent (~`0.87` hrs @ `~$0.50–$1.00`/hr) |
| Score (3 candidates) | `facebook/musicgen-small` on Kaggle `T4` | Within Kaggle 30 GPU hours/week | **Executed (~1.5 GPU min, \$0.00)** | `~$0.02` commercial T4 equivalent |

> **Total Actual Monetary Spend To Date:** **`$0.00`** (zero cloud API calls or paid GPU minutes incurred).

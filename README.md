# Heritage Short — *አንድ ቡና፣ አንድ ቤተሰብ* (*One Coffee, One Family*)

An automated, reproducible multi-stage AI film production pipeline that turns a single JSON contract ([storyboard.json](storyboard.json)) into a 78-second narrated short film (75s story + 3s AI disclosure end card) in both **9:16 (vertical)** and **16:9 (horizontal)** MP4 formats, complete with Amharic narration, English subtitles, a sidechain-ducked instrumental score, and two-pass EBU R128 loudness normalization.

## Quick Start (One Command)

### Prerequisites
- Python 3.11+
- `ffmpeg` and `ffprobe` installed and available on `PATH` (or via WinGet on Windows)
- `jsonschema` (`pip install -r requirements.txt`)

### 1. Clone and install
```bash
pip install -r requirements.txt
pip install edge-tts   # optional zero-key Ethiopian Amharic neural TTS (am-ET-AmehaNeural)
cp .env.example .env   # add GEMINI_API_KEY and Cloudflare keys for cloud API mode
```

### 2. Run the entire pipeline from one command
**Zero-cost mode with real Amharic `edge-tts` narration + local FFmpeg fallbacks for missing GPU/image assets:**
```bash
# Linux / macOS / Git Bash (with make):
make film

# Cross-platform Python:
python -m pipeline.run --offline-fallback

# Windows PowerShell:
.\run_pipeline.ps1
```

**Free Colab / Kaggle GPU Workflow (FLUX.1 schnell + ACE-Step 1.5 + Wan 2.2 TI2V-5B at $0.00):**
```bash
# 1. Export storyboard + prompts into one zip:
python -m pipeline.gpu_handoff export

# 2. Upload gpu_input_bundle.zip and notebooks/free_gpu_studio.ipynb to Google Colab (T4) or Kaggle (2xT4), Run All, and download gpu_outputs.zip.

# 3. Import generated keyframes, music candidates, and Wan 2.2 video clips:
python -m pipeline.gpu_handoff import gpu_outputs.zip

# 4. Assemble the final AI film:
python -m pipeline.run
```

**Phase 1 Radio Cut (narration + music on black screen with subtitles):**
```bash
python -m pipeline.run --radio-cut --offline-fallback
```

## Pipeline Stages
| Order | Script | Input | Output | Model / Tool |
|---|---|---|---|---|
| 1 | `pipeline/validate.py` | `storyboard.json`, `schema/storyboard.schema.json` | Validation report | `jsonschema` Draft 2020-12 + semantic checks |
| 2 | `pipeline/generate_prompts.py` | `storyboard.json` | `outputs/prompts/scene_*.json`, `prompts.json` | Deterministic character-consistent builder |
| 3 | `pipeline/narration.py` | `storyboard.json` | `outputs/audio/narration/scene_*.wav` | Gemini Flash TTS (`GEMINI_API_KEY`) or FFmpeg fallback |
| 4 | `pipeline/music.py` | `storyboard.json`, optional `candidates/*.wav` | `outputs/audio/music/score.wav` | ACE-Step 1.5 (Kaggle) or FFmpeg ambient fallback |
| 5 | `pipeline/keyframes.py` | `outputs/prompts/prompts.json` | `outputs/keyframes/ref_*.png`, `scene_*.png` | Cloudflare FLUX (`CLOUDFLARE_*`) or FFmpeg slate fallback |
| 6 | `pipeline/shots.py` | `outputs/keyframes/*.png`, optional `wan22/*.mp4` | `outputs/video/shots/scene_*.mp4` | Wan 2.2 TI2V-5B (Kaggle) or FFmpeg Ken Burns `zoompan` |
| 7 | `pipeline/assemble.py` | Narration, score, shots, subtitles | `outputs/video/final_9x16.mp4`, `final_16x9.mp4` | FFmpeg (`sidechaincompress`, `loudnorm`, `subtitles`, end card) |

## Repository Layout
```text
heritage-short/
├── storyboard.json              # Single source of truth contract
├── schema/storyboard.schema.json
├── pipeline/                    # Modular stage scripts + common.py + run.py
├── notebooks/                   # Kaggle 2xT4 GPU runners for Wan 2.2 & ACE-Step 1.5
├── tests/                       # Unit & contract tests
├── outputs/                     # Generated prompts, keyframes, audio, shots, final MP4s
├── runs.jsonl                   # Append-only structured log of every stage/model call
├── Makefile & run_pipeline.ps1  # One-command entrypoints
├── DESIGN.md                    # Audience, intent, shot rationale, user test records
├── ARCHITECTURE.md              # Contracts, caching, retries, fallbacks
├── EXPERIMENTS.md               # Hypothesis -> change -> result experiment log
├── FAILURES.md                  # Failure journal & resolutions
├── COSTS.md                     # Measured latencies, GPU minutes, list-price estimates
├── ETHICS.md                    # Consent record, licences, AI labelling plan
└── REPORT.md                    # Final project report draft
```

## Cost Summary
- **Local stages (validation, prompts, Ken Burns, mixing, loudness, export):** \$0.00 (local CPU + FFmpeg).
- **Cloud free tiers used in live mode:** Gemini Flash TTS free tier (\$0.00), Cloudflare Workers AI daily free neurons (\$0.00), Kaggle 30 GPU-hrs/week for Wan 2.2 TI2V-5B & ACE-Step 1.5 (\$0.00). See [COSTS.md](COSTS.md) for measured timings and commercial list-price equivalents.

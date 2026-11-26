# Ethics, Consent, Labelling, and Licences

## 1. Consent Record (Likeness & Voice)
- **Visual Characters (`father`, `mother`, `child`):** All characters defined in [storyboard.json](storyboard.json) are explicitly **fictional** composite characters (*"A fictional Ethiopian father..."*, *"A fictional Ethiopian mother..."*, *"A fictional Ethiopian child..."*). No real person's face, photograph, or likeness is used as input or target.
- **Voice / Narration:**
  - Synthesis uses built-in synthetic neural voices (`am-ET-AmehaNeural` via free `edge-tts`, or `Kore` via Gemini TTS)—no voice cloning of any real person is performed.
  - **If a real human narrator's voice or likeness is later added:** Record signed/written informed consent below **before** running any generation or voice cloning:
    - *Participant Name:* `[N/A — synthetic prebuilt voice / fictional characters only]`
    - *Consent Date & Scope:* `[Fill if real voice/likeness is introduced]`
    - *Approved Script Version:* `storyboard.json`

## 2. AI Disclosure & Labelling Plan
1. **In-Video End Card:** Every exported MP4 (`final_9x16.mp4`, `final_16x9.mp4`, and radio cuts) concludes with a 3-second full-screen end card explicitly stating:
   > *"Made with AI — Storyboard, Narration, Keyframes, Motion & Score Pipeline"*
2. **Platform Disclosure:** When publishing on YouTube, TikTok, Instagram, or Telegram/X, the platform's **"Altered or synthetic content / Made with AI"** toggle will be switched on, and the caption will disclose the AI models used.
3. **Provenance:** No metadata stripping or watermark removal is performed on model outputs; prompts explicitly avoid mimicking living artists by name.

## 3. Model & Tool Licence Inventory
| Component | Model / Tool | Licence / Terms | Commercial / Sharing Status |
|---|---|---|---|
| Keyframes (References) | Antigravity `image-generator` | Antigravity Free Quota Terms | Used for `ref_style`, `ref_father`, `ref_mother`; fictional characters only |
| Keyframes (Shots) | `stabilityai/sdxl-turbo` (Kaggle T4) | Stability AI SDXL-Turbo License | Non-commercial / Stability AI Community License; watermark-free |
| Keyframes (Cloud Option) | FLUX.2 klein 4B / FLUX.1 schnell (Cloudflare) | Apache 2.0 | Permissive; supported via `.env` |
| Moving Shots (Used) | `Wan-AI/Wan2.2-TI2V-5B-Diffusers` (Kaggle T4) | Apache 2.0 | Permissive; all 8 video clips generated at `832x480`, 24 fps |
| Moving Shots (Fallback) | FFmpeg `zoompan` | GPL v3 (Gyan.dev full build) | Local CLI fallback & Wan 2.2 time-normalization |
| Score (Used) | `facebook/musicgen-small` (Kaggle T4) | CC-BY-NC 4.0 (Meta AudioCraft) | Non-commercial challenge/academic submission (ACE-Step 1.5 MIT blocked on Py 3.13) |
| Narration (Used) | `edge-tts` (`am-ET-AmehaNeural`) | Microsoft Edge Online TTS | Free zero-key neural speech; synthetic prebuilt voice only |
| Narration (Cloud Option) | Gemini Flash TTS | Google Gemini API Terms | Supported via `GEMINI_API_KEY`; keep private PII out |
| Schema & Validation | Python `jsonschema` | MIT Licence | Permissive |

## 4. Private Data Guardrails
Because free API tiers may log requests under provider terms, `storyboard.json` avoids real family names, addresses, phone numbers, or identifiable personal details.

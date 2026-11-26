# Walkthrough Script & Public Release Draft

## 1. Five-Minute Walkthrough Recording Plan (`<= 5:00`)

| Time | Segment | What to Show on Screen | Talking Points |
|---|---|---|---|
| `0:00–0:45` | **Hook & Final Film Preview** | Play 15s of `outputs/video/final_9x16.mp4` (or `final_16x9.mp4`). | State the film's title (*One Coffee, One Family*), audience (Ethiopian families & diaspora), and 78s dual-aspect delivery. |
| `0:45–2:00` | **Architecture & Contract** | Open `storyboard.json`, `schema/storyboard.schema.json`, and `ARCHITECTURE.md`. | Explain why `storyboard.json` is the single contract: 8 shots totaling 75s, `character_ids` per shot, SHA-256 caching in `outputs/.cache/`, and structured logging in `runs.jsonl`. |
| `2:00–3:00` | **One Hard Engineering Decision** | Open `pipeline/shots.py` and `pipeline/assemble.py`. | Walk through fixing the FFmpeg `zoompan` `-loop 1` hang and implementing balanced two-line subtitle chunking + `sidechaincompress` ducking + two-pass `-14 LUFS` `loudnorm`. |
| `3:00–4:30` | **Live Single-Shot Regeneration** | Terminal + `storyboard.json` + `runs.jsonl`. | 1. Edit `scene_03.image_prompt` or `narration` in `storyboard.json`.<br>2. Run `python -m pipeline.run --offline-fallback` (or live mode).<br>3. Point to `[CACHE HIT]` on `scene_01, 02, 04..08` and `[GENERATED]` only on `scene_03`.<br>4. Show the tail of `runs.jsonl` confirming only `scene_03` ran a new generation call. |
| `4:30–5:00` | **Lessons & Audience Impact** | Show `EXPERIMENTS.md` & `DESIGN.md`. | Summarize one practice that worked (JSON contract + caching) and what audience testing changed. |

---

## 2. Public Release Post Draft (With AI Disclosure)

> **Instructions:** Customize the personal reflection bracket `[...]` after your audience tests and live renders, switch **ON** the platform's **"Altered / Synthetic / Made with AI"** label, and upload `final_9x16.mp4` (Shorts/Reels/TikTok) or `final_16x9.mp4` (YouTube/LinkedIn).

### Draft Post
**Title:** *አንድ ቡና፣ አንድ ቤተሰብ — One Coffee, One Family (Made with AI)*

In many Ethiopian homes, the end of the day isn't marked by the clock—it begins when the *jebena* is set down and everyone finally sits together over coffee.

I built **One Coffee, One Family**, a 78-second bilingual short film narrated in Amharic with English subtitles, to capture that quiet evening ritual. Rather than editing clips manually, I built a reproducible code pipeline where a single JSON storyboard drives character-consistent prompts, narration, keyframe generation, motion, an original underscore, audio ducking, loudness normalization (`-14 LUFS`), and dual `9:16` + `16:9` exports.

**What I learned building it:** `[Add one concrete lesson from your live generation / audience tests — e.g., how keeping character references locked in code stopped identity drift, or what a family member's reaction to the radio cut changed in the script.]`

**Transparency / AI Disclosure:** This entire film (visuals, narration, and music) was generated with AI tools under my creative direction and code pipeline, and is marked with an in-video AI disclosure end card.

Code & architecture: `[Insert your public GitHub repository URL]`  
#MadeWithAI #GenerativeAI #EthiopianStorytelling #Amharic #AIFilmmaking #Python #FFmpeg

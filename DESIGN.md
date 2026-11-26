# Design Document — *አንድ ቡና፣ አንድ ቤተሰብ* (*One Coffee, One Family*)

## 1. Audience & Intent (Written Before Generation)
- **Primary Audience:** Ethiopian families at home and in the diaspora, watching short-form video on mobile phones (vertical `9:16` on WhatsApp, Telegram, TikTok, YouTube Shorts) or shared family screens (`16:9`).
- **Logline:** As evening settles over an Ethiopian home, a child waits at the window and a mother prepares *buna* until the father returns, reminding them that family is built by giving time to one another.
- **Emotional Intent:** At the end of the 78-second film, the viewer should feel warm nostalgia and pause to appreciate everyday shared moments—specifically the quiet ritual of the Ethiopian coffee ceremony bringing the family together after a long day.

## 2. Shot-by-Shot Rationale
| Shot | Duration | Characters | Camera & Framing | Story Purpose |
|---|---|---|---|---|
| `scene_01` | 6 s | *(none)* | Wide establishing push-in | Establish the modest Ethiopian home at golden hour and plant the coffee-set motif before introducing people. |
| `scene_02` | 9 s | `child` | Medium close-up push-in | Build quiet anticipation through the child watching the street at sunset. |
| `scene_03` | 6 s | `mother` | Close-up pan right | Anchor the cultural ritual: the mother preparing coffee in the *jebena* as an expression of love and tradition. |
| `scene_04` | 6 s | `child` | Medium pan left | Connect the steaming coffee tray with the child watching the doorway in eager anticipation. |
| `scene_05` | 8 s | `father`, `mother`, `child` | Medium doorway push-in | Emotional turning point: the father arrives, the child runs to greet him, and the mother smiles warmly. |
| `scene_06` | 7 s | `father`, `mother`, `child` | Group gentle drift | Gather the reunited family around the coffee table as the mother pours coffee. |
| `scene_07` | 9 s | `father`, `mother`, `child` | Medium close-up pan right | Peak warmth: the father smiles and the child talks happily with both parents as the day's fatigue dissolves. |
| `scene_08` | 9 s | `father`, `mother`, `child` | Close-up slow zoom-out | Deliver the closing proverb/message with clean space for fade-to-black before the AI end card. |

## 3. User Test 1 — Phase 1 Radio Cut (Narration + Score on Black Screen)
> **Status:** `[ACTION REQUIRED — Conduct with >= 3 audience members using outputs/video/radio_cut_9x16.mp4 before final submission]`

- **Test Artifact:** `outputs/video/radio_cut_9x16.mp4` (built via `python -m pipeline.run --radio-cut`)
- **Questions to Ask Reviewers:**
  1. Does the Amharic narration pacing feel natural or rushed in any scene?
  2. Do the English subtitles stay readable on a phone screen?
  3. Does the emotional arc land without seeing pictures yet?
- **Participants & Notes:**
  - *Reviewer 1 (Name/Relationship):* `[Record feedback here]`
  - *Reviewer 2 (Name/Relationship):* `[Record feedback here]`
  - *Reviewer 3 (Name/Relationship):* `[Record feedback here]`
- **Storyboard Changes Made After Test 1:**
  - `[Record specific edits made to storyboard.json durations, narration lines, or cues]`

## 4. User Test 2 — Near-Final Cut
> **Status:** `[ACTION REQUIRED — Conduct with >= 3 audience members using outputs/video/final_9x16.mp4 and final_16x9.mp4]`

- **Test Artifact:** `outputs/video/final_9x16.mp4` & `outputs/video/final_16x9.mp4`
- **Participants & Notes:**
  - *Reviewer 1:* `[Record feedback on character consistency, music ducking, subtitle legibility]`
  - *Reviewer 2:* `[Record feedback here]`
  - *Reviewer 3:* `[Record feedback here]`
- **Changes Made After Test 2:**
  - `[Record final adjustments to mix, subtitles, or shot trims]`

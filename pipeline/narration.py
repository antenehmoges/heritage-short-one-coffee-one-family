import argparse
import base64
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.common import (
    CacheManager,
    compute_hash,
    find_binary,
    http_post_json,
    load_env,
    load_storyboard,
    log_run,
    probe_duration_seconds,
    retry_call,
    run_subprocess,
)

NARRATION_DIR = ROOT / "outputs" / "audio" / "narration"


def _write_pcm_as_wav(pcm_bytes: bytes, output_path: Path, sample_rate: int = 24000) -> None:
    """Convert raw 16-bit mono PCM bytes into a normalized 48 kHz WAV via FFmpeg."""
    ffmpeg = find_binary("ffmpeg")
    raw_path = output_path.with_suffix(".pcm")
    raw_path.write_bytes(pcm_bytes)
    try:
        run_subprocess([
            ffmpeg,
            "-y",
            "-f", "s16le",
            "-ar", str(sample_rate),
            "-ac", "1",
            "-i", str(raw_path),
            "-ar", "48000",
            "-ac", "1",
            "-c:a", "pcm_s16le",
            str(output_path),
        ])
    finally:
        raw_path.unlink(missing_ok=True)


def _generate_gemini_tts(
    *,
    text: str,
    style: str,
    language: str,
    model: str,
    voice: str,
    api_key: str,
    output_path: Path,
) -> dict:
    """Call Gemini TTS endpoint and write a 48 kHz WAV file."""
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:generateContent?key={api_key}"
    )
    prompt = (
        f"Speak the following {language} narration line in this style: {style}\n\n"
        f"{text}"
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {
                    "prebuiltVoiceConfig": {"voiceName": voice}
                }
            },
        },
    }

    raw_bytes, _ = retry_call(
        lambda: http_post_json(url, payload, headers={}, timeout=120)
    )
    data = json.loads(raw_bytes.decode("utf-8"))
    candidates = data.get("candidates", [])
    if not candidates:
        raise RuntimeError(f"Gemini TTS returned no candidates: {data}")

    parts = candidates[0].get("content", {}).get("parts", [])
    inline_data = None
    for part in parts:
        if "inlineData" in part:
            inline_data = part["inlineData"]
            break

    if not inline_data or "data" not in inline_data:
        raise RuntimeError(f"Gemini TTS response missing audio inlineData: {data}")

    audio_bytes = base64.b64decode(inline_data["data"])
    mime_type = inline_data.get("mimeType", "audio/L16;rate=24000")

    if "wav" in mime_type or audio_bytes[:4] == b"RIFF":
        tmp_wav = output_path.with_suffix(".raw.wav")
        tmp_wav.write_bytes(audio_bytes)
        try:
            ffmpeg = find_binary("ffmpeg")
            run_subprocess([
                ffmpeg, "-y", "-i", str(tmp_wav),
                "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le",
                str(output_path),
            ])
        finally:
            tmp_wav.unlink(missing_ok=True)
    else:
        sample_rate = 24000
        for token in mime_type.split(";"):
            if "rate=" in token:
                try:
                    sample_rate = int(token.split("=", 1)[1].strip())
                except ValueError:
                    pass
        _write_pcm_as_wav(audio_bytes, output_path, sample_rate=sample_rate)

    return {"mime_type": mime_type, "bytes": len(audio_bytes)}


def _generate_edge_tts(
    *,
    text: str,
    voice: str,
    output_path: Path,
) -> dict:
    """Generate real spoken Amharic WAV via free zero-key edge-tts (am-ET neural voices)."""
    import asyncio
    try:
        import edge_tts
    except ImportError as exc:
        raise RuntimeError(
            "edge-tts is not installed. Run: pip install edge-tts"
        ) from exc

    mp3_path = output_path.with_suffix(".edge.mp3")

    async def _run():
        communicate = edge_tts.Communicate(text=text, voice=voice, rate="-6%")
        await communicate.save(str(mp3_path))

    try:
        retry_call(lambda: asyncio.run(_run()))
        ffmpeg = find_binary("ffmpeg")
        run_subprocess([
            ffmpeg, "-y", "-i", str(mp3_path),
            "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le",
            str(output_path),
        ])
    finally:
        mp3_path.unlink(missing_ok=True)

    return {"voice": voice, "rate": "-6%", "free_zero_key": True}


def _generate_offline_placeholder(
    *,
    duration_seconds: float,
    output_path: Path,
    seed: int,
) -> None:
    """Create a gentle spoken-cadence placeholder WAV with FFmpeg for offline testing."""
    ffmpeg = find_binary("ffmpeg")
    # Bounded cadence envelope inside the shot window so ducking can be verified locally.
    voice_dur = max(2.0, duration_seconds - 1.5)
    freq = 165 + (seed % 5) * 12
    run_subprocess([
        ffmpeg,
        "-y",
        "-f", "lavfi",
        "-i", (
            f"aevalsrc='0.10*sin(2*PI*{freq}*t)*(0.6+0.4*sin(2*PI*2.2*t))"
            f"+0.04*sin(2*PI*{freq * 1.5}*t)':s=48000:d={voice_dur:.2f}"
        ),
        "-af", "afade=t=in:st=0:d=0.15,afade=t=out:st="
               f"{max(0.1, voice_dur - 0.25):.2f}:d=0.25",
        "-ar", "48000",
        "-ac", "1",
        "-c:a", "pcm_s16le",
        str(output_path),
    ])


def _edge_tts_available() -> bool:
    try:
        import edge_tts  # noqa: F401
        return True
    except ImportError:
        return False


def main(
    force: bool = False,
    offline_fallback: bool = False,
    provider: str = "auto",
) -> None:
    load_env()
    storyboard = load_storyboard()
    NARRATION_DIR.mkdir(parents=True, exist_ok=True)

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    model = os.environ.get("GEMINI_TTS_MODEL", "gemini-2.5-flash-preview-tts").strip()
    voice = os.environ.get("GEMINI_TTS_VOICE", "Kore").strip()
    edge_voice = os.environ.get("EDGE_TTS_VOICE", "am-ET-AmehaNeural").strip()
    language = storyboard.get("language", "am")
    style = storyboard.get("narration_style", "Warm, calm, unhurried storytelling tone.")
    default_seed = storyboard.get("default_seed", 4200)

    if provider == "auto":
        if api_key:
            chosen = "gemini"
        elif _edge_tts_available():
            chosen = "edge-tts"
        elif offline_fallback:
            chosen = "offline"
        else:
            print(
                "ERROR: GEMINI_API_KEY is not set and edge-tts is not installed. "
                "Set GEMINI_API_KEY in .env, install edge-tts (pip install edge-tts), "
                "or rerun with --offline-fallback."
            )
            sys.exit(1)
    else:
        chosen = provider

    if chosen == "gemini" and not api_key:
        print("ERROR: --provider gemini selected but GEMINI_API_KEY is unset.")
        sys.exit(1)
    if chosen == "edge-tts" and not _edge_tts_available():
        print("ERROR: --provider edge-tts selected but edge-tts is not installed (pip install edge-tts).")
        sys.exit(1)

    cache = CacheManager("narration")
    print(f"Starting narration stage (provider={chosen})...\n")

    for shot in storyboard["shots"]:
        shot_id = shot["id"]
        text = shot["narration"]
        seed = shot.get("seed", default_seed)
        output_path = NARRATION_DIR / f"{shot_id}.wav"

        if chosen == "gemini":
            active_model = model
            active_provider = "gemini-api"
            active_voice = voice
        elif chosen == "edge-tts":
            active_model = "microsoft-edge-neural-tts"
            active_provider = "edge-tts-free"
            active_voice = edge_voice
        else:
            active_model = "ffmpeg-placeholder-narration"
            active_provider = "local-ffmpeg"
            active_voice = "placeholder"

        payload_for_hash = {
            "shot_id": shot_id,
            "narration": text,
            "language": language,
            "style": style if chosen == "gemini" else "",
            "voice": active_voice,
            "model": active_model,
            "duration_seconds": shot["duration_seconds"] if chosen == "offline" else None,
        }
        input_hash = compute_hash(payload_for_hash)

        if not force and cache.is_valid(shot_id, input_hash, output_path):
            print(f"  [CACHE HIT] {shot_id} -> {output_path.name}")
            log_run(
                stage="narration",
                shot_id=shot_id,
                provider=active_provider,
                model=active_model,
                parameters={"language": language, "voice": active_voice},
                seed=seed,
                latency_ms=0.0,
                cache_hit=True,
                status="cached",
                output_path=output_path,
            )
            continue

        start = time.perf_counter()
        try:
            if chosen == "gemini":
                meta = _generate_gemini_tts(
                    text=text,
                    style=style,
                    language=language,
                    model=model,
                    voice=voice,
                    api_key=api_key,
                    output_path=output_path,
                )
            elif chosen == "edge-tts":
                meta = _generate_edge_tts(
                    text=text,
                    voice=edge_voice,
                    output_path=output_path,
                )
            else:
                _generate_offline_placeholder(
                    duration_seconds=float(shot["duration_seconds"]),
                    output_path=output_path,
                    seed=seed,
                )
                meta = {"mode": "offline-fallback"}

            latency_ms = (time.perf_counter() - start) * 1000
            actual_dur = probe_duration_seconds(output_path)
            cache.update(shot_id, input_hash, output_path)
            log_run(
                stage="narration",
                shot_id=shot_id,
                provider=active_provider,
                model=active_model,
                parameters={
                    "language": language,
                    "voice": active_voice,
                    "actual_duration_s": round(actual_dur, 2),
                    **meta,
                },
                seed=seed,
                latency_ms=latency_ms,
                cache_hit=False,
                status="success",
                output_path=output_path,
            )
            print(
                f"  [GENERATED] {shot_id} ({actual_dur:.2f}s, {latency_ms:.0f} ms)"
            )
        except Exception as error:
            latency_ms = (time.perf_counter() - start) * 1000
            log_run(
                stage="narration",
                shot_id=shot_id,
                provider=active_provider,
                model=active_model,
                parameters={"language": language, "voice": active_voice},
                seed=seed,
                latency_ms=latency_ms,
                cache_hit=False,
                status="error",
                output_path=output_path,
                error=str(error),
            )
            print(f"ERROR: Narration failed for {shot_id}: {error}")
            sys.exit(1)

    print("\nSUCCESS: Narration stage completed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate per-shot narration audio.")
    parser.add_argument("--force", action="store_true", help="Ignore cache and regenerate all shots.")
    parser.add_argument(
        "--offline-fallback",
        action="store_true",
        help="Generate local FFmpeg placeholder audio when no TTS engine is available.",
    )
    parser.add_argument(
        "--provider",
        choices=["auto", "gemini", "edge-tts", "offline"],
        default="auto",
        help="TTS backend to use (default: auto -> Gemini API, then edge-tts, then offline).",
    )
    args = parser.parse_args()
    main(force=args.force, offline_fallback=args.offline_fallback, provider=args.provider)

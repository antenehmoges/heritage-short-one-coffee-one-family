import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.common import (
    CacheManager,
    compute_hash,
    file_sha256,
    find_binary,
    load_storyboard,
    log_run,
    run_subprocess,
)

MUSIC_DIR = ROOT / "outputs" / "audio" / "music"
CANDIDATES_DIR = MUSIC_DIR / "candidates"


def _synthesize_temp_underscore(output_path: Path, duration_s: float, seed: int) -> None:
    """Synthesize a gentle Ethiopian pentatonic-inspired ambient pad via FFmpeg."""
    ffmpeg = find_binary("ffmpeg")
    # Warm C-minor / Tizita-like intervals (C4=261.63, Eb4=311.13, G4=392.00, Ab4=415.30)
    shift = 1.0 + ((seed % 3) - 1) * 0.005
    expr = (
        f"0.12*sin(2*PI*{130.81 * shift:.2f}*t)"
        f"+0.08*sin(2*PI*{261.63 * shift:.2f}*t)*(0.6+0.4*sin(2*PI*0.18*t))"
        f"+0.06*sin(2*PI*{311.13 * shift:.2f}*t)*(0.5+0.5*sin(2*PI*0.11*t))"
        f"+0.05*sin(2*PI*{392.00 * shift:.2f}*t)*(0.5+0.5*cos(2*PI*0.09*t))"
        f"+0.03*sin(2*PI*{415.30 * shift:.2f}*t)*(0.4+0.6*sin(2*PI*0.07*t))"
    )
    fade_out_start = max(0.5, duration_s - 3.0)
    run_subprocess([
        ffmpeg,
        "-y",
        "-f", "lavfi",
        "-i", f"aevalsrc='{expr}':s=48000:d={duration_s:.2f}",
        "-af", (
            f"lowpass=f=1800,aecho=0.8:0.85:45|90:0.25|0.18,"
            f"afade=t=in:st=0:d=2.0,afade=t=out:st={fade_out_start:.2f}:d=3.0"
        ),
        "-ar", "48000",
        "-ac", "2",
        "-c:a", "pcm_s16le",
        str(output_path),
    ])


def _normalize_candidate(candidate_path: Path, output_path: Path, duration_s: float) -> None:
    """Trim/loop and convert an ACE-Step candidate file to 48 kHz stereo WAV."""
    ffmpeg = find_binary("ffmpeg")
    fade_out_start = max(0.5, duration_s - 3.0)
    run_subprocess([
        ffmpeg,
        "-y",
        "-stream_loop", "-1",
        "-i", str(candidate_path),
        "-t", f"{duration_s:.2f}",
        "-af", f"afade=t=in:st=0:d=1.0,afade=t=out:st={fade_out_start:.2f}:d=3.0",
        "-ar", "48000",
        "-ac", "2",
        "-c:a", "pcm_s16le",
        str(output_path),
    ])


def main(force: bool = False, offline_fallback: bool = False, candidate: str | None = None) -> None:
    storyboard = load_storyboard()
    MUSIC_DIR.mkdir(parents=True, exist_ok=True)
    CANDIDATES_DIR.mkdir(parents=True, exist_ok=True)

    score_cfg = storyboard.get("score", {})
    selected_name = candidate or score_cfg.get("selected_candidate", "candidate_01.wav")
    candidate_path = CANDIDATES_DIR / selected_name
    end_card_dur = storyboard.get("end_card", {}).get("duration_seconds", 3)
    total_duration = float(storyboard["target_duration_seconds"] + end_card_dur)
    default_seed = storyboard.get("default_seed", 4200)

    using_acestep = candidate_path.exists()
    if not using_acestep and not offline_fallback:
        print(
            f"ERROR: ACE-Step score candidate '{candidate_path}' not found. "
            "Run notebooks/acestep_kaggle.ipynb or rerun with --offline-fallback."
        )
        sys.exit(1)

    acestep_metrics_path = CANDIDATES_DIR / "acestep_metrics.json"
    gpu_minutes = 0.0
    detected_model = "facebook/musicgen-small" if using_acestep else "ffmpeg-pentatonic-temp-score"
    if using_acestep and acestep_metrics_path.exists():
        metrics = json.loads(acestep_metrics_path.read_text(encoding="utf-8"))
        cand_meta = metrics.get(selected_name, {})
        gpu_minutes = float(cand_meta.get("gpu_minutes", 0.0))
        if "model" in cand_meta:
            detected_model = cand_meta["model"]

    active_provider = "kaggle-gpu" if using_acestep else "local-ffmpeg"
    active_model = detected_model
    output_path = MUSIC_DIR / "score.wav"

    input_hash = compute_hash({
        "using_acestep": using_acestep,
        "candidate": selected_name,
        "candidate_hash": file_sha256(candidate_path) if using_acestep else None,
        "score_cfg": score_cfg,
        "total_duration": total_duration,
        "seed": default_seed,
    })

    cache = CacheManager("music")
    print(f"Starting music stage ({'ACE-Step 1.5 candidate' if using_acestep else 'offline fallback'})...\n")

    if not force and cache.is_valid("score", input_hash, output_path):
        print(f"  [CACHE HIT] score -> {output_path.name}")
        log_run(
            stage="music",
            shot_id="all",
            provider=active_provider,
            model=active_model,
            parameters={"candidate": selected_name, "duration_seconds": total_duration},
            seed=default_seed,
            latency_ms=0.0,
            cache_hit=True,
            status="cached",
            output_path=output_path,
        )
        print("\nSUCCESS: Music stage completed.")
        return

    start = time.perf_counter()
    try:
        if using_acestep:
            _normalize_candidate(candidate_path, output_path, total_duration)
        else:
            _synthesize_temp_underscore(output_path, total_duration, default_seed)

        latency_ms = (time.perf_counter() - start) * 1000
        cache.update("score", input_hash, output_path)
        log_run(
            stage="music",
            shot_id="all",
            provider=active_provider,
            model=active_model,
            parameters={
                "candidate": selected_name,
                "bpm": score_cfg.get("bpm"),
                "key": score_cfg.get("key"),
                "duration_seconds": total_duration,
            },
            seed=default_seed,
            latency_ms=latency_ms,
            gpu_minutes=gpu_minutes,
            cache_hit=False,
            status="success",
            output_path=output_path,
        )
        print(f"  [GENERATED] score.wav ({total_duration:.1f}s, {latency_ms:.0f} ms)")
    except Exception as error:
        latency_ms = (time.perf_counter() - start) * 1000
        log_run(
            stage="music",
            shot_id="all",
            provider=active_provider,
            model=active_model,
            parameters={"candidate": selected_name},
            seed=default_seed,
            latency_ms=latency_ms,
            cache_hit=False,
            status="error",
            output_path=output_path,
            error=str(error),
        )
        print(f"ERROR: Music stage failed: {error}")
        sys.exit(1)

    print("\nSUCCESS: Music stage completed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Prepare the musical score for assembly.")
    parser.add_argument("--force", action="store_true", help="Ignore cache and regenerate score.wav.")
    parser.add_argument(
        "--offline-fallback",
        action="store_true",
        help="Synthesize a gentle local FFmpeg underscore when ACE-Step outputs are absent.",
    )
    parser.add_argument("--candidate", help="Override selected ACE-Step candidate filename.")
    args = parser.parse_args()
    main(force=args.force, offline_fallback=args.offline_fallback, candidate=args.candidate)

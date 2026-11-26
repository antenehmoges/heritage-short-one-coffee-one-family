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
    probe_duration_seconds,
    run_subprocess,
)

KEYFRAMES_DIR = ROOT / "outputs" / "keyframes"
WAN22_DIR = ROOT / "outputs" / "video" / "wan22"
SHOTS_DIR = ROOT / "outputs" / "video" / "shots"
FPS = 24
WIDTH = 1280
HEIGHT = 720


def _zoompan_filter(motion_type: str, total_frames: int) -> str:
    """Build a smooth Ken Burns zoompan filter expression for a given motion type."""
    n = max(1, total_frames)
    if motion_type == "zoom_out":
        z_expr = f"1.12-0.12*(on/{n})"
        x_expr = "iw/2-(iw/zoom/2)"
        y_expr = "ih/2-(ih/zoom/2)"
    elif motion_type == "pan_right":
        z_expr = "1.10"
        x_expr = f"(iw-iw/zoom)*(on/{n})"
        y_expr = "ih/2-(ih/zoom/2)"
    elif motion_type == "pan_left":
        z_expr = "1.10"
        x_expr = f"(iw-iw/zoom)*(1-on/{n})"
        y_expr = "ih/2-(ih/zoom/2)"
    elif motion_type == "gentle_drift":
        z_expr = f"1.04+0.06*(on/{n})"
        x_expr = f"iw/2-(iw/zoom/2)+18*sin(on/{n}*PI)"
        y_expr = "ih/2-(ih/zoom/2)"
    elif motion_type == "static":
        z_expr = "1.0"
        x_expr = "0"
        y_expr = "0"
    else:  # push_in default
        z_expr = f"1.0+0.12*(on/{n})"
        x_expr = "iw/2-(iw/zoom/2)"
        y_expr = "ih/2-(ih/zoom/2)"

    return (
        f"scale=3840:-1,"
        f"zoompan=z='{z_expr}':x='{x_expr}':y='{y_expr}':d={n}:s={WIDTH}x{HEIGHT}:fps={FPS},"
        f"format=yuv420p"
    )


def _render_ken_burns(keyframe_path: Path, output_path: Path, duration_s: int, motion_type: str) -> None:
    """Animate a static keyframe into a 24fps H.264 clip using FFmpeg zoompan."""
    ffmpeg = find_binary("ffmpeg")
    total_frames = duration_s * FPS
    vf = _zoompan_filter(motion_type, total_frames)
    # Feed a single still frame (no -loop 1) so zoompan expands it to exactly total_frames.
    run_subprocess([
        ffmpeg,
        "-y",
        "-i", str(keyframe_path),
        "-vf", vf,
        "-frames:v", str(total_frames),
        "-r", str(FPS),
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "18",
        "-pix_fmt", "yuv420p",
        "-an",
        str(output_path),
    ])


def _normalize_wan_clip(wan_clip_path: Path, output_path: Path, duration_s: int) -> None:
    """Stretch and smoothly interpolate a Wan 2.2 clip across the full shot duration without freezing."""
    ffmpeg = find_binary("ffmpeg")
    src_dur = max(0.5, probe_duration_seconds(wan_clip_path))
    pts_scale = duration_s / src_dur
    # Smoothly span the entire shot duration with blended frame interpolation + gentle camera drift (zero freeze).
    run_subprocess([
        ffmpeg,
        "-y",
        "-i", str(wan_clip_path),
        "-t", str(duration_s),
        "-vf", (
            f"setpts={pts_scale:.4f}*PTS,"
            f"minterpolate=fps={FPS}:mi_mode=blend,"
            f"scale=1360:765:force_original_aspect_ratio=increase:flags=lanczos,"
            f"crop={WIDTH}:{HEIGHT}:x='(iw-{WIDTH})/2*(1+0.4*sin(t*0.45))':y='(ih-{HEIGHT})/2',"
            f"setsar=1,format=yuv420p"
        ),
        "-r", str(FPS),
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "18",
        "-an",
        str(output_path),
    ])


def main(force: bool = False, source: str | None = None) -> None:
    storyboard = load_storyboard()
    SHOTS_DIR.mkdir(parents=True, exist_ok=True)
    cache = CacheManager("shots")
    default_seed = storyboard.get("default_seed", 4200)
    video_mode = source or storyboard.get("video_mode", "auto")

    wan_metrics_path = WAN22_DIR / "wan22_metrics.json"
    wan_metrics = {}
    if wan_metrics_path.exists():
        wan_metrics = json.loads(wan_metrics_path.read_text(encoding="utf-8"))

    print(f"Starting moving shots stage (mode={video_mode})...\n")

    for shot in storyboard["shots"]:
        shot_id = shot["id"]
        duration_s = int(shot["duration_seconds"])
        motion_type = shot.get("motion_type", "push_in")
        seed = shot.get("seed", default_seed)
        keyframe_path = KEYFRAMES_DIR / f"{shot_id}.png"

        if not keyframe_path.exists():
            print(f"ERROR: Missing keyframe {keyframe_path}. Run keyframes.py first.")
            sys.exit(1)

        wan_clip_path = WAN22_DIR / f"{shot_id}.mp4"
        if video_mode == "ken_burns":
            using_wan = False
        elif video_mode == "wan22":
            if not wan_clip_path.exists():
                print(f"ERROR: video_mode='wan22' requested but missing {wan_clip_path}.")
                sys.exit(1)
            using_wan = True
        else:
            using_wan = wan_clip_path.exists()
        source_hash = (
            file_sha256(wan_clip_path) if using_wan else file_sha256(keyframe_path)
        )

        input_hash = compute_hash({
            "normalizer_version": 2,
            "shot_id": shot_id,
            "source_hash": source_hash,
            "using_wan": using_wan,
            "duration_seconds": duration_s,
            "motion_type": motion_type,
            "motion_prompt": shot["motion_prompt"],
            "seed": seed,
        })
        output_path = SHOTS_DIR / f"{shot_id}.mp4"
        active_provider = "kaggle-wan22" if using_wan else "local-ffmpeg"
        active_model = (
            wan_metrics.get(shot_id, {}).get("model", "Wan-AI/Wan2.2-TI2V-5B-Diffusers")
            if using_wan
            else f"ffmpeg-ken-burns-{motion_type}"
        )

        if not force and cache.is_valid(shot_id, input_hash, output_path):
            print(f"  [CACHE HIT] {shot_id} -> {output_path.name}")
            log_run(
                stage="shots",
                shot_id=shot_id,
                provider=active_provider,
                model=active_model,
                parameters={"duration_seconds": duration_s, "motion_type": motion_type},
                seed=seed,
                latency_ms=0.0,
                cache_hit=True,
                status="cached",
                output_path=output_path,
            )
            continue

        start = time.perf_counter()
        try:
            if using_wan:
                _normalize_wan_clip(wan_clip_path, output_path, duration_s)
                gpu_minutes = float(wan_metrics.get(shot_id, {}).get("gpu_minutes", 0.0))
            else:
                _render_ken_burns(keyframe_path, output_path, duration_s, motion_type)
                gpu_minutes = 0.0

            latency_ms = (time.perf_counter() - start) * 1000
            cache.update(shot_id, input_hash, output_path)
            log_run(
                stage="shots",
                shot_id=shot_id,
                provider=active_provider,
                model=active_model,
                parameters={
                    "duration_seconds": duration_s,
                    "motion_type": motion_type,
                    "resolution": f"{WIDTH}x{HEIGHT}",
                    "fps": FPS,
                },
                seed=seed,
                latency_ms=latency_ms,
                gpu_minutes=gpu_minutes,
                cache_hit=False,
                status="success",
                output_path=output_path,
            )
            print(f"  [GENERATED] {shot_id} ({active_model}, {latency_ms:.0f} ms)")
        except Exception as error:
            latency_ms = (time.perf_counter() - start) * 1000
            log_run(
                stage="shots",
                shot_id=shot_id,
                provider=active_provider,
                model=active_model,
                parameters={"duration_seconds": duration_s, "motion_type": motion_type},
                seed=seed,
                latency_ms=latency_ms,
                cache_hit=False,
                status="error",
                output_path=output_path,
                error=str(error),
            )
            print(f"ERROR: Moving shot failed for {shot_id}: {error}")
            sys.exit(1)

    print("\nSUCCESS: Moving shots stage completed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Create 24fps moving shots from keyframes or Wan 2.2 clips.")
    parser.add_argument("--force", action="store_true", help="Ignore cache and regenerate all moving shots.")
    parser.add_argument(
        "--source",
        choices=["auto", "ken_burns", "wan22"],
        default=None,
        help="Override storyboard.json video_mode ('ken_burns' animates still keyframes directly).",
    )
    args = parser.parse_args()
    main(force=args.force, source=args.source)

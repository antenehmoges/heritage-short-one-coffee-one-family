import argparse
import json
import re
import sys
import textwrap
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.common import (
    CacheManager,
    compute_hash,
    ffmpeg_filter_path,
    file_sha256,
    find_binary,
    find_font,
    load_storyboard,
    log_run,
    probe_duration_seconds,
    run_subprocess,
)

NARRATION_DIR = ROOT / "outputs" / "audio" / "narration"
MUSIC_PATH = ROOT / "outputs" / "audio" / "music" / "score.wav"
SHOTS_DIR = ROOT / "outputs" / "video" / "shots"
VIDEO_DIR = ROOT / "outputs" / "video"
FPS = 24


def _format_srt_timestamp(seconds: float) -> str:
    """Format seconds as SRT timestamp HH:MM:SS,mmm."""
    total_ms = max(0, int(round(seconds * 1000)))
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def _balance_words_into_chunks(words: list[str], num_chunks: int) -> list[str]:
    """Partition words evenly across num_chunks so no orphan tail cue appears."""
    total_chars = sum(len(w) for w in words) + max(0, len(words) - 1)
    target = max(1, total_chars / num_chunks)
    chunks: list[list[str]] = []
    current: list[str] = []
    current_len = 0

    for idx, word in enumerate(words):
        remaining_words = len(words) - idx
        remaining_chunks = num_chunks - len(chunks)
        added_len = len(word) + (1 if current else 0)
        if (
            current
            and len(chunks) < num_chunks - 1
            and current_len + added_len > target
            and remaining_words >= remaining_chunks
        ):
            chunks.append(current)
            current = [word]
            current_len = len(word)
        else:
            current.append(word)
            current_len += added_len

    if current:
        chunks.append(current)
    return [" ".join(chunk) for chunk in chunks]


def _wrap_subtitle_chunks(text: str, max_chars: int = 40, max_lines: int = 2) -> list[str]:
    """Split text into balanced cues with at most max_lines lines of <= max_chars each."""
    cleaned = " ".join(text.strip().split())
    if not cleaned:
        return []

    initial_lines = textwrap.wrap(cleaned, width=max_chars)
    if len(initial_lines) <= max_lines:
        return ["\n".join(initial_lines)]

    words = cleaned.split(" ")
    num_chunks = (len(initial_lines) + max_lines - 1) // max_lines
    while num_chunks <= len(words):
        balanced_parts = _balance_words_into_chunks(words, num_chunks)
        wrapped_parts = [textwrap.wrap(part, width=max_chars) for part in balanced_parts]
        if all(1 <= len(lines) <= max_lines for lines in wrapped_parts):
            return ["\n".join(lines) for lines in wrapped_parts]
        num_chunks += 1

    return ["\n".join(initial_lines[i: i + max_lines]) for i in range(0, len(initial_lines), max_lines)]


def generate_srt(storyboard: dict, srt_path: Path) -> Path:
    """Write outputs/video/subtitles.srt aligned to shot boundaries."""
    cursor = 0.0
    cue_index = 1
    srt_blocks = []

    for shot in storyboard["shots"]:
        duration = float(shot["duration_seconds"])
        subtitle_text = shot.get("subtitle_en") or shot.get("narration", "")
        chunks = _wrap_subtitle_chunks(subtitle_text, max_chars=40, max_lines=2)

        if chunks:
            usable_dur = max(1.0, duration - 0.4)
            slice_dur = usable_dur / len(chunks)
            for idx, chunk in enumerate(chunks):
                start_t = cursor + 0.2 + idx * slice_dur
                end_t = start_t + slice_dur - 0.05
                srt_blocks.append(
                    f"{cue_index}\n"
                    f"{_format_srt_timestamp(start_t)} --> {_format_srt_timestamp(end_t)}\n"
                    f"{chunk}\n"
                )
                cue_index += 1

        cursor += duration

    srt_path.write_text("\n".join(srt_blocks), encoding="utf-8")
    return srt_path


def check_narration_timing(
    storyboard: dict,
    narration_dir: Path = NARRATION_DIR,
    lead_in_seconds: float = 0.25,
    tail_pad_seconds: float = 0.15,
) -> list[dict]:
    """Check narration audio durations against shot durations and flag potential overlaps."""
    timings = []
    for shot in storyboard["shots"]:
        shot_id = shot["id"]
        shot_dur = float(shot["duration_seconds"])
        wav_path = narration_dir / f"{shot_id}.wav"
        if not wav_path.exists():
            raise FileNotFoundError(f"Missing narration audio: {wav_path}")

        actual_dur = probe_duration_seconds(wav_path)
        max_allowed = max(0.5, shot_dur - lead_in_seconds - tail_pad_seconds)
        overrun = actual_dur > max_allowed
        if overrun:
            print(
                f"  WARNING: Narration for '{shot_id}' ({actual_dur:.2f}s) exceeds "
                f"shot window ({max_allowed:.2f}s of {shot_dur:.2f}s). "
                "Trimming tail to prevent overlapping the next shot."
            )
        timings.append({
            "shot_id": shot_id,
            "wav_path": wav_path,
            "shot_duration_s": shot_dur,
            "actual_duration_s": round(actual_dur, 3),
            "max_allowed_s": round(max_allowed, 3),
            "overrun": overrun,
        })
    return timings


def _build_mixed_audio(
    storyboard: dict,
    total_duration: float,
    mixed_audio_path: Path,
) -> dict:
    """Mix narration + sidechain-ducked score and apply two-pass EBU R128 loudnorm."""
    ffmpeg = find_binary("ffmpeg")
    narration_track = VIDEO_DIR / "_narration_track.wav"
    ducked_mix = VIDEO_DIR / "_ducked_raw.wav"

    timings = check_narration_timing(storyboard, NARRATION_DIR)
    overrun_shots = [entry["shot_id"] for entry in timings if entry["overrun"]]

    # 1. Build continuous narration stem aligned to each shot's start timestamp.
    cmd = [ffmpeg, "-y", "-f", "lavfi", "-i", f"anullsrc=r=48000:cl=stereo:d={total_duration:.2f}"]
    filter_parts = ["[0:a]volume=1.0[base]"]
    mix_labels = ["[base]"]

    cursor_ms = 0
    for idx, entry in enumerate(timings, start=1):
        wav_path = entry["wav_path"]
        cmd.extend(["-i", str(wav_path)])
        delay_ms = cursor_ms + 250
        max_allowed = entry["max_allowed_s"]
        trim_filter = ""
        if entry["overrun"]:
            fade_start = max(0.0, max_allowed - 0.15)
            trim_filter = f"atrim=0:{max_allowed:.3f},afade=t=out:st={fade_start:.3f}:d=0.15,"
        filter_parts.append(
            f"[{idx}:a]{trim_filter}aformat=sample_rates=48000:channel_layouts=stereo,"
            f"adelay={delay_ms}|{delay_ms}[v{idx}]"
        )
        mix_labels.append(f"[v{idx}]")
        cursor_ms += int(entry["shot_duration_s"]) * 1000

    filter_parts.append(
        f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:normalize=0[narr]"
    )
    cmd.extend([
        "-filter_complex", ";".join(filter_parts),
        "-map", "[narr]",
        "-t", f"{total_duration:.2f}",
        "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
        str(narration_track),
    ])
    run_subprocess(cmd)

    # 2. Duck score under narration with sidechaincompress and sum stems.
    if not MUSIC_PATH.exists():
        raise FileNotFoundError(f"Missing musical score: {MUSIC_PATH}")

    run_subprocess([
        ffmpeg,
        "-y",
        "-i", str(MUSIC_PATH),
        "-i", str(narration_track),
        "-filter_complex", (
            "[0:a]dynaudnorm=f=150:g=15,volume=0.65[music_bed];"
            "[1:a]asplit=2[voice_sc][voice_mix];"
            "[music_bed][voice_sc]sidechaincompress="
            "threshold=0.015:ratio=5:attack=150:release=500[ducked];"
            "[ducked][voice_mix]amix=inputs=2:duration=longest:normalize=0[out]"
        ),
        "-map", "[out]",
        "-t", f"{total_duration:.2f}",
        "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
        str(ducked_mix),
    ])

    # 3. Two-pass EBU R128 loudness normalization targeting -14 LUFS / -1 dBTP.
    pass1 = run_subprocess([
        ffmpeg,
        "-y",
        "-i", str(ducked_mix),
        "-af", "loudnorm=I=-14:TP=-1.0:LRA=11:print_format=json",
        "-f", "null",
        "-",
    ])
    json_match = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", pass1.stderr, re.DOTALL)
    loudnorm_stats = {}
    if json_match:
        stats = json.loads(json_match.group(0))
        loudnorm_stats = stats
        pass2_filter = (
            f"loudnorm=I=-14:TP=-1.0:LRA=11:"
            f"measured_I={stats['input_i']}:"
            f"measured_TP={stats['input_tp']}:"
            f"measured_LRA={stats['input_lra']}:"
            f"measured_thresh={stats['input_thresh']}:"
            f"offset={stats['target_offset']}:linear=true"
        )
    else:
        pass2_filter = "loudnorm=I=-14:TP=-1.0:LRA=11"

    run_subprocess([
        ffmpeg,
        "-y",
        "-i", str(ducked_mix),
        "-af", pass2_filter,
        "-ar", "48000",
        "-ac", "2",
        "-c:a", "pcm_s16le",
        str(mixed_audio_path),
    ])

    narration_track.unlink(missing_ok=True)
    ducked_mix.unlink(missing_ok=True)
    return {
        "input_i_lufs": loudnorm_stats.get("input_i"),
        "output_i_lufs": loudnorm_stats.get("output_i"),
        "output_tp_db": loudnorm_stats.get("output_tp"),
        "narration_overrun_shots": overrun_shots,
    }


def _render_end_card(
    *,
    storyboard: dict,
    width: int,
    height: int,
    output_path: Path,
) -> None:
    """Render a visible AI-disclosure end card at the target aspect ratio."""
    ffmpeg = find_binary("ffmpeg")
    end_cfg = storyboard.get("end_card", {
        "duration_seconds": 3,
        "title": "One Coffee, One Family",
        "subtitle": "Made with AI",
    })
    dur = int(end_cfg.get("duration_seconds", 3))
    amharic_title = storyboard.get("title", "")
    english_title = storyboard.get("title_en", end_cfg.get("title", "One Coffee, One Family"))
    ethiopic_font = find_font(prefer_ethiopic=True)
    latin_font = find_font(prefer_ethiopic=False)

    subtitle_text = end_cfg.get("subtitle", "Made with AI")
    sub_lines = textwrap.wrap(subtitle_text, width=42)[:2]
    am_file = output_path.with_suffix(".am.txt")
    en_file = output_path.with_suffix(".en.txt")
    sub1_file = output_path.with_suffix(".sub1.txt")
    sub2_file = output_path.with_suffix(".sub2.txt")
    am_file.write_text(amharic_title if ethiopic_font else english_title, encoding="utf-8")
    en_file.write_text(english_title, encoding="utf-8")
    sub1_file.write_text(sub_lines[0] if sub_lines else "Made with AI", encoding="utf-8")
    sub2_file.write_text(sub_lines[1] if len(sub_lines) > 1 else "", encoding="utf-8")

    am_font_arg = f":fontfile='{ffmpeg_filter_path(ethiopic_font or latin_font)}'" if (ethiopic_font or latin_font) else ""
    latin_font_arg = f":fontfile='{ffmpeg_filter_path(latin_font)}'" if latin_font else ""
    am_size = 52 if width > height else 46
    en_size = 36 if width > height else 32
    sub_size = 24 if width > height else 22

    try:
        draw_layers = [
            f"drawtext=textfile='{ffmpeg_filter_path(am_file)}'{am_font_arg}"
            f":fontcolor=0xF5E6CC:fontsize={am_size}:x=(w-text_w)/2:y=h/2-105",
        ]
        if ethiopic_font and english_title:
            draw_layers.append(
                f"drawtext=textfile='{ffmpeg_filter_path(en_file)}'{latin_font_arg}"
                f":fontcolor=0xF5E6CC@0.88:fontsize={en_size}:x=(w-text_w)/2:y=h/2-35"
            )
        draw_layers.append(
            f"drawtext=textfile='{ffmpeg_filter_path(sub1_file)}'{latin_font_arg}"
            f":fontcolor=0xE0A854:fontsize={sub_size}:x=(w-text_w)/2:y=h/2+35"
        )
        if len(sub_lines) > 1:
            draw_layers.append(
                f"drawtext=textfile='{ffmpeg_filter_path(sub2_file)}'{latin_font_arg}"
                f":fontcolor=0xE0A854:fontsize={sub_size}:x=(w-text_w)/2:y=h/2+72"
            )
        vf = (
            ",".join(draw_layers)
            + f",fade=t=in:st=0:d=0.4,fade=t=out:st={max(0.5, dur - 0.5):.2f}:d=0.5,format=yuv420p"
        )
        run_subprocess([
            ffmpeg,
            "-y",
            "-f", "lavfi",
            "-i", f"color=c=0x16110D:s={width}x{height}:r={FPS}:d={dur}",
            "-vf", vf,
            "-r", str(FPS),
            "-c:v", "libx264",
            "-preset", "medium",
            "-crf", "18",
            "-pix_fmt", "yuv420p",
            "-an",
            str(output_path),
        ])
    finally:
        am_file.unlink(missing_ok=True)
        en_file.unlink(missing_ok=True)
        sub1_file.unlink(missing_ok=True)
        sub2_file.unlink(missing_ok=True)


def _assemble_aspect(
    *,
    storyboard: dict,
    mode: str,
    width: int,
    height: int,
    srt_path: Path,
    mixed_audio_path: Path,
    output_path: Path,
    total_duration: float,
) -> None:
    """Assemble and encode one aspect ratio (16:9 or 9:16) with burned subtitles and end card."""
    ffmpeg = find_binary("ffmpeg")
    is_vertical = height > width
    margin_v = 36 if is_vertical else 22
    font_size = 8 if is_vertical else 15
    sub_filter = (
        f"subtitles='{ffmpeg_filter_path(srt_path)}':"
        f"force_style='FontName=Arial,FontSize={font_size},"
        f"PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,"
        f"BackColour=&H80000000,BorderStyle=3,Outline=1,Shadow=0,MarginV={margin_v}'"
    )

    end_card_path = VIDEO_DIR / f"_end_card_{width}x{height}.mp4"
    _render_end_card(storyboard=storyboard, width=width, height=height, output_path=end_card_path)

    story_video = VIDEO_DIR / f"_story_{width}x{height}.mp4"
    concat_file = VIDEO_DIR / f"_concat_{width}x{height}.txt"

    try:
        if mode == "radio-cut":
            story_dur = float(storyboard["target_duration_seconds"])
            run_subprocess([
                ffmpeg,
                "-y",
                "-f", "lavfi",
                "-i", f"color=c=0x0A0A0A:s={width}x{height}:r={FPS}:d={story_dur:.2f}",
                "-vf", f"{sub_filter},format=yuv420p",
                "-r", str(FPS),
                "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p",
                "-an",
                str(story_video),
            ])
        else:
            # Concatenate all shot clips and scale/crop cleanly to target aspect ratio + burn subtitles.
            raw_concat_list = []
            for shot in storyboard["shots"]:
                clip = SHOTS_DIR / f"{shot['id']}.mp4"
                if not clip.exists():
                    raise FileNotFoundError(f"Missing moving shot clip: {clip}")
                raw_concat_list.append(f"file '{clip.resolve().as_posix()}'")
            concat_file.write_text("\n".join(raw_concat_list), encoding="utf-8")

            scale_crop = (
                f"scale=-1:{height}:flags=lanczos,crop={width}:{height},setsar=1"
                if is_vertical
                else f"scale={width}:{height}:force_original_aspect_ratio=increase:flags=lanczos,crop={width}:{height},setsar=1"
            )
            fade_out_start = max(0.5, float(storyboard["target_duration_seconds"]) - 0.8)
            run_subprocess([
                ffmpeg,
                "-y",
                "-f", "concat",
                "-safe", "0",
                "-i", str(concat_file),
                "-vf", f"{scale_crop},{sub_filter},fade=t=out:st={fade_out_start:.2f}:d=0.8,format=yuv420p",
                "-r", str(FPS),
                "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
                "-an",
                str(story_video),
            ])

        # Concatenate story video + end card, and mux final normalized audio.
        final_concat = VIDEO_DIR / f"_final_concat_{width}x{height}.txt"
        final_concat.write_text(
            f"file '{story_video.resolve().as_posix()}'\n"
            f"file '{end_card_path.resolve().as_posix()}'\n",
            encoding="utf-8",
        )
        try:
            run_subprocess([
                ffmpeg,
                "-y",
                "-f", "concat",
                "-safe", "0",
                "-i", str(final_concat),
                "-i", str(mixed_audio_path),
                "-map", "0:v:0",
                "-map", "1:a:0",
                "-c:v", "copy",
                "-c:a", "aac",
                "-b:a", "192k",
                "-ar", "48000",
                "-t", f"{total_duration:.2f}",
                "-movflags", "+faststart",
                str(output_path),
            ])
        finally:
            final_concat.unlink(missing_ok=True)
    finally:
        end_card_path.unlink(missing_ok=True)
        story_video.unlink(missing_ok=True)
        concat_file.unlink(missing_ok=True)


def main(mode: str = "final", force: bool = False) -> None:
    storyboard = load_storyboard()
    VIDEO_DIR.mkdir(parents=True, exist_ok=True)
    end_card_dur = int(storyboard.get("end_card", {}).get("duration_seconds", 3))
    total_duration = float(storyboard["target_duration_seconds"] + end_card_dur)

    srt_path = generate_srt(storyboard, VIDEO_DIR / "subtitles.srt")
    mixed_audio_path = VIDEO_DIR / "mixed_audio.wav"

    # Compute deterministic input hash over narration, score, subtitle, and (for final) shot clips.
    dep_hashes = {
        "mode": mode,
        "end_card": storyboard.get("end_card"),
        "srt_hash": file_sha256(srt_path),
        "music_hash": file_sha256(MUSIC_PATH) if MUSIC_PATH.exists() else None,
        "narration_hashes": {
            s["id"]: file_sha256(NARRATION_DIR / f"{s['id']}.wav")
            for s in storyboard["shots"]
            if (NARRATION_DIR / f"{s['id']}.wav").exists()
        },
        "shot_hashes": (
            {
                s["id"]: file_sha256(SHOTS_DIR / f"{s['id']}.mp4")
                for s in storyboard["shots"]
                if (SHOTS_DIR / f"{s['id']}.mp4").exists()
            }
            if mode == "final"
            else {}
        ),
    }
    input_hash = compute_hash(dep_hashes)

    prefix = "radio_cut" if mode == "radio-cut" else "final"
    out_16x9 = VIDEO_DIR / f"{prefix}_16x9.mp4"
    out_9x16 = VIDEO_DIR / f"{prefix}_9x16.mp4"
    cache = CacheManager("assemble")
    cache_key = f"{mode}_bundle"

    print(f"Starting assembly stage (mode={mode})...\n")

    if not force and cache.is_valid(cache_key, input_hash, out_16x9) and out_9x16.exists():
        print(f"  [CACHE HIT] {out_16x9.name} & {out_9x16.name}")
        log_run(
            stage="assemble",
            shot_id="all",
            provider="local-ffmpeg",
            model=f"ffmpeg-assemble-{mode}",
            parameters={"aspect_ratios": ["16:9", "9:16"]},
            seed=None,
            latency_ms=0.0,
            cache_hit=True,
            status="cached",
            output_path=out_9x16,
        )
        print("\nSUCCESS: Assembly stage completed.")
        return

    start = time.perf_counter()
    try:
        loudnorm_stats = _build_mixed_audio(storyboard, total_duration, mixed_audio_path)

        for label, dims, out_file in [
            ("16:9", (1920, 1080), out_16x9),
            ("9:16", (1080, 1920), out_9x16),
        ]:
            _assemble_aspect(
                storyboard=storyboard,
                mode=mode,
                width=dims[0],
                height=dims[1],
                srt_path=srt_path,
                mixed_audio_path=mixed_audio_path,
                output_path=out_file,
                total_duration=total_duration,
            )
            dur = probe_duration_seconds(out_file)
            print(f"  [EXPORTED] {label} -> {out_file.name} ({dur:.2f}s)")

        latency_ms = (time.perf_counter() - start) * 1000
        cache.update(cache_key, input_hash, out_16x9)
        log_run(
            stage="assemble",
            shot_id="all",
            provider="local-ffmpeg",
            model=f"ffmpeg-assemble-{mode}",
            parameters={
                "aspect_ratios": ["16:9", "9:16"],
                "duration_seconds": total_duration,
                **loudnorm_stats,
            },
            seed=None,
            latency_ms=latency_ms,
            cache_hit=False,
            status="success",
            output_path=out_9x16,
        )
    except Exception as error:
        latency_ms = (time.perf_counter() - start) * 1000
        log_run(
            stage="assemble",
            shot_id="all",
            provider="local-ffmpeg",
            model=f"ffmpeg-assemble-{mode}",
            parameters={"mode": mode},
            seed=None,
            latency_ms=latency_ms,
            cache_hit=False,
            status="error",
            output_path=out_9x16,
            error=str(error),
        )
        print(f"ERROR: Assembly failed: {error}")
        sys.exit(1)

    print("\nSUCCESS: Assembly stage completed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Assemble narration, score, shots, subtitles, and AI end card.")
    parser.add_argument(
        "--mode",
        choices=["radio-cut", "final"],
        default="final",
        help="Build the Phase 1 radio cut (black screen) or the final cut.",
    )
    parser.add_argument("--force", action="store_true", help="Ignore cache and re-encode outputs.")
    args = parser.parse_args()
    main(mode=args.mode, force=args.force)

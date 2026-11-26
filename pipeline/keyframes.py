import argparse
import base64
import json
import os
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
    file_sha256,
    find_binary,
    find_font,
    ffmpeg_filter_path,
    http_post_json,
    load_env,
    load_storyboard,
    log_run,
    retry_call,
    run_subprocess,
)

PROMPTS_PATH = ROOT / "outputs" / "prompts" / "prompts.json"
KEYFRAMES_DIR = ROOT / "outputs" / "keyframes"
IMPORTED_KEYFRAMES_DIR = KEYFRAMES_DIR / "imported"

# Warm golden-hour palette colors per shot for deterministic offline storyboard slates.
SHOT_PALETTES = [
    ("0x3B2314", "0xD98A3C"),
    ("0x2E241E", "0xE0A854"),
    ("0x452818", "0xC97B36"),
    ("0x362219", "0xDFA04A"),
    ("0x3A2115", "0xEAA64B"),
    ("0x4B2B18", "0xE29B47"),
    ("0x3F261A", "0xD69142"),
    ("0x2A1C14", "0xC88A44"),
]


def _supports_reference_image(model: str) -> bool:
    """Return True for Cloudflare Workers AI models that support image conditioning."""
    lowered = model.lower()
    return "flux-2" in lowered or "img2img" in lowered


def _generate_cloudflare_image(
    *,
    prompt: str,
    seed: int,
    account_id: str,
    api_token: str,
    model: str,
    output_path: Path,
    reference_image_path: Path | None = None,
    width: int = 1280,
    height: int = 720,
) -> dict:
    """Call Cloudflare Workers AI image model and write a PNG keyframe."""
    url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model}"
    headers = {"Authorization": f"Bearer {api_token}"}
    payload: dict = {
        "prompt": prompt,
        "seed": seed,
        "width": width,
        "height": height,
        "num_steps": 4 if "schnell" in model or "klein" in model else 8,
    }
    used_ref_conditioning = False
    if reference_image_path is not None and reference_image_path.exists() and _supports_reference_image(model):
        # FLUX.2 klein supports base64 image input conditioning when supplied; text-only models do not.
        payload["image_b64"] = base64.b64encode(reference_image_path.read_bytes()).decode("ascii")
        used_ref_conditioning = True

    raw_bytes, resp_headers = retry_call(
        lambda: http_post_json(url, payload, headers=headers, timeout=120)
    )
    content_type = resp_headers.get("Content-Type", "").lower()

    if "application/json" in content_type:
        data = json.loads(raw_bytes.decode("utf-8"))
        b64_image = data.get("result", {}).get("image")
        if not b64_image:
            raise RuntimeError(f"Unexpected Cloudflare JSON response: {data}")
        image_bytes = base64.b64decode(b64_image)
    else:
        image_bytes = raw_bytes

    tmp_img = output_path.with_suffix(".raw.img")
    tmp_img.write_bytes(image_bytes)
    try:
        ffmpeg = find_binary("ffmpeg")
        run_subprocess([
            ffmpeg, "-y", "-i", str(tmp_img),
            "-vf", f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}",
            "-frames:v", "1",
            str(output_path),
        ])
    finally:
        tmp_img.unlink(missing_ok=True)

    return {
        "width": width,
        "height": height,
        "num_steps": payload["num_steps"],
        "reference_image_conditioned": used_ref_conditioning,
    }


def _generate_offline_slate(
    *,
    title: str,
    body: str,
    palette_idx: int,
    output_path: Path,
    width: int = 1280,
    height: int = 720,
) -> None:
    """Render a warm cinematic storyboard keyframe slate via FFmpeg for offline runs."""
    ffmpeg = find_binary("ffmpeg")
    bg_color, accent_color = SHOT_PALETTES[palette_idx % len(SHOT_PALETTES)]
    font_path = find_font(prefer_ethiopic=False)
    font_arg = f":fontfile='{ffmpeg_filter_path(font_path)}'" if font_path else ""

    wrapped_body = "\n".join(textwrap.wrap(body, width=30)[:6])
    title_file = output_path.with_suffix(".title.txt")
    body_file = output_path.with_suffix(".body.txt")
    title_file.write_text(title, encoding="utf-8")
    body_file.write_text(wrapped_body, encoding="utf-8")

    try:
        filter_chain = (
            f"drawbox=x=456:y=48:w=368:h={height - 96}:color={accent_color}@0.35:t=2,"
            f"drawbox=x=468:y={height // 2 - 150}:w=344:h=300:color=black@0.45:t=fill,"
            f"drawtext=textfile='{ffmpeg_filter_path(title_file)}'{font_arg}"
            f":fontcolor={accent_color}:fontsize=24:x=(w-text_w)/2:y=h/2-115,"
            f"drawtext=textfile='{ffmpeg_filter_path(body_file)}'{font_arg}"
            f":fontcolor=white@0.92:fontsize=16:line_spacing=8:x=(w-text_w)/2:y=h/2-40"
        )
        run_subprocess([
            ffmpeg,
            "-y",
            "-f", "lavfi",
            "-i", f"color=c={bg_color}:s={width}x{height}:d=1",
            "-vf", filter_chain,
            "-frames:v", "1",
            str(output_path),
        ])
    finally:
        title_file.unlink(missing_ok=True)
        body_file.unlink(missing_ok=True)


def _ensure_item(
    *,
    cache: CacheManager,
    item_id: str,
    prompt_text: str,
    slate_title: str,
    slate_body: str,
    palette_idx: int,
    seed: int,
    extra_hash_data: dict,
    output_path: Path,
    account_id: str,
    api_token: str,
    model: str,
    force: bool,
    reference_image_path: Path | None = None,
) -> str:
    """Generate or reuse a cached keyframe/reference image and log to runs.jsonl."""
    imported_path = IMPORTED_KEYFRAMES_DIR / f"{item_id}.png"
    using_imported = imported_path.exists()
    has_cf = bool(account_id and api_token)
    if using_imported:
        if item_id in {"ref_style", "ref_father", "ref_mother"}:
            active_provider = "antigravity-image-generator"
            active_model = "antigravity-image-generator"
        else:
            active_provider = "kaggle-gpu"
            active_model = "stabilityai/sdxl-turbo"
    elif has_cf:
        active_provider = "cloudflare-workers-ai"
        active_model = model
    else:
        active_provider = "local-ffmpeg"
        active_model = "ffmpeg-storyboard-card"

    input_hash = compute_hash({
        "item_id": item_id,
        "prompt": prompt_text,
        "seed": seed,
        "model": active_model,
        "imported_hash": file_sha256(imported_path) if using_imported else None,
        **extra_hash_data,
    })

    if not force and cache.is_valid(item_id, input_hash, output_path):
        print(f"  [CACHE HIT] {item_id} -> {output_path.name}")
        log_run(
            stage="keyframes",
            shot_id=item_id,
            provider=active_provider,
            model=active_model,
            parameters={"seed": seed},
            seed=seed,
            latency_ms=0.0,
            cache_hit=True,
            status="cached",
            output_path=output_path,
        )
        return file_sha256(output_path)

    start = time.perf_counter()
    try:
        if using_imported:
            ffmpeg = find_binary("ffmpeg")
            run_subprocess([
                ffmpeg, "-y", "-i", str(imported_path),
                "-vf", "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720",
                "-frames:v", "1", str(output_path),
            ])
            meta = {"mode": "imported-gpu-keyframe", "is_ai_generated": True, "width": 1280, "height": 720}
        elif has_cf:
            meta = _generate_cloudflare_image(
                prompt=prompt_text,
                seed=seed,
                account_id=account_id,
                api_token=api_token,
                model=model,
                output_path=output_path,
                reference_image_path=reference_image_path,
            )
        else:
            _generate_offline_slate(
                title=slate_title,
                body=slate_body,
                palette_idx=palette_idx,
                output_path=output_path,
            )
            meta = {
                "mode": "offline-fallback",
                "is_ai_generated": False,
                "width": 1280,
                "height": 720,
            }

        latency_ms = (time.perf_counter() - start) * 1000
        cache.update(item_id, input_hash, output_path)
        log_run(
            stage="keyframes",
            shot_id=item_id,
            provider=active_provider,
            model=active_model,
            parameters=meta,
            seed=seed,
            latency_ms=latency_ms,
            cache_hit=False,
            status="success",
            output_path=output_path,
        )
        print(f"  [GENERATED] {item_id} -> {output_path.name} ({latency_ms:.0f} ms)")
        return file_sha256(output_path)
    except Exception as error:
        latency_ms = (time.perf_counter() - start) * 1000
        log_run(
            stage="keyframes",
            shot_id=item_id,
            provider=active_provider,
            model=active_model,
            parameters={"seed": seed},
            seed=seed,
            latency_ms=latency_ms,
            cache_hit=False,
            status="error",
            output_path=output_path,
            error=str(error),
        )
        print(f"ERROR: Keyframe failed for {item_id}: {error}")
        sys.exit(1)


def main(force: bool = False, offline_fallback: bool = False) -> None:
    load_env()
    storyboard = load_storyboard()

    if not PROMPTS_PATH.exists():
        print("ERROR: outputs/prompts/prompts.json not found. Run generate_prompts.py first.")
        sys.exit(1)

    prompts = json.loads(PROMPTS_PATH.read_text(encoding="utf-8"))
    account_id = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip()
    api_token = os.environ.get("CLOUDFLARE_API_TOKEN", "").strip()
    model = os.environ.get("CLOUDFLARE_IMAGE_MODEL", "@cf/black-forest-labs/flux-1-schnell").strip()

    has_imported = IMPORTED_KEYFRAMES_DIR.exists() and any(IMPORTED_KEYFRAMES_DIR.glob("*.png"))
    if (not account_id or not api_token) and not has_imported and not offline_fallback:
        print(
            "ERROR: CLOUDFLARE_ACCOUNT_ID / CLOUDFLARE_API_TOKEN not set and no imported "
            "keyframes found in outputs/keyframes/imported/. Set Cloudflare keys in .env, "
            "run notebooks/free_gpu_studio.ipynb, or rerun with --offline-fallback."
        )
        sys.exit(1)

    KEYFRAMES_DIR.mkdir(parents=True, exist_ok=True)
    cache = CacheManager("keyframes")
    default_seed = storyboard.get("default_seed", 4200)
    visual_style = storyboard["visual_style"]

    print(
        f"Starting keyframes stage "
        f"({'Cloudflare Workers AI' if (account_id and api_token) else 'offline fallback'})...\n"
    )

    # 1. Generate global style reference sheet first.
    style_ref_path = KEYFRAMES_DIR / "ref_style.png"
    style_ref_prompt = (
        f"Mood board and environment style reference sheet for an Ethiopian family short film. "
        f"Visual style: {visual_style} Warm golden-hour home interior, traditional jebena coffee set, "
        f"rich earthy palette, no characters, no text, no watermark."
    )
    style_ref_hash = _ensure_item(
        cache=cache,
        item_id="ref_style",
        prompt_text=style_ref_prompt,
        slate_title="STYLE REFERENCE SHEET",
        slate_body=visual_style,
        palette_idx=0,
        seed=default_seed,
        extra_hash_data={"type": "style_reference"},
        output_path=style_ref_path,
        account_id=account_id,
        api_token=api_token,
        model=model,
        force=force,
    )

    # 2. Generate character reference sheets conditioned on the global style reference.
    ref_hashes: dict[str, str] = {}
    for idx, character in enumerate(storyboard["characters"]):
        char_id = character["id"]
        ref_prompt = (
            f"Character design reference sheet, front and three-quarter view, "
            f"neutral warm background. {character['description']} Visual style: {visual_style} "
            f"No text, no watermark."
        )
        ref_path = KEYFRAMES_DIR / f"ref_{char_id}.png"
        ref_hashes[char_id] = _ensure_item(
            cache=cache,
            item_id=f"ref_{char_id}",
            prompt_text=ref_prompt,
            slate_title=f"REFERENCE SHEET: {char_id.upper()}",
            slate_body=character["description"],
            palette_idx=idx,
            seed=default_seed + idx,
            extra_hash_data={
                "type": "character_reference",
                "style_ref_hash": style_ref_hash,
            },
            output_path=ref_path,
            account_id=account_id,
            api_token=api_token,
            model=model,
            force=force,
            reference_image_path=style_ref_path,
        )

    # 3. Generate per-shot keyframes conditioned on style sheet + assigned character reference hashes.
    for idx, prompt_entry in enumerate(prompts):
        shot_id = prompt_entry["shot_id"]
        char_ids = prompt_entry.get("character_ids", [])
        assigned_refs = {
            cid: ref_hashes[cid]
            for cid in char_ids
            if cid in ref_hashes
        }
        primary_ref_path = (
            KEYFRAMES_DIR / f"ref_{char_ids[0]}.png"
            if char_ids
            else style_ref_path
        )
        out_path = KEYFRAMES_DIR / f"{shot_id}.png"
        _ensure_item(
            cache=cache,
            item_id=shot_id,
            prompt_text=prompt_entry["final_image_prompt"],
            slate_title=f"{shot_id.upper()} ({prompt_entry['duration_seconds']}s)",
            slate_body=f"{prompt_entry['purpose']} — {prompt_entry['image_prompt']}",
            palette_idx=idx,
            seed=prompt_entry.get("seed", default_seed + idx),
            extra_hash_data={
                "style_ref_hash": style_ref_hash,
                "assigned_refs": assigned_refs,
            },
            output_path=out_path,
            account_id=account_id,
            api_token=api_token,
            model=model,
            force=force,
            reference_image_path=primary_ref_path,
        )

    print("\nSUCCESS: Keyframes stage completed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate character reference sheets and shot keyframes.")
    parser.add_argument("--force", action="store_true", help="Ignore cache and regenerate all keyframes.")
    parser.add_argument(
        "--offline-fallback",
        action="store_true",
        help="Render local FFmpeg storyboard slate keyframes when Cloudflare credentials are absent.",
    )
    args = parser.parse_args()
    main(force=args.force, offline_fallback=args.offline_fallback)

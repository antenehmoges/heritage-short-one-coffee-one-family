import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.common import CacheManager, compute_hash, log_run

STORYBOARD_PATH = ROOT / "storyboard.json"
OUTPUT_DIR = ROOT / "outputs" / "prompts"


def build_character_map(characters):
    """Map each character ID to its exact description."""
    character_map = {}

    for character in characters:
        char_id = character["id"]
        if char_id in character_map:
            raise ValueError(f"Duplicate character ID '{char_id}'.")
        character_map[char_id] = character["description"]

    return character_map


def validate_and_format_characters(shot, character_map):
    """Validate shot character_ids and format assigned character descriptions."""
    shot_id = shot.get("id", "<unknown>")

    if "character_ids" not in shot:
        raise ValueError(f"Shot '{shot_id}' is missing required 'character_ids'.")

    character_ids = shot["character_ids"]
    if not isinstance(character_ids, list):
        raise ValueError(
            f"Shot '{shot_id}' field 'character_ids' must be a list."
        )

    unknown_ids = [
        char_id for char_id in character_ids if char_id not in character_map
    ]
    if unknown_ids:
        unknown_list = ", ".join(repr(cid) for cid in unknown_ids)
        raise ValueError(
            f"Shot '{shot_id}' references unknown character ID(s): {unknown_list}."
        )

    character_lines = "\n".join(
        f"{char_id}: {character_map[char_id]}"
        for char_id in character_ids
    )
    return character_ids, character_lines


def main(force: bool = False):
    print("Starting prompt generation...\n")
    start_time = time.perf_counter()

    try:
        with STORYBOARD_PATH.open("r", encoding="utf-8") as file:
            storyboard = json.load(file)

    except FileNotFoundError:
        print("ERROR: storyboard.json not found.")
        sys.exit(1)

    except json.JSONDecodeError as error:
        print(f"ERROR: Invalid storyboard JSON: {error}")
        sys.exit(1)

    characters = storyboard.get("characters", [])
    shots = storyboard.get("shots", [])
    visual_style = storyboard.get("visual_style", "")
    default_seed = storyboard.get("default_seed", 4200)

    if not shots:
        print("ERROR: No shots found in storyboard.")
        sys.exit(1)

    try:
        character_map = build_character_map(characters)
    except ValueError as error:
        print(f"ERROR: {error}")
        sys.exit(1)

    errors = []
    all_prompts = []
    shot_hashes = {}

    for shot in shots:
        try:
            character_ids, character_descriptions = (
                validate_and_format_characters(shot, character_map)
            )
        except ValueError as error:
            errors.append(str(error))
            continue

        if character_descriptions:
            character_section = (
                f"Character references:\n{character_descriptions}\n\n"
            )
        else:
            character_section = ""

        seed = shot.get("seed", default_seed)
        prompt = {
            "shot_id": shot["id"],
            "character_ids": character_ids,
            "seed": seed,
            "motion_type": shot.get("motion_type", "push_in"),
            "duration_seconds": shot["duration_seconds"],
            "purpose": shot["purpose"],
            "image_prompt": shot["image_prompt"],
            "final_image_prompt": (
                f"Visual style: {visual_style}\n\n"
                f"{character_section}"
                f"Shot purpose: {shot['purpose']}\n\n"
                f"Original image prompt: {shot['image_prompt']}\n\n"
                "Create a cinematic composition with appropriate camera "
                "framing, balanced visual composition, realistic lighting, "
                "detailed environment, and consistent character appearance. "
                "Preserve the specified visual style. Do not add text, "
                "subtitles, or watermarks."
            ),
            "motion_prompt": shot.get("motion_prompt", ""),
            "narration": shot.get("narration", ""),
            "subtitle_en": shot.get("subtitle_en", ""),
            "music_cue": shot.get("music_cue", "")
        }

        shot_hashes[shot["id"]] = compute_hash(prompt)
        all_prompts.append(prompt)

    if errors:
        for message in errors:
            print(f"ERROR: {message}")
        sys.exit(1)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    cache = CacheManager("prompts")
    regenerated = 0

    for prompt in all_prompts:
        shot_id = prompt["shot_id"]
        out_path = OUTPUT_DIR / f"{shot_id}.json"
        shot_hash = shot_hashes[shot_id]
        if not force and cache.is_valid(shot_id, shot_hash, out_path):
            continue

        with out_path.open("w", encoding="utf-8") as file:
            json.dump(prompt, file, ensure_ascii=False, indent=2)
        cache.update(shot_id, shot_hash, out_path)
        regenerated += 1

    combined_path = OUTPUT_DIR / "prompts.json"
    combined_hash = compute_hash(all_prompts)
    if force or not cache.is_valid("prompts_combined", combined_hash, combined_path):
        with combined_path.open("w", encoding="utf-8") as file:
            json.dump(all_prompts, file, ensure_ascii=False, indent=2)
        cache.update("prompts_combined", combined_hash, combined_path)

    latency_ms = (time.perf_counter() - start_time) * 1000
    log_run(
        stage="prompts",
        shot_id="all",
        provider="local",
        model="deterministic-prompt-builder",
        parameters={"shots": len(all_prompts), "regenerated": regenerated},
        seed=default_seed,
        latency_ms=latency_ms,
        cache_hit=(regenerated == 0 and not force),
        status="success",
        output_path=combined_path,
    )

    print(f"Characters loaded: {len(characters)}")
    print(f"Shots processed: {len(shots)}")
    print(f"Prompts generated/updated: {regenerated}/{len(all_prompts)}")
    print(f"Output directory: {OUTPUT_DIR}")
    print("\nSUCCESS: Prompt generation completed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate per-shot prompts from storyboard.json.")
    parser.add_argument("--force", action="store_true", help="Regenerate all prompt files ignoring cache.")
    args = parser.parse_args()
    main(force=args.force)

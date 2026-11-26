
import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator


# Find the project root directory.
ROOT = Path(__file__).resolve().parent.parent

# Define the locations of our two JSON files.
STORYBOARD_PATH = ROOT / "storyboard.json"
SCHEMA_PATH = ROOT / "schema" / "storyboard.schema.json"


def load_json(file_path):
    """Read a JSON file and return its contents."""
    with file_path.open("r", encoding="utf-8") as file:
        return json.load(file)


def validate_unique_ids(items, collection_name):
    """Check that every item in a collection has a unique ID."""
    ids = [item["id"] for item in items]

    if len(ids) != len(set(ids)):
        print(f"ERROR: Duplicate IDs found in {collection_name}.")
        return False

    return True


def validate_shot_character_ids(characters, shots):
    """Check that every character_ids entry in each shot exists in characters."""
    valid_character_ids = {character["id"] for character in characters}
    all_valid = True

    for shot in shots:
        shot_id = shot.get("id", "<unknown>")
        character_ids = shot.get("character_ids", [])

        for char_id in character_ids:
            if char_id not in valid_character_ids:
                print(
                    f"ERROR: Shot '{shot_id}' references unknown character ID "
                    f"'{char_id}'."
                )
                all_valid = False

    if all_valid:
        print("Character reference check passed.")

    return all_valid


def main():
    print("Starting storyboard validation...\n")

    # Step 1: Load the storyboard and its schema.
    try:
        storyboard = load_json(STORYBOARD_PATH)
        schema = load_json(SCHEMA_PATH)

    except FileNotFoundError as error:
        print(f"ERROR: File not found: {error.filename}")
        sys.exit(1)

    except json.JSONDecodeError as error:
        print(f"ERROR: Invalid JSON: {error}")
        sys.exit(1)

    # Step 2: Check that our schema itself is valid.
    try:
        Draft202012Validator.check_schema(schema)
    except Exception as error:
        print(f"ERROR: Invalid JSON Schema: {error}")
        sys.exit(1)

    # Step 3: Validate the storyboard against the schema.
    validator = Draft202012Validator(schema)
    errors = sorted(
        validator.iter_errors(storyboard),
        key=lambda error: list(error.absolute_path)
    )

    if errors:
        print("SCHEMA VALIDATION FAILED:")

        for error in errors:
            location = ".".join(str(part) for part in error.absolute_path)
            location = location or "root"
            print(f"- {location}: {error.message}")

        sys.exit(1)

    print("Schema validation passed.")

    # Step 4: Check that character IDs are unique.
    characters_valid = validate_unique_ids(
        storyboard["characters"], "characters"
    )

    # Step 5: Check that shot IDs are unique.
    shots_valid = validate_unique_ids(
        storyboard["shots"], "shots"
    )

    # Step 6: Check that all shot character_ids reference existing characters.
    character_refs_valid = validate_shot_character_ids(
        storyboard["characters"], storyboard["shots"]
    )

    # Step 7: Check that shot durations equal the target duration.
    actual_duration = sum(
        shot["duration_seconds"] for shot in storyboard["shots"]
    )

    expected_duration = storyboard["target_duration_seconds"]

    duration_valid = actual_duration == expected_duration

    if duration_valid:
        print(f"Duration check passed: {actual_duration} seconds.")
    else:
        print(
            f"ERROR: Shot durations total {actual_duration} seconds, "
            f"but the target is {expected_duration} seconds."
        )

    # Step 8: Report the final result.
    if characters_valid and shots_valid and character_refs_valid and duration_valid:
        print("\nSUCCESS: Storyboard passed all validation checks.")
        sys.exit(0)

    print("\nFAILED: Please fix the errors above.")
    sys.exit(1)


if __name__ == "__main__":
    main()

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _run_stage(script_name: str, extra_args: list[str]) -> None:
    cmd = [sys.executable, str(ROOT / "pipeline" / script_name), *extra_args]
    print(f"\n=== Running {script_name} {' '.join(extra_args)} ===")
    result = subprocess.run(cmd, cwd=str(ROOT), check=False)
    if result.returncode != 0:
        print(f"\nFAILED at stage {script_name} (exit code {result.returncode}).")
        sys.exit(result.returncode)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the Heritage Short end-to-end video production pipeline."
    )
    parser.add_argument(
        "--radio-cut",
        action="store_true",
        help="Run Phase 1 radio-cut pipeline (validate, prompts, narration, music, black-screen edit).",
    )
    parser.add_argument(
        "--offline-fallback",
        action="store_true",
        help="Allow local FFmpeg fallbacks when API keys or Kaggle GPU assets are not present.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Bypass SHA-256 stage caches and regenerate all outputs.",
    )
    args = parser.parse_args()

    force_flag = ["--force"] if args.force else []
    fallback_flag = ["--offline-fallback"] if args.offline_fallback else []

    _run_stage("validate.py", [])
    _run_stage("generate_prompts.py", force_flag)
    _run_stage("narration.py", [*force_flag, *fallback_flag])
    _run_stage("music.py", [*force_flag, *fallback_flag])

    if args.radio_cut:
        _run_stage("assemble.py", ["--mode", "radio-cut", *force_flag])
    else:
        _run_stage("keyframes.py", [*force_flag, *fallback_flag])
        _run_stage("shots.py", force_flag)
        _run_stage("assemble.py", ["--mode", "final", *force_flag])

    print("\nALL PIPELINE STAGES COMPLETED SUCCESSFULLY.")


if __name__ == "__main__":
    main()

import argparse
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def export_bundle(output_zip: Path) -> None:
    """Create a single zip containing storyboard.json and prompts.json for Kaggle/Colab."""
    prompts_json = ROOT / "outputs" / "prompts" / "prompts.json"
    storyboard_json = ROOT / "storyboard.json"
    if not prompts_json.exists():
        raise FileNotFoundError("Missing outputs/prompts/prompts.json. Run generate_prompts.py first.")

    with zipfile.ZipFile(output_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(storyboard_json, arcname="storyboard.json")
        zf.write(prompts_json, arcname="prompts.json")
        kf_dir = ROOT / "outputs" / "keyframes"
        if kf_dir.exists():
            for png in sorted(kf_dir.glob("*.png")):
                zf.write(png, arcname=f"keyframes/{png.name}")

    print(f"Exported GPU input bundle: {output_zip} ({output_zip.stat().st_size:,} bytes)")


def import_bundle(input_path: Path) -> None:
    """Import gpu_outputs.zip or an unzipped gpu_outputs/ folder into outputs/."""
    if not input_path.exists():
        raise FileNotFoundError(f"Path not found: {input_path}")

    imported_kf = ROOT / "outputs" / "keyframes" / "imported"
    wan_dir = ROOT / "outputs" / "video" / "wan22"
    cand_dir = ROOT / "outputs" / "audio" / "music" / "candidates"
    for folder in (imported_kf, wan_dir, cand_dir):
        folder.mkdir(parents=True, exist_ok=True)

    counts = {"keyframes": 0, "wan22": 0, "candidates": 0}
    if input_path.is_dir():
        for src in sorted(input_path.rglob("*")):
            if not src.is_file():
                continue
            rel = src.relative_to(input_path).as_posix()
            base = src.name
            if rel.startswith("keyframes/") and base.endswith(".png"):
                shutil.copy2(src, imported_kf / base)
                counts["keyframes"] += 1
            elif rel.startswith("wan22/") and (base.endswith(".mp4") or base == "wan22_metrics.json"):
                shutil.copy2(src, wan_dir / base)
                counts["wan22"] += 1
            elif rel.startswith("candidates/") and (base.endswith(".wav") or base == "acestep_metrics.json"):
                shutil.copy2(src, cand_dir / base)
                counts["candidates"] += 1
    else:
        with zipfile.ZipFile(input_path, "r") as zf:
            for member in zf.infolist():
                if member.is_dir():
                    continue
                name = member.filename.replace("\\", "/")
                base = Path(name).name
                if name.startswith("keyframes/") and base.endswith(".png"):
                    dest = imported_kf / base
                    counts["keyframes"] += 1
                elif name.startswith("wan22/") and (base.endswith(".mp4") or base == "wan22_metrics.json"):
                    dest = wan_dir / base
                    counts["wan22"] += 1
                elif name.startswith("candidates/") and (base.endswith(".wav") or base == "acestep_metrics.json"):
                    dest = cand_dir / base
                    counts["candidates"] += 1
                else:
                    continue
                with zf.open(member) as src, dest.open("wb") as dst:
                    shutil.copyfileobj(src, dst)

    print(f"Imported GPU outputs -> {counts}")
    print("Next step: run 'python -m pipeline.run' to assemble the real AI assets.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Package inputs for Kaggle/Colab or import GPU outputs.")
    sub = parser.add_subparsers(dest="command", required=True)

    exp = sub.add_parser("export", help="Create gpu_input_bundle.zip for Kaggle/Colab.")
    exp.add_argument("--out", default=str(ROOT / "gpu_input_bundle.zip"))

    imp = sub.add_parser("import", help="Import gpu_outputs.zip downloaded from Kaggle/Colab.")
    imp.add_argument("zip_path")

    args = parser.parse_args()
    if args.command == "export":
        export_bundle(Path(args.out))
    else:
        import_bundle(Path(args.zip_path))


if __name__ == "__main__":
    main()

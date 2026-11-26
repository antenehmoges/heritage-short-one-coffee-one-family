import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline import assemble, generate_prompts, shots, validate
from pipeline.common import CacheManager, compute_hash, find_binary, probe_duration_seconds


class PipelineContractTests(unittest.TestCase):
    def test_storyboard_matches_schema_and_semantics(self):
        storyboard = json.loads((ROOT / "storyboard.json").read_text(encoding="utf-8"))
        schema = json.loads(
            (ROOT / "schema" / "storyboard.schema.json").read_text(encoding="utf-8")
        )
        Draft202012Validator.check_schema(schema)
        errors = list(Draft202012Validator(schema).iter_errors(storyboard))
        self.assertEqual(errors, [])
        self.assertGreaterEqual(len(storyboard["shots"]), 8)
        self.assertLessEqual(len(storyboard["shots"]), 12)
        self.assertTrue(validate.validate_unique_ids(storyboard["characters"], "characters"))
        self.assertTrue(validate.validate_unique_ids(storyboard["shots"], "shots"))
        self.assertTrue(
            validate.validate_shot_character_ids(storyboard["characters"], storyboard["shots"])
        )

    def test_schema_enforces_8_to_12_shots(self):
        storyboard = json.loads((ROOT / "storyboard.json").read_text(encoding="utf-8"))
        schema = json.loads(
            (ROOT / "schema" / "storyboard.schema.json").read_text(encoding="utf-8")
        )
        validator = Draft202012Validator(schema)

        too_few = json.loads(json.dumps(storyboard))
        too_few["shots"] = too_few["shots"][:7]
        self.assertTrue(list(validator.iter_errors(too_few)))

        too_many = json.loads(json.dumps(storyboard))
        while len(too_many["shots"]) < 13:
            clone = dict(too_many["shots"][0])
            clone["id"] = f"extra_{len(too_many['shots']) + 1}"
            too_many["shots"].append(clone)
        self.assertTrue(list(validator.iter_errors(too_many)))

    def test_unknown_character_id_is_rejected(self):
        storyboard = json.loads((ROOT / "storyboard.json").read_text(encoding="utf-8"))
        cmap = generate_prompts.build_character_map(storyboard["characters"])
        with self.assertRaises(ValueError):
            generate_prompts.validate_and_format_characters(
                {"id": "bad_shot", "character_ids": ["nonexistent"]}, cmap
            )
        self.assertFalse(
            validate.validate_shot_character_ids(
                storyboard["characters"],
                [{"id": "bad_shot", "character_ids": ["nonexistent"]}],
            )
        )

    def test_subtitle_chunking_prevents_orphan_one_word_cue(self):
        text = "Fatigue, worry, and the day's work fall away, and the family stays together."
        chunks = assemble._wrap_subtitle_chunks(text, max_chars=40, max_lines=2)
        self.assertTrue(all(len(line) <= 40 for c in chunks for line in c.splitlines()))
        self.assertTrue(all(len(c.splitlines()) <= 2 for c in chunks))
        for chunk in chunks:
            self.assertGreaterEqual(len(chunk.split()), 2)

        long_text = (
            "In that moment, everything else fades away: the fatigue, worry, "
            "and work of the day fall away, and the family is together."
        )
        long_chunks = assemble._wrap_subtitle_chunks(long_text, max_chars=40, max_lines=2)
        self.assertEqual(len(long_chunks), 2)
        for chunk in long_chunks:
            self.assertGreaterEqual(len(chunk.split()), 4)

    def test_narration_timing_detects_overrun(self):
        ffmpeg = find_binary("ffmpeg")
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            ok_wav = tmp / "s1.wav"
            long_wav = tmp / "s2.wav"
            for path, dur in [(ok_wav, 3.0), (long_wav, 6.0)]:
                subprocess.run(
                    [
                        ffmpeg, "-y", "-f", "lavfi",
                        "-i", f"anullsrc=r=48000:cl=mono:d={dur}",
                        "-c:a", "pcm_s16le", str(path),
                    ],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    check=True,
                )
            sb = {
                "shots": [
                    {"id": "s1", "duration_seconds": 5},
                    {"id": "s2", "duration_seconds": 5},
                ]
            }
            timings = assemble.check_narration_timing(sb, narration_dir=tmp)
            self.assertFalse(timings[0]["overrun"])
            self.assertTrue(timings[1]["overrun"])

    def test_ken_burns_renders_single_frame_without_loop_hang(self):
        ffmpeg = find_binary("ffmpeg")
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            img = tmp / "frame.png"
            clip = tmp / "clip.mp4"
            subprocess.run(
                [
                    ffmpeg, "-y", "-f", "lavfi",
                    "-i", "color=c=0x3B2314:s=1280x720:d=1",
                    "-frames:v", "1", str(img),
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=True,
            )
            shots._render_ken_burns(img, clip, duration_s=2, motion_type="push_in")
            self.assertTrue(clip.exists())
            self.assertGreater(clip.stat().st_size, 1000)
            self.assertAlmostEqual(probe_duration_seconds(clip), 2.0, delta=0.15)

    def test_incremental_single_shot_cache_invalidation(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            cache = CacheManager("test_stage")
            cache.path = tmp / "cache.json"
            cache.entries = {}

            items = [{"id": f"scene_0{i}", "text": f"line {i}"} for i in range(1, 9)]
            for item in items:
                out = tmp / f"{item['id']}.txt"
                out.write_text(item["text"], encoding="utf-8")
                cache.update(item["id"], compute_hash(item), out)

            # Mutate only scene_03.
            items[2]["text"] = "edited line 3"
            rebuilt = []
            for item in items:
                out = tmp / f"{item['id']}.txt"
                h = compute_hash(item)
                if not cache.is_valid(item["id"], h, out):
                    rebuilt.append(item["id"])
                    out.write_text(item["text"], encoding="utf-8")
                    cache.update(item["id"], h, out)

            self.assertEqual(rebuilt, ["scene_03"])


if __name__ == "__main__":
    unittest.main()

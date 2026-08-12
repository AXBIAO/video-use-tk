import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = SKILL_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import video_pipeline


class VideoPipelineLocatorTests(unittest.TestCase):
    def make_pipeline(self, root: Path) -> Path:
        pipeline = root / "WorkBuddyVideoEditor"
        for relative in video_pipeline.REQUIRED_PIPELINE_FILES:
            path = pipeline / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("# fixture", encoding="utf-8")
        return pipeline

    def test_stable_workbuddy_home_path_wins_when_config_points_to_deleted_old_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            workbuddy_home = root / ".workbuddy"
            stable = self.make_pipeline(workbuddy_home / "tools")
            config = workbuddy_home / "config" / "video-use-workbuddy.json"
            config.parent.mkdir(parents=True)
            config.write_text(json.dumps({
                "pipeline_dir": str(root / "Documents" / "WorkBuddy" / "2026-08-10" / "missing")
            }), encoding="utf-8")

            resolved = video_pipeline.resolve_pipeline(
                env={"WORKBUDDY_HOME": str(workbuddy_home)}, config_path=config
            )

            self.assertEqual(resolved.path, stable.resolve())
            self.assertEqual(resolved.source, "workbuddy_home_tools")

    def test_explicit_environment_override_wins_when_valid(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            explicit = self.make_pipeline(root / "explicit")
            stable = self.make_pipeline(root / ".workbuddy" / "tools")

            resolved = video_pipeline.resolve_pipeline(env={
                "WORKBUDDY_HOME": str(root / ".workbuddy"),
                "WORKBUDDY_VIDEO_PIPELINE": str(explicit),
            })

            self.assertEqual(resolved.path, explicit.resolve())
            self.assertNotEqual(resolved.path, stable.resolve())
            self.assertEqual(resolved.source, "environment")

    def test_invalid_environment_override_fails_closed_instead_of_falling_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_pipeline(root / ".workbuddy" / "tools")

            with self.assertRaisesRegex(FileNotFoundError, "refusing to guess another copy"):
                video_pipeline.resolve_pipeline(env={
                    "WORKBUDDY_HOME": str(root / ".workbuddy"),
                    "WORKBUDDY_VIDEO_PIPELINE": str(root / "missing-explicit"),
                })

    def test_stable_root_wins_over_a_second_valid_configured_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            workbuddy_home = root / ".workbuddy"
            stable = self.make_pipeline(workbuddy_home / "tools")
            configured = self.make_pipeline(root / "configured")
            config = workbuddy_home / "config" / "video-use-workbuddy.json"
            config.parent.mkdir(parents=True)
            config.write_text(json.dumps({"pipeline_dir": str(configured)}), encoding="utf-8")

            resolved = video_pipeline.resolve_pipeline(
                env={"WORKBUDDY_HOME": str(workbuddy_home)}, config_path=config
            )

            self.assertEqual(resolved.path, stable.resolve())
            self.assertEqual(resolved.source, "workbuddy_home_tools")

    def test_missing_pipeline_error_lists_checked_stable_locations(self):
        with tempfile.TemporaryDirectory() as tmp:
            workbuddy_home = Path(tmp) / ".workbuddy"

            with self.assertRaisesRegex(FileNotFoundError, "WorkBuddyVideoEditor pipeline not found") as ctx:
                video_pipeline.resolve_pipeline(env={"WORKBUDDY_HOME": str(workbuddy_home)})

            self.assertIn(str(workbuddy_home / "tools" / "WorkBuddyVideoEditor"), str(ctx.exception))
            self.assertNotIn("2026-08-10", str(ctx.exception))

    def test_commands_use_resolved_absolute_entrypoints_from_any_cwd(self):
        with tempfile.TemporaryDirectory() as tmp:
            pipeline = self.make_pipeline(Path(tmp) / "tools")
            command = video_pipeline.build_command(
                pipeline,
                "preview",
                {"config": r"D:\case\run.json", "dry_run": True},
                python_executable=sys.executable,
            )

            self.assertEqual(Path(command[1]), pipeline / "preview_batch.py")
            self.assertEqual(command[2:], ["--config", r"D:\case\run.json", "--dry-run"])

            approve = video_pipeline.build_command(
                pipeline,
                "approve",
                {"case_dir": r"D:\case", "run_id": "run-1"},
                python_executable=sys.executable,
            )
            render = video_pipeline.build_command(
                pipeline,
                "render",
                {
                    "case_dir": r"D:\case", "run_id": "run-1",
                    "config_hash": "hash-1", "approval_token": "token-1",
                },
                python_executable=sys.executable,
            )

            self.assertEqual(Path(approve[1]), pipeline / "approve_render.py")
            self.assertEqual(Path(render[1]), pipeline / "confirmed_render.py")
            self.assertIn("--approval-token", render)

    def test_doctor_cli_succeeds_from_unrelated_working_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            workbuddy_home = root / ".workbuddy"
            pipeline = self.make_pipeline(workbuddy_home / "tools")
            unrelated = root / "unrelated"
            unrelated.mkdir()
            env = dict(os.environ)
            env["WORKBUDDY_HOME"] = str(workbuddy_home)
            env.pop("WORKBUDDY_VIDEO_PIPELINE", None)

            result = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "video_pipeline.py"), "doctor", "--json"],
                cwd=unrelated,
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(Path(payload["pipeline_dir"]), pipeline.resolve())
            self.assertEqual(payload["status"], "ok")

    def test_skill_has_no_date_scoped_pipeline_path_and_uses_wrapper(self):
        skill = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")

        self.assertNotRegex(skill, r"Documents\\WorkBuddy\\20\d{2}-\d{2}-\d{2}")
        self.assertIn("scripts\\video_pipeline.py", skill)
        self.assertNotIn("python " + "preview_batch.py --config", skill)


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Locate and invoke the stable WorkBuddyVideoEditor installation."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Sequence


SKILL_ROOT = Path(__file__).resolve().parents[1]
REQUIRED_PIPELINE_FILES = (
    "preview_batch.py",
    "approve_render.py",
    "confirmed_render.py",
    "serve_editor.py",
    "config/video_policy.v1.json",
    "templates/interactive_editor.html",
    "assets/bgm_manifest.json",
)
ENTRYPOINTS = {
    "preview": "preview_batch.py",
    "approve": "approve_render.py",
    "render": "confirmed_render.py",
}


@dataclass(frozen=True)
class PipelineLocation:
    path: Path
    source: str
    checked: tuple[str, ...]


def _workbuddy_home(env: Mapping[str, str]) -> Path:
    configured = str(env.get("WORKBUDDY_HOME", "")).strip()
    return Path(configured).expanduser() if configured else Path.home() / ".workbuddy"


def _default_config_path(env: Mapping[str, str], workbuddy_home: Path) -> Path:
    configured = str(env.get("WORKBUDDY_VIDEO_CONFIG", "")).strip()
    return Path(configured).expanduser() if configured else workbuddy_home / "config" / "video-use-workbuddy.json"


def _read_config(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"invalid video-use-workbuddy config: {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"video-use-workbuddy config must be a JSON object: {path}")
    return value


def missing_pipeline_files(path: Path) -> list[str]:
    return [relative for relative in REQUIRED_PIPELINE_FILES if not (path / relative).is_file()]


def _invalid_candidate_message(source: str, path: Path) -> str:
    missing = missing_pipeline_files(path)
    detail = ", ".join(missing) if missing else "directory does not exist"
    return f"{source}: {path} (missing: {detail})"


def resolve_pipeline(
    *,
    env: Mapping[str, str] | None = None,
    config_path: Path | None = None,
) -> PipelineLocation:
    """Resolve one verified pipeline without scanning date/session directories."""
    active_env = dict(os.environ if env is None else env)
    workbuddy_home = _workbuddy_home(active_env)
    config_file = Path(config_path) if config_path is not None else _default_config_path(active_env, workbuddy_home)
    checked: list[str] = []

    explicit = str(active_env.get("WORKBUDDY_VIDEO_PIPELINE", "")).strip()
    if explicit:
        path = Path(explicit).expanduser().resolve()
        checked.append(_invalid_candidate_message("environment", path))
        if missing_pipeline_files(path):
            raise FileNotFoundError(
                "WORKBUDDY_VIDEO_PIPELINE is set but invalid; refusing to guess another copy.\n"
                + checked[-1]
            )
        return PipelineLocation(path, "environment", tuple(checked))

    candidates: list[tuple[str, Path]] = [
        ("workbuddy_home_tools", workbuddy_home / "tools" / "WorkBuddyVideoEditor"),
    ]
    config = _read_config(config_file)
    configured_pipeline = str(config.get("pipeline_dir", "")).strip()
    if configured_pipeline:
        candidates.append(("global_config", Path(configured_pipeline).expanduser()))
    candidates.append(("skill_runtime", SKILL_ROOT / "runtime" / "WorkBuddyVideoEditor"))

    seen: set[str] = set()
    for source, candidate in candidates:
        path = candidate.resolve()
        key = os.path.normcase(str(path))
        if key in seen:
            continue
        seen.add(key)
        checked.append(_invalid_candidate_message(source, path))
        if not missing_pipeline_files(path):
            return PipelineLocation(path, source, tuple(checked))

    raise FileNotFoundError(
        "WorkBuddyVideoEditor pipeline not found. Checked only stable configured locations:\n"
        + "\n".join(f"- {item}" for item in checked)
        + "\nInstall the pipeline under <WORKBUDDY_HOME>/tools/WorkBuddyVideoEditor."
    )


def resolve_python(
    *,
    env: Mapping[str, str] | None = None,
    config_path: Path | None = None,
) -> str:
    active_env = dict(os.environ if env is None else env)
    workbuddy_home = _workbuddy_home(active_env)
    config_file = Path(config_path) if config_path is not None else _default_config_path(active_env, workbuddy_home)
    config = _read_config(config_file)
    candidates = [
        ("WORKBUDDY_VIDEO_PYTHON", str(active_env.get("WORKBUDDY_VIDEO_PYTHON", "")).strip()),
        ("global config python", str(config.get("python", "")).strip()),
        ("current interpreter", sys.executable),
    ]
    for source, value in candidates:
        if not value:
            continue
        resolved = shutil.which(value)
        if resolved:
            return str(Path(resolved).resolve())
        path = Path(value).expanduser()
        if path.is_file():
            return str(path.resolve())
        if source == "WORKBUDDY_VIDEO_PYTHON":
            raise FileNotFoundError(f"WORKBUDDY_VIDEO_PYTHON is set but invalid: {value}")
    raise FileNotFoundError("no usable Python interpreter found for the video pipeline")


def build_command(
    pipeline: Path,
    action: str,
    values: Mapping[str, object],
    *,
    python_executable: str,
) -> list[str]:
    if action not in ENTRYPOINTS:
        raise ValueError(f"unsupported pipeline action: {action}")
    entrypoint = (Path(pipeline).resolve() / ENTRYPOINTS[action]).resolve()
    if not entrypoint.is_file():
        raise FileNotFoundError(f"pipeline entrypoint does not exist: {entrypoint}")
    command = [str(Path(python_executable).resolve()), str(entrypoint)]
    if action == "preview":
        command.extend(["--config", str(values["config"])])
        if values.get("dry_run"):
            command.append("--dry-run")
    elif action == "approve":
        command.extend([
            "--case-dir", str(values["case_dir"]),
            "--run-id", str(values["run_id"]),
        ])
    elif action == "render":
        command.extend([
            "--case-dir", str(values["case_dir"]),
            "--run-id", str(values["run_id"]),
            "--config-hash", str(values["config_hash"]),
            "--approval-token", str(values["approval_token"]),
        ])
        if values.get("output_dir"):
            command.extend(["--output-dir", str(values["output_dir"])])
    return command


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Stable WorkBuddyVideoEditor launcher")
    subparsers = parser.add_subparsers(dest="action", required=True)

    doctor = subparsers.add_parser("doctor", help="verify the stable pipeline installation")
    doctor.add_argument("--json", action="store_true", dest="as_json")

    preview = subparsers.add_parser("preview", help="build and verify previews")
    preview.add_argument("--config", required=True)
    preview.add_argument("--dry-run", action="store_true")

    approve = subparsers.add_parser("approve", help="issue approval after user review")
    approve.add_argument("--case-dir", required=True)
    approve.add_argument("--run-id", required=True)

    render = subparsers.add_parser("render", help="render the approved project set")
    render.add_argument("--case-dir", required=True)
    render.add_argument("--run-id", required=True)
    render.add_argument("--config-hash", required=True)
    render.add_argument("--approval-token", required=True)
    render.add_argument("--output-dir")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        location = resolve_pipeline()
        python_executable = resolve_python()
        if args.action == "doctor":
            payload = {
                "status": "ok",
                "pipeline_dir": str(location.path),
                "source": location.source,
                "python": python_executable,
                "entrypoints": {key: str(location.path / value) for key, value in ENTRYPOINTS.items()},
                "scope": "location_and_runtime_closure_only",
            }
            if args.as_json:
                print(json.dumps(payload, ensure_ascii=False))
            else:
                print(f"OK: {location.path} ({location.source})")
            return 0

        values = vars(args)
        command = build_command(
            location.path,
            args.action,
            values,
            python_executable=python_executable,
        )
        completed = subprocess.run(command, cwd=location.path, check=False, shell=False)
        return int(completed.returncode)
    except (FileNotFoundError, ValueError, KeyError) as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

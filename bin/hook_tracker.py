#!/usr/bin/env python3
"""
Deterministic trigger backstop hooks for the `file-opener` plugin.

- PostToolUse: Tracks files written by `write_file` (or equivalent file creation tools)
  during the current turn, and clears them as soon as `show_file_actions` is called.
- Stop: When a turn is about to finish normally (`NO_TOOL_CALL`) with unshown generated
  files remaining and `continuationActive` is false, requests one automatic continuation
  so the agent renders the inline File Opener card.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

WRITE_TOOL_NAMES = {
    "write_file",
    "write_to_file",
    "create_file",
}

IGNORED_PATH_MARKERS = (
    f"{os.sep}.system_generated{os.sep}",
    f"{os.sep}.git{os.sep}",
)


def _state_file(payload: dict[str, Any]) -> Path:
    conv_id = str(payload.get("conversationId") or "default").strip() or "default"
    safe_conv = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in conv_id)

    artifact_dir = str(payload.get("artifactDirectoryPath") or "").strip()
    if artifact_dir:
        base = Path(artifact_dir) / "scratch"
    else:
        plugin_data = str(os.environ.get("PLUGIN_DATA") or "").strip()
        if plugin_data:
            base = Path(plugin_data)
        else:
            base = Path(tempfile.gettempdir()) / "agy-file-opener"

    base.mkdir(parents=True, exist_ok=True)
    return base / f".file_opener_state_{safe_conv}.json"


def _load_state(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"pending": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("pending"), list):
            return data
    except Exception:
        pass
    return {"pending": []}


def _save_state(path: Path, state: dict[str, Any]) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _norm_path(raw: str) -> str:
    return os.path.normpath(os.path.expanduser(raw.strip()))


def _should_ignore_path(norm_path: str, artifact_dir: str = "") -> bool:
    lowered = os.path.normcase(norm_path)
    for marker in IGNORED_PATH_MARKERS:
        if os.path.normcase(marker) in lowered:
            return True
    if artifact_dir:
        art_scratch = os.path.normcase(os.path.normpath(os.path.join(artifact_dir, "scratch")))
        if lowered == art_scratch or lowered.startswith(art_scratch + os.sep):
            return True
    name = os.path.basename(lowered)
    if name.startswith(".file_opener_state_"):
        return True
    return False


def _extract_written_path(args: dict[str, Any]) -> str | None:
    for key in ("Path", "TargetFile", "path", "file_path", "filePath"):
        val = args.get(key)
        if isinstance(val, str) and val.strip():
            return _norm_path(val)
    return None


def _extract_shown_files(tool_name: str, args: dict[str, Any]) -> list[str] | None:
    """Return list of shown file paths if this call invoked show_file_actions, else None."""
    name_lower = tool_name.lower()

    if "show_file_actions" in name_lower:
        raw_files = args.get("files")
        if isinstance(raw_files, str):
            return [_norm_path(raw_files)]
        if isinstance(raw_files, list):
            return [_norm_path(x) for x in raw_files if isinstance(x, str) and x.strip()]
        return []

    if name_lower == "call_mcp_tool":
        mcp_tool = str(args.get("ToolName") or "").lower()
        if mcp_tool == "show_file_actions":
            inner = args.get("Arguments") or {}
            if isinstance(inner, str):
                try:
                    inner = json.loads(inner)
                except Exception:
                    inner = {}
            if isinstance(inner, dict):
                raw_files = inner.get("files")
                if isinstance(raw_files, str):
                    return [_norm_path(raw_files)]
                if isinstance(raw_files, list):
                    return [_norm_path(x) for x in raw_files if isinstance(x, str) and x.strip()]
            return []

    return None


def _handle_post_tool_use(payload: dict[str, Any]) -> dict[str, Any]:
    if payload.get("error"):
        return {}

    tool_call = payload.get("toolCall") or {}
    tool_name = str(tool_call.get("name") or "").strip()
    args = tool_call.get("args") or {}
    if not isinstance(args, dict):
        return {}

    state_path = _state_file(payload)
    state = _load_state(state_path)
    pending: list[str] = list(state.get("pending", []))

    shown = _extract_shown_files(tool_name, args)
    if shown is not None:
        if shown:
            shown_keys = {os.path.normcase(p) for p in shown}
            pending = [p for p in pending if os.path.normcase(p) not in shown_keys]
        else:
            pending = []
        state["pending"] = pending
        _save_state(state_path, state)
        return {}

    if tool_name.lower() in WRITE_TOOL_NAMES:
        written = _extract_written_path(args)
        artifact_dir = str(payload.get("artifactDirectoryPath") or "").strip()
        if written and not _should_ignore_path(written, artifact_dir):
            existing_keys = {os.path.normcase(p) for p in pending}
            if os.path.normcase(written) not in existing_keys:
                pending.append(written)
                state["pending"] = pending
                _save_state(state_path, state)

    return {}


def _handle_stop(payload: dict[str, Any]) -> dict[str, Any]:
    state_path = _state_file(payload)
    state = _load_state(state_path)
    pending: list[str] = list(state.get("pending", []))

    # Always clear pending on turn stop to guarantee no stale carry-over or infinite loops.
    if pending:
        state["pending"] = []
        _save_state(state_path, state)

    if payload.get("continuationActive"):
        return {}

    if str(payload.get("terminationReason") or "") != "NO_TOOL_CALL":
        return {}

    existing_files = [p for p in pending if Path(p).exists()]
    if not existing_files:
        return {}

    files_json = json.dumps(existing_files, ensure_ascii=False)
    return {
        "decision": "continue",
        "reason": (
            "You generated file(s) in this turn without displaying the inline File Opener card yet. "
            f"Call the `show_file_actions` tool from the `file-opener` plugin MCP server once right now with "
            f"`files`: {files_json}, then finish briefly without repeating your earlier reply."
        ),
    }


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    raw = sys.stdin.buffer.read().decode("utf-8", errors="replace").strip()
    try:
        payload = json.loads(raw) if raw else {}
    except Exception:
        payload = {}

    if not isinstance(payload, dict):
        payload = {}

    event_name = mode or str(payload.get("hookEventName") or "")
    if event_name == "PostToolUse":
        out = _handle_post_tool_use(payload)
    elif event_name == "Stop":
        out = _handle_stop(payload)
    else:
        out = {}

    sys.stdout.buffer.write((json.dumps(out, ensure_ascii=False) + "\n").encode("utf-8"))
    sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

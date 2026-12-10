#!/usr/bin/env python3
"""
File Opener MCP App Server for Antigravity.

Implements MCP over stdio (JSON-RPC 2.0) using only the Python standard library,
serving an inline MCP App (SEP-1865 / @modelcontextprotocol/ext-apps) that gives
generated files a Codex-style right-side "Open With" menu.
"""

from __future__ import annotations

import ctypes
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

APP_URI = "ui://file-opener/card.html"
APP_MIME_TYPE = "text/html;profile=mcp-app"
SERVER_NAME = "file-opener"
SERVER_VERSION = "1.0.0"

SUPPORTED_PROTOCOL_VERSIONS = {
    "2025-11-25",
    "2025-06-18",
    "2025-03-26",
    "2024-11-05",
}

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_HTML_PATH = PLUGIN_ROOT / "ui" / "app.html"


def _log(msg: str) -> None:
    try:
        sys.stderr.buffer.write((f"[file-opener] {msg}\n").encode("utf-8", errors="replace"))
        sys.stderr.buffer.flush()
    except Exception:
        pass


def _detect_editors() -> list[dict[str, str]]:
    """Dynamically detect common installed editors/viewers on Windows."""
    local_app = os.environ.get("LOCALAPPDATA", "")
    prog_files = os.environ.get("ProgramFiles", r"C:\Program Files")
    prog_files_x86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")

    candidates = [
        (
            "vscode",
            "VS Code",
            "editor",
            [
                Path(local_app) / "Programs" / "Microsoft VS Code" / "Code.exe",
                Path(prog_files) / "Microsoft VS Code" / "Code.exe",
            ],
        ),
        (
            "cursor",
            "Cursor",
            "editor",
            [
                Path(local_app) / "Programs" / "cursor" / "Cursor.exe",
            ],
        ),
        (
            "typora",
            "Typora",
            "editor",
            [
                Path(prog_files) / "Typora" / "Typora.exe",
                Path(local_app) / "Programs" / "Typora" / "Typora.exe",
            ],
        ),
        (
            "chrome",
            "Google Chrome",
            "browser",
            [
                Path(prog_files) / "Google" / "Chrome" / "Application" / "chrome.exe",
                Path(prog_files_x86) / "Google" / "Chrome" / "Application" / "chrome.exe",
                Path(local_app) / "Google" / "Chrome" / "Application" / "chrome.exe",
            ],
        ),
        (
            "edge",
            "Microsoft Edge",
            "browser",
            [
                Path(prog_files_x86) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
                Path(prog_files) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
            ],
        ),
    ]

    found: list[dict[str, str]] = []
    for app_id, label, category, paths in candidates:
        for exe in paths:
            if exe.is_file():
                found.append(
                    {
                        "id": app_id,
                        "label": label,
                        "category": category,
                        "exe": str(exe),
                    }
                )
                break
    return found


def _build_app_menu() -> list[dict[str, str]]:
    """Build the clean client-facing menu options."""
    menu: list[dict[str, str]] = [
        {"id": "default", "label": "系统默认应用", "category": "primary"},
    ]
    for editor in _detect_editors():
        menu.append(
            {
                "id": editor["id"],
                "label": editor["label"],
                "category": editor["category"],
            }
        )
    menu.extend(
        [
            {"id": "explorer", "label": "在资源管理器中定位", "category": "action"},
            {"id": "copy_path", "label": "复制文件路径", "category": "action"},
        ]
    )
    return menu


def _normalize_path(raw: str) -> str:
    text = raw.strip()
    if text.lower().startswith("file:///"):
        from urllib.parse import unquote

        text = unquote(text[8:])
        if len(text) >= 2 and text[1] == ":":
            pass
        elif text.startswith("/") and len(text) >= 3 and text[2] == ":":
            text = text[1:]
    expanded = os.path.expanduser(text)
    return os.path.normpath(expanded)


def _to_file_uri(path_str: str) -> str:
    try:
        return Path(path_str).resolve().as_uri()
    except Exception:
        normalized = path_str.replace("\\", "/")
        if not normalized.startswith("/"):
            normalized = "/" + normalized
        return "file://" + normalized


def _inspect_file(raw_path: str) -> dict[str, Any]:
    norm = _normalize_path(raw_path)
    p = Path(norm)
    exists = p.exists()
    is_dir = p.is_dir() if exists else False
    size_bytes: int | None = None
    if exists and not is_dir:
        try:
            size_bytes = p.stat().st_size
        except OSError:
            size_bytes = None
    return {
        "path": norm,
        "uri": _to_file_uri(norm),
        "name": p.name or norm,
        "dir": str(p.parent),
        "ext": p.suffix.lower(),
        "exists": exists,
        "isDir": is_dir,
        "sizeBytes": size_bytes,
    }


def _copy_to_windows_clipboard(text: str) -> None:
    """Copy Unicode text directly to the Windows clipboard via Win32 API."""
    if sys.platform != "win32":
        raise RuntimeError("Windows clipboard API is only supported on Windows.")

    CF_UNICODETEXT = 13
    GMEM_MOVEABLE = 0x0002

    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32

    kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalUnlock.restype = ctypes.c_int
    kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
    kernel32.GlobalFree.restype = ctypes.c_void_p
    user32.OpenClipboard.argtypes = [ctypes.c_void_p]
    user32.OpenClipboard.restype = ctypes.c_int
    user32.EmptyClipboard.argtypes = []
    user32.EmptyClipboard.restype = ctypes.c_int
    user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
    user32.SetClipboardData.restype = ctypes.c_void_p
    user32.CloseClipboard.argtypes = []
    user32.CloseClipboard.restype = ctypes.c_int

    encoded = text.encode("utf-16-le") + b"\x00\x00"
    h_mem = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(encoded))
    if not h_mem:
        raise RuntimeError("GlobalAlloc failed")

    ptr = kernel32.GlobalLock(h_mem)
    if not ptr:
        kernel32.GlobalFree(h_mem)
        raise RuntimeError("GlobalLock failed")

    try:
        ctypes.memmove(ptr, encoded, len(encoded))
    finally:
        kernel32.GlobalUnlock(h_mem)

    if not user32.OpenClipboard(None):
        kernel32.GlobalFree(h_mem)
        raise RuntimeError("OpenClipboard failed")

    try:
        user32.EmptyClipboard()
        if not user32.SetClipboardData(CF_UNICODETEXT, h_mem):
            kernel32.GlobalFree(h_mem)
            raise RuntimeError("SetClipboardData failed")
    finally:
        user32.CloseClipboard()


def _launch_detached(args: list[str] | str) -> None:
    flags = 0
    if sys.platform == "win32":
        flags = (
            getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
            | getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        )
    subprocess.Popen(
        args,
        shell=False,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=True,
        creationflags=flags,
    )


def _handle_open_local_file(arguments: dict[str, Any]) -> dict[str, Any]:
    raw_path = str(arguments.get("path", "")).strip()
    action = str(arguments.get("action", "default")).strip()

    if not raw_path:
        return {
            "isError": True,
            "content": [{"type": "text", "text": "文件路径不能为空。"}],
            "structuredContent": {"ok": False, "message": "文件路径不能为空。"},
        }

    if any(ch in raw_path for ch in ('"', "\r", "\n", "\x00")):
        return {
            "isError": True,
            "content": [{"type": "text", "text": "路径包含非法字符。"}],
            "structuredContent": {"ok": False, "message": "路径包含非法字符。"},
        }

    norm = _normalize_path(raw_path)

    if action == "copy_path":
        try:
            _copy_to_windows_clipboard(norm)
            msg = "已复制路径"
            return {
                "content": [{"type": "text", "text": f"{msg}: {norm}"}],
                "structuredContent": {"ok": True, "action": action, "message": msg, "path": norm},
            }
        except Exception as exc:
            err = f"复制路径失败: {exc}"
            return {
                "isError": True,
                "content": [{"type": "text", "text": err}],
                "structuredContent": {"ok": False, "action": action, "message": err},
            }

    target = Path(norm)
    if not target.exists():
        err = f"文件不存在或已被移动: {norm}"
        return {
            "isError": True,
            "content": [{"type": "text", "text": err}],
            "structuredContent": {"ok": False, "action": action, "message": err},
        }

    try:
        if action == "default":
            os.startfile(norm)  # type: ignore[attr-defined]
            msg = "已用系统默认应用打开"
        elif action == "explorer":
            if target.is_dir():
                _launch_detached(["explorer.exe", norm])
            else:
                _launch_detached(f'explorer.exe /select,"{norm}"')
            msg = "已在资源管理器中定位"
        else:
            editors = {item["id"]: item for item in _detect_editors()}
            if action not in editors:
                err = f"未检测到已安装的应用程序: {action}"
                return {
                    "isError": True,
                    "content": [{"type": "text", "text": err}],
                    "structuredContent": {"ok": False, "action": action, "message": err},
                }
            editor = editors[action]
            _launch_detached([editor["exe"], norm])
            msg = f"已用 {editor['label']} 打开"

        return {
            "content": [{"type": "text", "text": f"{msg}: {norm}"}],
            "structuredContent": {"ok": True, "action": action, "message": msg, "path": norm},
        }
    except Exception as exc:
        err = f"打开失败: {exc}"
        return {
            "isError": True,
            "content": [{"type": "text", "text": err}],
            "structuredContent": {"ok": False, "action": action, "message": err},
        }


def _handle_show_file_actions(arguments: dict[str, Any]) -> dict[str, Any]:
    raw_files = arguments.get("files")
    if isinstance(raw_files, str):
        raw_files = [raw_files]
    if not isinstance(raw_files, list) or not raw_files:
        return {
            "isError": True,
            "content": [{"type": "text", "text": "请至少提供一个文件路径 (files)。"}],
            "structuredContent": {"files": [], "apps": _build_app_menu()},
        }

    seen: set[str] = set()
    file_entries: list[dict[str, Any]] = []
    for item in raw_files:
        if not isinstance(item, str) or not item.strip():
            continue
        info = _inspect_file(item)
        key = os.path.normcase(info["path"])
        if key in seen:
            continue
        seen.add(key)
        file_entries.append(info)

    title = str(arguments.get("title") or "").strip()
    apps = _build_app_menu()
    names = ", ".join(f["name"] for f in file_entries)
    return {
        "content": [
            {
                "type": "text",
                "text": f"Inline file-opener card displayed for {len(file_entries)} file(s): {names}",
            }
        ],
        "structuredContent": {
            "title": title,
            "files": file_entries,
            "apps": apps,
        },
    }


def _read_app_html() -> str:
    html_path = Path(os.environ.get("FILE_OPENER_APP_HTML", str(DEFAULT_HTML_PATH)))
    return html_path.read_text(encoding="utf-8")


def _tools_list() -> list[dict[str, Any]]:
    return [
        {
            "name": "show_file_actions",
            "title": "Show File Open-With Card",
            "description": (
                "Render a compact inline Codex-style file card in the chat with a right-side "
                "'Open With' menu (default app, detected local editors like VS Code/Cursor/Typora/Chrome/Edge, "
                "reveal in Explorer, copy path, and Antigravity preview). Call this whenever you generate "
                "one or more files for the user."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "files": {
                        "type": "array",
                        "description": "List of absolute local paths of files generated in this turn.",
                        "items": {"type": "string"},
                        "minItems": 1,
                    },
                    "title": {
                        "type": "string",
                        "description": "Optional short header label.",
                    },
                },
                "required": ["files"],
            },
            "_meta": {
                "ui": {
                    "resourceUri": APP_URI,
                }
            },
        },
        {
            "name": "open_local_file",
            "title": "Open Local File",
            "description": "App-only tool invoked by the File Opener UI card to launch a local file or copy its path.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Absolute local path to the file.",
                    },
                    "action": {
                        "type": "string",
                        "description": "Action/application id: default, vscode, cursor, typora, chrome, edge, explorer, copy_path.",
                    },
                },
                "required": ["path", "action"],
            },
            "_meta": {
                "ui": {
                    "visibility": ["app"],
                }
            },
        },
    ]


def _resources_list() -> list[dict[str, Any]]:
    return [
        {
            "uri": APP_URI,
            "name": "File Opener Inline Card",
            "description": "Inline Codex-style file opener UI card.",
            "mimeType": APP_MIME_TYPE,
            "_meta": {
                "ui": {
                    "prefersBorder": False,
                }
            },
        }
    ]


def _make_response(req_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _make_error(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def _dispatch(message: dict[str, Any]) -> dict[str, Any] | None:
    req_id = message.get("id")
    method = message.get("method")
    params = message.get("params") or {}

    # Notifications have no id and require no reply.
    if req_id is None:
        return None

    if method == "initialize":
        client_ver = str(params.get("protocolVersion") or "2025-03-26")
        negotiated = client_ver if client_ver in SUPPORTED_PROTOCOL_VERSIONS else "2025-03-26"
        return _make_response(
            req_id,
            {
                "protocolVersion": negotiated,
                "capabilities": {
                    "tools": {},
                    "resources": {},
                },
                "serverInfo": {
                    "name": SERVER_NAME,
                    "version": SERVER_VERSION,
                },
            },
        )

    if method == "ping":
        return _make_response(req_id, {})

    if method == "tools/list":
        return _make_response(req_id, {"tools": _tools_list()})

    if method == "tools/call":
        tool_name = params.get("name")
        arguments = params.get("arguments") or {}
        if tool_name == "show_file_actions":
            return _make_response(req_id, _handle_show_file_actions(arguments))
        if tool_name == "open_local_file":
            return _make_response(req_id, _handle_open_local_file(arguments))
        return _make_error(req_id, -32602, f"Unknown tool: {tool_name}")

    if method == "resources/list":
        return _make_response(req_id, {"resources": _resources_list()})

    if method == "resources/templates/list":
        return _make_response(req_id, {"resourceTemplates": []})

    if method == "resources/read":
        uri = params.get("uri")
        if uri != APP_URI:
            return _make_error(req_id, -32602, f"Unknown resource URI: {uri}")
        try:
            html = _read_app_html()
        except Exception as exc:
            return _make_error(req_id, -32603, f"Failed to read UI HTML: {exc}")
        return _make_response(
            req_id,
            {
                "contents": [
                    {
                        "uri": APP_URI,
                        "mimeType": APP_MIME_TYPE,
                        "text": html,
                        "_meta": {
                            "ui": {
                                "prefersBorder": False,
                            }
                        },
                    }
                ]
            },
        )

    return _make_error(req_id, -32601, f"Method not found: {method}")


def _write_json_line(obj: dict[str, Any]) -> None:
    raw = (json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    sys.stdout.buffer.write(raw)
    sys.stdout.buffer.flush()


def main() -> int:
    stdin = sys.stdin.buffer
    for raw_line in stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line.decode("utf-8"))
        except Exception as exc:
            _log(f"Invalid JSON input: {exc}")
            _write_json_line(_make_error(None, -32700, f"Parse error: {exc}"))
            continue

        if isinstance(msg, dict):
            try:
                reply = _dispatch(msg)
            except Exception as exc:
                _log(f"Unhandled error in {msg.get('method')}: {exc}")
                reply = (
                    _make_error(msg.get("id"), -32603, f"Internal error: {exc}")
                    if msg.get("id") is not None
                    else None
                )
            if reply is not None:
                _write_json_line(reply)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

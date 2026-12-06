import json
import sys
from pathlib import Path

if hasattr(sys.stdin, "reconfigure"):
    sys.stdin.reconfigure(encoding="utf-8")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOTS = [
    Path(r"D:\Progetti_AI\GioGio").resolve(),
    Path(r"D:\Progetti_AI\DICOM 1 E 2").resolve(),
    Path(r"D:\Progetti_AI\dicom-anonymized.spina").resolve(),
]


def resolve_safe(path_str: str) -> Path:
    p = Path(path_str)
    if not p.is_absolute():
        p = ROOTS[0] / p
    rp = p.resolve()
    for root in ROOTS:
        if rp == root or root in rp.parents:
            return rp
    raise PermissionError(f"Path outside allowed roots: {rp}")


TOOLS = [
    {
        "name": "list_allowed_directories",
        "description": "List all root directories accessible on D: drive.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "list_directory",
        "description": "List files and subdirectories inside an allowed directory.",
        "inputSchema": {
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
        },
    },
    {
        "name": "read_text_file",
        "description": "Read a UTF-8 text/JSON/Python/Markdown file from an allowed directory.",
        "inputSchema": {
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
        },
    },
    {
        "name": "write_file",
        "description": "Write or update a UTF-8 file inside an allowed directory.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "content": {"type": "string"},
            },
            "required": ["path", "content"],
        },
    },
    {
        "name": "search_files",
        "description": "Recursively search files matching a glob pattern inside an allowed path.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "pattern": {"type": "string"},
            },
            "required": ["path", "pattern"],
        },
    },
]


def handle_tool(name: str, args: dict) -> str:
    if name == "list_allowed_directories":
        return "\n".join(str(r) for r in ROOTS)
    if name == "list_directory":
        target = resolve_safe(args["path"])
        entries = []
        for item in sorted(target.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower())):
            tag = "[DIR]" if item.is_dir() else f"[FILE {item.stat().st_size} B]"
            entries.append(f"{tag} {item.name}")
        return "\n".join(entries) if entries else "(empty directory)"
    if name == "read_text_file":
        target = resolve_safe(args["path"])
        return target.read_text(encoding="utf-8", errors="replace")
    if name == "write_file":
        target = resolve_safe(args["path"])
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(args["content"], encoding="utf-8")
        return f"Written {len(args['content'])} chars to {target}"
    if name == "search_files":
        target = resolve_safe(args["path"])
        matches = [str(m) for m in target.rglob(args["pattern"])][:250]
        return "\n".join(matches) if matches else "No matches found."
    raise ValueError(f"Unknown tool: {name}")


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue

        msg_id = msg.get("id")
        method = msg.get("method", "")
        params = msg.get("params") or {}

        if msg_id is None:
            continue

        try:
            if method == "initialize":
                result = {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "giogio-filesystem", "version": "1.0.0"},
                }
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": TOOLS}
            elif method == "tools/call":
                text_out = handle_tool(params.get("name", ""), params.get("arguments") or {})
                result = {"content": [{"type": "text", "text": text_out}], "isError": False}
            else:
                resp = {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}
                print(json.dumps(resp, ensure_ascii=False), flush=True)
                continue

            resp = {"jsonrpc": "2.0", "id": msg_id, "result": result}
        except Exception as exc:
            resp = {"jsonrpc": "2.0", "id": msg_id, "result": {"content": [{"type": "text", "text": f"Error: {exc}"}], "isError": True}}

        print(json.dumps(resp, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()

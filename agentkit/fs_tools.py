"""Read-only tools over a folder. Least privilege: they write nothing."""
from pathlib import Path
from typing import Sequence

from .sandbox import resolve_safe_path
from .tools import Tool, tool


def make_file_tools(base_dir, max_chars: int = 20_000, examples: Sequence[str] = ()) -> "list[Tool]":
    """Returns [list_files, read_file] confined to `base_dir`.

    max_chars: cap on what read_file returns to the model (avoids filling the context).
    examples:  example file names for the read_file description.
    """
    base = Path(base_dir).resolve()
    rel = f"./{base.name}"
    examples_text = ""
    if examples:
        examples_text = " (for example: " + ", ".join(f"'{e}'" for e in examples) + ")"

    @tool(
        description=(
            f"Lists the files and directories inside the folder {rel} or a relative subfolder. "
            f"Use path='.' to list the root of {rel}."
        ),
        params={"path": f"Relative path inside {rel} to list. Defaults to '.' (root of {rel})."},
    )
    def list_files(path: str = ".") -> dict:
        try:
            target = resolve_safe_path(base, path)
            if not target.exists():
                return {"error": f"The path '{path}' does not exist."}
            if not target.is_dir():
                return {"error": f"The path '{path}' is not a directory."}

            items = []
            for item in sorted(target.iterdir()):
                items.append(item.name + ("/" if item.is_dir() else ""))
            return {"files": items}
        except PermissionError as e:
            return {"error": str(e)}
        except Exception as e:
            return {"error": f"Error listing files: {str(e)}"}

    @tool(
        description=f"Reads the full contents of a text file inside the folder {rel}.",
        params={"path": f"Relative path of the file to read inside {rel}{examples_text}."},
    )
    def read_file(path: str) -> dict:
        try:
            target = resolve_safe_path(base, path)
            if not target.exists():
                return {"error": f"The file '{path}' does not exist."}
            if not target.is_file():
                return {"error": f"The path '{path}' is not a regular file."}

            with open(target, "r", encoding="utf-8", errors="replace") as f:
                content = f.read(max_chars + 1)  # one extra character to know whether it was truncated
            if len(content) > max_chars:
                return {"content": content[:max_chars], "truncated": True, "limit_chars": max_chars}
            return {"content": content}
        except PermissionError as e:
            return {"error": str(e)}
        except Exception as e:
            return {"error": f"Error reading the file: {str(e)}"}

    return [list_files, read_file]

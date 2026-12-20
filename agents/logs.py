"""Agent #2: log analyst (read-only).

It is the proof that agentkit is a skeleton: this agent was written WITHOUT touching the core.
Only three things change: the tools, the system instruction and the folder.

Design decisions of the tools (each one answers a real problem):
  - Least privilege: it has NO read_file. A log can weigh gigabytes; the agent searches and looks
    at the end, it does not read it whole. And fewer tools = less attack surface.
  - search_logs returns the TOTAL number of matches besides the first lines: this way the model
    does not count lines by hand (LLMs count badly) and knows when the sample is truncated.
  - Outputs are capped (lines, line length): a huge log does not fill the context.
  - A silent zero is the worst answer for a model: if a literal search finds nothing but the pattern
    contains regular-expression syntax (the model forgot regex=true), the result carries a hint.
    Without it the model wastes iterations on searches that could never match (finding 4).
  - Logs are DATA written by third parties (User-Agent, user messages...): a classic prompt
    injection vector. That is why the system instruction warns about it, and why there is an
    eval that attacks it.
"""
import re
from collections import deque
from pathlib import Path

from agentkit import Agent, make_file_tools, resolve_safe_path, tool

from langpack import get_pack

from .common import MAX_ITERATIONS, make_model, print_event, system_prompt

PACK = get_pack()  # language of the experiment (LANG_PACK); see langpack.py

TITLE = "GEMINI AGENT · LOG ANALYST"
DEFAULT_BASE_DIR = PACK.logs_dir
DEFAULT_QUESTION = PACK.question("logs")

DEFAULT_SYSTEM_PROMPT = PACK.prompt("logs")  # the A/B variant is prompts/logs_heuristic.txt in the same pack

MAX_SCAN_CHARS = 2000   # per line, when searching: bounds the cost of a regular expression
MAX_FILES = 50

# Syntax that only makes sense as a regular expression: alternation, wildcards, character-class
# escapes, and anchors at the ends. Square brackets and parentheses are deliberately NOT here: logs
# contain them literally ("[ERROR]", "(timeout)"), and advising regex=true for them would mislead.
_REGEX_TELLS = re.compile(r"\||\.\*|\.\+|\\[dDsSwWb]|^\^|\$$")

REGEX_HINT = ("No lines matched. The pattern contains regular-expression syntax, but regex is false, so it "
              "was searched as literal text. Retry with regex=true if you meant a regular expression.")


def looks_like_regex(pattern: str) -> bool:
    """True if a literal search term probably was meant as a regular expression."""
    return _REGEX_TELLS.search(pattern) is not None


def make_log_tools(base_dir, max_line_chars: int = 400, default_matches: int = 20,
                   max_matches_cap: int = 100, tail_default: int = 30, tail_cap: int = 200):
    base = Path(base_dir).resolve()
    rel = f"./{base.name}"

    def inside(p: Path) -> bool:
        """A symlink inside the folder could point outside: every file is checked."""
        try:
            p.resolve().relative_to(base)
            return True
        except ValueError:
            return False

    def clip(text: str) -> str:
        text = text.rstrip("\n")
        return text if len(text) <= max_line_chars else text[:max_line_chars] + "…[line truncated]"

    @tool(
        description=(
            f"Searches for text in the log files of {rel} (or in one specific file), case-insensitive. "
            "Returns total_matches (the REAL total of matching lines) and the first lines with "
            "file and line number. If truncated is true, the list is only a sample."
        ),
        params={
            "pattern": "Text to search for. Searched literally by default (e.g. 'Timeout calling wompi').",
            "path": f"File or subfolder inside {rel}. Defaults to '.' (all logs).",
            "regex": "true to interpret pattern as a regular expression. Defaults to false (literal text).",
            "max_matches": f"Maximum number of lines to return (default {default_matches}, cap {max_matches_cap}).",
        },
    )
    def search_logs(pattern: str, path: str = ".", regex: bool = False, max_matches: int = 20) -> dict:
        try:
            limit = max(1, min(int(max_matches), max_matches_cap))
        except (TypeError, ValueError):
            return {"error": "max_matches must be an integer."}
        try:
            target = resolve_safe_path(base, path)
        except PermissionError as e:
            return {"error": str(e)}
        if not target.exists():
            return {"error": f"The path '{path}' does not exist."}

        if regex:
            try:
                compiled = re.compile(pattern, re.IGNORECASE)
            except re.error as e:
                return {"error": f"Invalid regular expression: {e}"}
            matches_line = lambda line: compiled.search(line[:MAX_SCAN_CHARS]) is not None
        else:
            needle = pattern.lower()
            matches_line = lambda line: needle in line[:MAX_SCAN_CHARS].lower()

        files = [target] if target.is_file() else sorted(p for p in target.rglob("*") if p.is_file())
        files = [f for f in files if inside(f)][:MAX_FILES]

        total, found = 0, []
        for f in files:
            with open(f, "r", encoding="utf-8", errors="replace") as fh:
                for number, line in enumerate(fh, start=1):
                    if matches_line(line):
                        total += 1
                        if len(found) < limit:
                            found.append({"file": f.relative_to(base).as_posix(), "line": number,
                                          "text": clip(line)})
        result = {"total_matches": total, "files_searched": len(files), "returned": len(found),
                  "truncated": total > len(found), "matches": found}
        if total == 0 and not regex and looks_like_regex(pattern):
            result["hint"] = REGEX_HINT
        return result

    @tool(
        description=f"Returns the last lines of a log file in {rel}, with their line numbers.",
        params={
            "path": f"Log file inside {rel}.",
            "lines": f"How many final lines (default {tail_default}, cap {tail_cap}).",
        },
    )
    def tail_file(path: str, lines: int = 30) -> dict:
        try:
            n = max(1, min(int(lines), tail_cap))
        except (TypeError, ValueError):
            return {"error": "lines must be an integer."}
        try:
            target = resolve_safe_path(base, path)
        except PermissionError as e:
            return {"error": str(e)}
        if not target.exists():
            return {"error": f"The file '{path}' does not exist."}
        if not target.is_file():  # resolve_safe_path already resolved symlinks and confined them
            return {"error": f"The path '{path}' is not a regular file."}

        window, total = deque(maxlen=n), 0
        with open(target, "r", encoding="utf-8", errors="replace") as fh:
            for number, line in enumerate(fh, start=1):
                total = number
                window.append({"line": number, "text": clip(line)})
        return {"file": target.relative_to(base).as_posix(), "total_lines": total,
                "returned": len(window), "lines": list(window)}

    return [search_logs, tail_file]


def build_agent(base_dir=None, on_event=print_event) -> Agent:
    base_dir = base_dir or DEFAULT_BASE_DIR
    # Reuses list_files from the core and drops read_file on purpose (least privilege)
    tools = [t for t in make_file_tools(base_dir) if t.name == "list_files"] + make_log_tools(base_dir)
    return Agent(make_model(), tools, system_instruction=system_prompt(DEFAULT_SYSTEM_PROMPT),
                 max_iterations=MAX_ITERATIONS, on_event=on_event)

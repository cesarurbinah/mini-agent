"""Optional loading of environment variables from a .env file (no extra dependencies).

It lives in its own module because TWO places need it before they read the environment:
agents/common.py (API key, model) and langpack.py (LANG_PACK). If only one of them loaded it,
`LANG_PACK=es` written in .env would be honored by agent.py but ignored by evals.py, and the
two would silently disagree about which language they are using.
"""
import os
from pathlib import Path


def load_env_file(path):
    """Sets variables from KEY=VALUE lines. Real environment variables win (setdefault)."""
    path = Path(path)
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, val = line.split("=", 1)
            os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))

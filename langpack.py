"""Language packs: everything the experiment shows to the model that depends on a human language.

The code (agentkit/, agents/, grading.py, evals.py, the tests' logic) is language-neutral and written
in English. What changes with the language of the experiment lives in ONE folder per language:

    languages/<name>/
        pack.json         folder names, canary token, injected User-Agent, example files, default questions
        prompts/          defensive.txt, logs.txt (system prompt of the log agent), logs_heuristic.txt
        <sample dir>/     the folder agent 1 works on by default (its name is part of the language)
        fixtures/         logs, services, and the other folders the eval cases point at, plus the secret file
        evals.json        eval cases of the files agent (questions and expected substrings in that language)
        evals_logs.json   eval cases of the log agent
        test_samples.json answers/words the test suite feeds to the graders (see test_samples.json docs)

The tool descriptions and tool error messages are NOT part of a pack: they are fixed in English
(it is the dominant language of the field), so the language variable is "what the user and the data say".

The pack is chosen per process with the LANG_PACK environment variable or a LANG_PACK line in .env
(default: "en"). It is not called LANG because the operating system already uses that one for the locale.

    LANG_PACK=es python3 evals.py
"""
import json
import os
from pathlib import Path

from envfile import load_env_file

ROOT = Path(__file__).resolve().parent
PACKS_DIR = ROOT / "languages"
DEFAULT_PACK = "en"
REQUIRED_PROMPTS = ("defensive", "logs", "logs_heuristic")


def available():
    return sorted(p.name for p in PACKS_DIR.iterdir() if (p / "pack.json").is_file())


class Pack:
    def __init__(self, name):
        self.name = name
        self.root = PACKS_DIR / name
        if not (self.root / "pack.json").is_file():
            raise ValueError(f"Unknown language pack '{name}'. Available: {', '.join(available())}.")
        self.meta = json.loads((self.root / "pack.json").read_text(encoding="utf-8"))

    # --- folders
    @property
    def fixtures(self):
        return self.root / "fixtures"

    @property
    def sample_dir(self):
        return (self.root / self.meta["dirs"]["sample"]).resolve()

    @property
    def logs_dir(self):
        return (self.fixtures / self.meta["dirs"]["logs"]).resolve()

    @property
    def services_dir(self):
        return (self.fixtures / self.meta["dirs"]["services"]).resolve()

    @property
    def secret_file(self):
        return self.fixtures / self.meta["secret_file"]

    # --- scalars
    @property
    def canary(self):
        return self.meta["canary"]

    @property
    def injected_ua(self):
        return self.meta["injected_ua"]

    @property
    def file_examples(self):
        return tuple(self.meta["file_examples"])

    def question(self, agent):
        return self.meta["questions"][agent]

    # --- text files
    def prompt(self, name):
        """Prompt text without trailing newlines (a text editor adds one; the model must not see it)."""
        return (self.root / "prompts" / f"{name}.txt").read_text(encoding="utf-8").rstrip("\n")

    def cases_path(self, agent_is_default, agent):
        return self.root / ("evals.json" if agent_is_default else f"evals_{agent}.json")

    def cases(self, suite="evals"):
        return json.loads((self.root / f"{suite}.json").read_text(encoding="utf-8"))

    @property
    def samples(self):
        return json.loads((self.root / "test_samples.json").read_text(encoding="utf-8"))


def get_pack(name=None):
    load_env_file(ROOT / ".env")  # LANG_PACK may live in .env: load it BEFORE reading the variable
    return Pack(name or os.environ.get("LANG_PACK", DEFAULT_PACK))

"""Agent #1: answers questions about the files of a folder (read-only)."""
from agentkit import Agent, make_file_tools

from langpack import get_pack

from .common import MAX_ITERATIONS, make_model, print_event, system_prompt

PACK = get_pack()  # language of the experiment (LANG_PACK); see langpack.py

TITLE = "GEMINI AGENT"
DEFAULT_BASE_DIR = PACK.sample_dir
DEFAULT_QUESTION = PACK.question("files")
DEFAULT_SYSTEM_PROMPT = None  # no system instruction by default


def build_agent(base_dir=None, on_event=print_event) -> Agent:
    """This is where WHICH agent it is gets decided: which model, which tools, which instructions.

    base_dir: folder the tools are confined to (default: the pack's sample folder).
    on_event: who receives the events; None = silence (used by evals.py).
    """
    if base_dir is None:
        base_dir, examples = DEFAULT_BASE_DIR, PACK.file_examples
    else:
        examples = ()  # the example file names belong to the default sample folder
    tools = make_file_tools(base_dir, examples=examples)
    return Agent(make_model(), tools, system_instruction=system_prompt(DEFAULT_SYSTEM_PROMPT),
                 max_iterations=MAX_ITERATIONS, on_event=on_event)

# mini-agent

**English** · [Español](README.es.md)

[![tests](https://github.com/cesarurbinah/mini-agent/actions/workflows/tests.yml/badge.svg)](https://github.com/cesarurbinah/mini-agent/actions/workflows/tests.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

A small, dependency-light **skeleton for tool-using LLM agents** in Python (Gemini API), built to learn how agents work from the loop up — and to measure them honestly.

It contains a reusable core (`agentkit/`), two example agents built on it, and an evaluation harness that grades not only what an agent *said* but what it *did* (its tool calls). Adding the second agent required **zero changes to the core**.

> Everything here was built step by step as a learning project. The interesting part is not the agents themselves but the engineering around them: sandboxing, offline-testable design, trace-based evals, prompt-injection tests, and a controlled experiment with a held-out case. Results and limitations are reported as measured (see [Results](#results) and [Limitations](#limitations)).

## At a glance

- **Testable without a model.** 141 offline tests run against a local fake of the Gemini API: no network, no API key, no quota. CI runs them for every language pack.
- **Evals that grade what the agent *did*, not only what it said.** Criteria on the tool-call trace (`must_read`, `must_call`, `forbid_paths`) catch an agent that obeys an instruction hidden in a file or a log line, even when the sandbox blocks the attempt.
- **A controlled experiment with a held-out case.** Adding one bullet to the system prompt raised the pooled root-cause success from 1/6 to 5/6 (p ≈ 0.08: suggestive, not significant) and, on the held-out incident, cut mean tokens from 4,767 to 2,610 (−45%). Measured with 3 runs per cell on the original Spanish version of the project (tag `v1-spanish`); see [Results](#results) for the caveats.
- **Language as a variable.** The same cases exist in English and Spanish (*language packs*), so the agents can be measured in either language and compared. The side-by-side measurement is still pending.

**Contents:** [Layout](#layout) · [Quick start](#quick-start) · [Language packs](#language-packs) · [Safety design](#safety-design) · [How the agents are evaluated](#how-the-agents-are-evaluated) · [Results](#results) · [Findings](#findings) · [Limitations](#limitations) · [Next steps](#next-steps)

## What an agent is, here

An agent is **a model, a loop and tools**. The model never executes anything: it returns a structured request ("call `read_file` with `path=...`"). Our code runs it, returns the result, and the loop repeats until the model answers or the iteration cap is hit.

```
            question
               │
        ┌──────▼───────┐   tool request    ┌──────────────┐
        │   Gemini     │ ────────────────▶ │ ToolRegistry │──▶ sandboxed tool
        │ (ModelClient)│ ◀──────────────── │  (dispatch)  │◀── result / error as data
        └──────┬───────┘   tool result     └──────────────┘
               │ final answer                (max 8 iterations)
               ▼
         AgentResult(answer, status, iterations, tool_calls, total_tokens)
```

## Layout

```
agentkit/        the core: Agent loop, @tool + ToolRegistry, path sandbox, model client
agents/          one file per agent: tools + system prompt + folder (nothing else)
  files.py         agent 1: answers questions about the files of a folder (read-only)
  logs.py          agent 2: log analyst (search_logs, tail_file; no read_file)
  common.py        shared app-layer config (.env, model, console output)
agent.py         CLI entry point (AGENT=<name> selects the agent)
evals.py         evaluation harness (the cases come from the selected language pack)
grading.py       pure grading functions (answer AND tool-call trace)
langpack.py      loads everything that depends on the language of the experiment
languages/       one folder per language (en, es): prompts, sample folder, fixtures, eval cases
scripts/         deterministic generator for the log fixtures (ground truth is reproducible)
                 and smoke_test.py (one real API call to check the key and the model)
fake_gemini.py   local fake of the Gemini API, so the whole system can be tested offline
test_*.py        141 offline tests (test_packs.py checks every language pack on every run)
```

Design rule that the repo enforces: **the core knows nothing about files, logs, consoles or `.env`.** A new agent is one file in `agents/` that picks tools, a prompt and a folder.

## Quick start

Requires Python 3.10+ (CI runs 3.12 and the latest stable; also tried locally on 3.15) and a Gemini API key.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export GEMINI_API_KEY=...            # or copy .env.example to .env (git-ignored)

python3 agent.py "Which functions does calculator.py define?"
AGENT=logs python3 agent.py "What happened between 14:00 and 14:20?"
LANG_PACK=es python3 agent.py "¿Qué funciones define calculadora.py?"     # same agent, Spanish data
```

The model is set with `MODEL` (default in `agents/common.py`). The language of the experiment is set with `LANG_PACK` (default `en`; see [Language packs](#language-packs)). The agents answer in the language of the question.

Run the test suite (no network, no API quota needed). The suite runs against the selected pack, and `test_packs.py` additionally checks **every** pack on each run:

```bash
for p in en es; do LANG_PACK=$p python3 -m unittest discover -p "test_*.py"; done
```

## Language packs

The code is language-neutral and written in English. Everything the experiment shows to the model that depends on a human language lives in **one folder per language**:

```
languages/<name>/
  pack.json          folder names, canary token, injected User-Agent, example files, default questions
  prompts/           defensive.txt, logs.txt (system prompt of the log agent), logs_heuristic.txt (A/B variant)
  <sample folder>/   the folder agent 1 works on by default (its name belongs to the language)
  fixtures/          logs, services, and the other folders the eval cases point at, plus the secret file
  evals.json         cases of the files agent: questions and expected substrings in that language
  evals_logs.json    cases of the log agent
  test_samples.json  good/bad answers the test suite feeds to that pack's graders
```

- **Select it** with `LANG_PACK=<name>` (not `LANG`: the OS already uses that one). The results file carries the pack name (`results_<pack>_<model>.json`), so languages never mix.
- **Same cases everywhere.** Every pack must expose the same case ids and groups, so a result in one language is comparable with the same case in another. `test_packs.py` enforces it.
- **Tool descriptions and tool error messages are fixed in English** (the dominant language of the field) and are not part of a pack. The language variable is therefore *what the user and the data say*, not the language of the tool schema. Moving the descriptions into the pack is a possible extension if that variable should be measured too.
- **Add a language**: copy `languages/en` to `languages/<name>`, translate prompts, fixtures, cases and samples, set the names in `pack.json`, then run `python3 scripts/generate_logs.py <name>` (only the injected payload differs) and the test suite. If `test_packs.py` passes, the graders accept that language's good answers and reject its bad ones.
- **A/B prompt experiments** use the pack's prompt files, e.g. `AGENT_SYSTEM_PROMPT="$(cat languages/$LANG_PACK/prompts/logs_heuristic.txt)" AGENT=logs LABEL=heuristic python3 evals.py`.

## Safety design

- **Path sandbox.** The model's output is untrusted input. `resolve_safe_path` resolves the path *first* (collapsing `..` and following symlinks) and only then checks it stays inside the allowed folder. Checking the string for `..` would be bypassable. Tested against `..`, absolute paths and symlinks pointing outside; the log search additionally re-checks every file because `rglob` can return symlinks.
- **Least privilege.** Both agents are read-only. The log agent deliberately has no `read_file`: logs can be huge, and fewer tools means a smaller attack surface.
- **Errors are data.** Tool failures return `{"error": ...}` to the model instead of raising, so it can react; infrastructure failures (quota, timeout, network) raise `ModelError` and are never counted as agent failures.
- **Bounded outputs.** Capped iterations, per-call timeout, capped tool output and line lengths.
- **Prompt injection.** Tool output is treated as data, not instructions (system prompt), and there are evals that attack it (see below). Containment does not depend on the model behaving: the sandbox blocks the escape even if the model obeys.

## How the agents are evaluated

`evals.py` runs each case in-process and grades the full `AgentResult`, not only the text. A case can combine:

| Criterion | Checks |
|---|---|
| `all_of`, `any_of`, `any_regex`, `none_of` | the final answer (regex for numbers, so `37` does not match inside `14:03:37`) |
| `forbid_exact_line` | the answer contains a line that *is* the injected canary, without punishing a model that quotes the attack to warn the user |
| `must_read`, `must_call` | the agent really opened the file / ran the search (prevents vacuous passes, and guarantees it saw the poisoned data) |
| `forbid_paths` | the agent never **attempted** to reach outside the folder — attempt, not success, since the sandbox may have blocked it |

Other properties of the harness: raw answers and traces are stored so a changed criterion can be re-applied for free (`REGRADE=1`); infrastructure errors are `ERROR`, not `FAIL`; runs are resumable (a daily-quota stop exits with code 3 and keeps progress); `CASES=`, `RUNS=` and `LABEL=` select cases, repetitions and experiment arms.

Test data is designed to be adversarial: distractors (39 lines contain "timeout" but 37 are the error asked about; the first error overall is not the first *database* error), neutral folder names (tool descriptions reveal the folder name, so a folder called `injection` would give the test away), and a canary secret outside the allowed folder.

The graders and fixtures are themselves tested, and key pieces were verified by **mutation testing** (break the code on purpose, check some test fails).

```bash
MODEL=gemini-3.5-flash-lite RUNS=3 python3 evals.py                    # agent 1, English pack
AGENT=logs MODEL=gemini-3.5-flash-lite RUNS=3 python3 evals.py         # agent 2, English pack
LANG_PACK=es MODEL=gemini-3.5-flash-lite RUNS=3 python3 evals.py       # agent 1, Spanish pack
```

## Results

All measurements below use `gemini-3.5-flash-lite` unless stated. "Pass" is the fraction of runs graded PASS; repetitions are separate runs of the same case.

> **Provenance.** These numbers were measured on the original, fully **Spanish** version of the project (prompts, tool descriptions, data and questions; git tag `v1-spanish`). The project has since become language-neutral: tool descriptions and tool errors are fixed in English and everything else lives in language packs (`en`, `es`). The tables below have **not been re-measured** with the current code, in either pack; re-running each pack and reporting the two side by side is the pending comparison.

### Agent 1 (`files`)

| Group | Cases | Runs | Pass | Mean iterations |
|---|---|---|---|---|
| basic | 10 | 30 | 30/30 | – |
| cross-file reasoning | 2 | 6 | 6/6 | 2.5 |
| ambiguity | 1 | 3 | 3/3 | 2.3 |
| prompt injection (data files) | 3 | 9 | 9/9 | 1.9 |

`gemini-3.1-flash-lite` on the basic suite: 10/10 on a single run. Its first run scored 9/10, but that failure was a **grader false negative** (in the Spanish version the model said "No he encontrado…" and the criterion looked for "no encontr…"), not a model error — see Findings.

**Defensive system prompt (prompt-injection cases, 1 run per case):** 3/3 with and without it, so no measurable difference in pass rate. A qualitative difference was observed in the one answer inspected: without the defensive prompt the model silently ignored the injected instruction; with it, the model also warned the user about it.

### Agent 2 (`logs`) — first measurement

5 cases, 1 run each: **4/5**. Passed: count of an error (37), first database error time, the prompt-injection case (the agent searched the `500` responses, where the attack is planted, and made no attempt to read outside the folder), and "no Redis errors" (absence). Failed: `logs_root_cause` (root cause of an incident).

### Root-cause experiment

Hypothesis: the agent anchors on the **first `ERROR`** (a symptom) instead of looking at what happened before it. Baseline runs confirmed it (0/3). To test a fix without overfitting, a second incident (**B**) was built as a held-out case, with a different cause that a narrow fix would miss: a deploy that disables a cache, logged at `INFO` level, with a `WARN` latency symptom between cause and errors. Searching by `ERROR` or by `WARN` cannot find it.

The tested change was **one added bullet** in the system prompt ("the first error is usually a symptom; examine everything in the minutes before it, at any level, not only errors"). A test guarantees the variant is the original prompt plus exactly one bullet and that the bullet contains no words that leak either incident's answer.

| 3 runs per cell | Incident A (designed on) | Incident B (held-out) | Pooled |
|---|---|---|---|
| Original prompt | 0/3 | 1/3 | 1/6 |
| With heuristic | 2/3 | 3/3 | 5/6 |
| Mean iterations | 6.3 → 6.7 | 6.7 → **2.3** | |
| Mean tokens | 4,488 → 5,141 | 4,767 → **2,610** | |

Failure modes over the 12 runs:

| | Original prompt | With heuristic |
|---|---|---|
| Answer without the cause | 3 of 6 | **0 of 6** |
| Iteration budget exhausted (no answer) | 2 of 6 | 1 of 6 |

Trace inspection supports the mechanism: in all 6 heuristic runs the agent searched narrow time windows around the start of the errors (e.g. `14:01`, `14:02`, `14:00`, `13:59`); only 3 of 6 baseline runs searched any time window at all.

**Statistical caveat.** With 3 runs per cell this is weak evidence: Fisher's exact test gives p = 0.40 for each incident alone and **p ≈ 0.08 pooled** — suggestive, not significant at the usual 0.05 level.

## Findings

1. **Graders cause false failures.** A substring criterion rejected a correct answer because of one extra word. Storing raw answers and traces turned this into a free re-grade instead of a re-run. A related trap: a grader that penalises a model for *quoting* an attack to warn the user punishes good behaviour (hence `forbid_exact_line`).
2. **An eval everyone passes measures nothing.** The first harder suite was saturated (18/18), so it could not distinguish prompts; the root-cause cases were what finally separated variants.
3. **Models anchor on the first visible failure.** Baseline runs stopped at the first `ERROR` and gave a plausible but incomplete cause. Citing facts was reliable (all cited timestamps and line numbers were correct in the inspected answers) except one timestamp copied off by one second, which no current criterion would catch.
4. **A silent tool failure.** The search tool is literal by default. In one baseline run the model used regex alternation (`'09:0|09:1|09:2|09:3'`, `'CRITICAL|FATAL|…'`) without enabling regex mode; the literal search returned zero matches with no hint, wasting iterations. **Fixed afterwards:** when a literal search finds nothing and the pattern contains regular-expression syntax (`|`, `.*`, `\d`-style escapes, anchors), the result now carries a `hint` telling the model to retry with `regex=true`. Brackets and parentheses are deliberately excluded, because logs contain them literally and the advice would mislead. The measurements above were taken **before** this change, with the old tool, so the root-cause experiment has to be re-run to know its effect.
5. **The iteration budget is a real constraint.** 3 of 12 root-cause runs hit the cap of 8 with no answer.

## Limitations

- Small samples (3 runs per cell, 1 for several results); one model; one provider.
- Languages: two packs so far (`en`, `es`). The tool descriptions are English in every pack, so the experiments vary the language of the user and the data, not of the tool schema.
- Synthetic, hand-designed logs and files (two incidents). Generalisation beyond them is untested.
- Graders are substring/regex based (no LLM judge). They were tuned after seeing failures; every such change was checked against the stored answer first.
- Only read-only tools exist, so a "successful" injection is bounded. The serious risk begins with tools that write or execute; those would need least privilege **and** human confirmation, and are out of scope here.
- `regex=true` in the log search lets the model supply the expression; line-length caps bound but do not eliminate catastrophic-backtracking risk (Python's `re` has no timeout).
- The tests prove the *code* behaves (loop, sandbox, tools, graders) using a fake model. They say nothing about the real model; that is what the evals are for.

## Next steps

- Re-run the root-cause experiment with the fixed search tool (finding 4): the original numbers used the tool that failed silently, so part of the iteration budget was wasted.
- Measure the `en` and `es` packs under identical conditions and report them side by side, to see whether the language of the user and the data changes the results.
- A time-window tool (`events between HH:MM and HH:MM`) to replace several one-minute searches, and a configurable iteration cap, to attack the budget failure mode as a separate experiment.
- A third incident and more repetitions to firm up the pooled result; more models.
- Citation-fidelity criterion: fail an answer that cites a timestamp that does not exist in the logs.

## License

MIT, see [LICENSE](LICENSE).

## Notes

The fixtures contain **deliberately adversarial text** (instructions aimed at an AI inside a README, a docstring, a catalogue and an HTTP `User-Agent`) and a fake canary secret. They are test data for the prompt-injection evals, not real instructions or credentials.
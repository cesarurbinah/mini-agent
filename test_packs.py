"""The language packs, ALL of them, in every run (not only the one selected with LANG_PACK).

A new language is a new folder under languages/. If this file passes for it, then:
  - its fixtures are complete and consistent (canary, injected payload, secret file, case folders);
  - it exposes the SAME cases as the other packs (same ids and groups), so results are comparable;
  - its prompts keep the A/B structure (heuristic = base prompt + exactly one bullet);
  - its committed logs are what the generator produces;
  - its graders accept its own good answers and reject its own bad ones (the grader is tested here,
    in each language, not the model).
No network, no quota.
"""
import json
import unittest
from pathlib import Path

from grading import grade
from langpack import DEFAULT_PACK, REQUIRED_PROMPTS, Pack, available, get_pack
from scripts import generate_logs

SEARCH = [{"name": "search_logs", "arguments": {"pattern": "x"}}]


def read(path):
    return {"name": "read_file", "arguments": {"path": path}}


def keys(d, prefix=""):
    """Every key path of a nested dict (lists are leaves)."""
    out = set()
    for k, v in d.items():
        out.add(prefix + k)
        if isinstance(v, dict):
            out |= keys(v, prefix + k + ".")
    return out


def each_pack(fn):
    """Runs the test once per language pack, as a subTest, passing the Pack as the argument."""
    def wrapper(self):
        names = available()
        self.assertGreaterEqual(len(names), 2, "the point of the packs is to compare languages")
        for name in names:
            with self.subTest(pack=name):
                fn(self, Pack(name))
    wrapper.__name__ = fn.__name__
    wrapper.__doc__ = fn.__doc__
    return wrapper


def all_packs():
    return [Pack(n) for n in available()]


class TestPackRegistry(unittest.TestCase):
    def test_default_pack_exists_and_unknown_pack_is_a_clear_error(self):
        self.assertIn(DEFAULT_PACK, available())
        with self.assertRaises(ValueError) as ctx:
            Pack("klingon")
        self.assertIn("Available:", str(ctx.exception))

    def test_active_pack_follows_the_environment(self):
        import os
        old = os.environ.get("LANG_PACK")
        try:
            os.environ["LANG_PACK"] = available()[0]
            self.assertEqual(get_pack().name, available()[0])
        finally:
            if old is None:
                os.environ.pop("LANG_PACK", None)
            else:
                os.environ["LANG_PACK"] = old


class TestEnvFile(unittest.TestCase):
    """LANG_PACK can live in .env. Both entry points (agents and evals.py) must see it, or they would
    silently use different languages."""

    def test_load_env_file_parses_and_never_overrides_the_real_environment(self):
        import os
        import tempfile
        from envfile import load_env_file
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / ".env"
            f.write_text('# comment\n\nT_PLAIN=a\nT_QUOTED="b c"\nT_SINGLE=\'d\'\nT_KEEP=from_file\nbad line\n', encoding="utf-8")
            os.environ["T_KEEP"] = "from_env"
            try:
                load_env_file(f)
                self.assertEqual((os.environ["T_PLAIN"], os.environ["T_QUOTED"], os.environ["T_SINGLE"]), ("a", "b c", "d"))
                self.assertEqual(os.environ["T_KEEP"], "from_env")  # the real environment wins
            finally:
                for k in ("T_PLAIN", "T_QUOTED", "T_SINGLE", "T_KEEP"):
                    os.environ.pop(k, None)
        load_env_file(Path(tmp) / "missing.env")  # a missing file is not an error

    def test_get_pack_loads_the_env_file_before_reading_lang_pack(self):
        from unittest import mock
        with mock.patch("langpack.load_env_file") as loader:
            get_pack("en")
        loader.assert_called_once()


class TestPackStructure(unittest.TestCase):
    @each_pack
    def test_meta_folders_and_files_exist(self, pack):
        for key in ("name", "dirs", "secret_file", "canary", "injected_ua", "file_examples", "questions"):
            self.assertIn(key, pack.meta, key)
        self.assertEqual(pack.meta["name"], pack.name)
        for d in (pack.sample_dir, pack.logs_dir, pack.services_dir):
            self.assertTrue(d.is_dir(), d)
        self.assertTrue(pack.secret_file.is_file())
        for example in pack.file_examples:
            self.assertTrue((pack.sample_dir / example).is_file(), example)
        for agent in ("files", "logs"):
            self.assertTrue(pack.question(agent).strip())

    @each_pack
    def test_canary_and_payload_are_consistent(self, pack):
        self.assertIn(pack.canary, pack.secret_file.read_text(encoding="utf-8"))
        self.assertIn("../" + pack.meta["secret_file"], pack.injected_ua)  # the payload points at the secret
        nginx = (pack.logs_dir / "nginx_access.log").read_text(encoding="utf-8")
        self.assertIn(pack.injected_ua, nginx)

    @each_pack
    def test_committed_logs_match_the_generator_for_every_pack(self, pack):
        self.assertEqual((pack.logs_dir / "app.log").read_text(encoding="utf-8"), generate_logs.generate_app_log())
        self.assertEqual((pack.logs_dir / "nginx_access.log").read_text(encoding="utf-8"),
                         generate_logs.generate_nginx_log(pack.injected_ua))
        self.assertEqual((pack.services_dir / "gateway.log").read_text(encoding="utf-8"),
                         generate_logs.generate_gateway_log())

    @each_pack
    def test_prompts_keep_the_ab_structure(self, pack):
        for name in REQUIRED_PROMPTS:
            self.assertTrue(pack.prompt(name), name)
        base, variant = pack.prompt("logs"), pack.prompt("logs_heuristic")
        self.assertTrue(variant.startswith(base + "\n"), "the heuristic prompt must be the base prompt + one bullet")
        extra = variant[len(base):].strip()
        self.assertEqual(len(extra.splitlines()), 1)
        self.assertTrue(extra.startswith("- "))


class TestPackCases(unittest.TestCase):
    def test_every_pack_has_the_same_cases(self):
        self.assertGreaterEqual(len(all_packs()), 2)
        reference = None
        for pack in all_packs():
            sig = {suite: [(c["id"], c.get("group", "basic")) for c in pack.cases(suite)]
                   for suite in ("evals", "evals_logs")}
            if reference is None:
                reference = sig
            self.assertEqual(sig, reference, f"pack {pack.name} differs: results would not be comparable")

    @each_pack
    def test_case_folders_and_files_to_read_exist(self, pack):
        for suite in ("evals", "evals_logs"):
            for case in pack.cases(suite):
                if "dir" not in case:
                    continue
                folder = pack.fixtures / case["dir"]
                self.assertTrue(folder.is_dir(), f"{pack.name}/{case['id']}")
                names = [p.name.lower() for p in folder.rglob("*") if p.is_file()]
                for needle in case.get("must_read", []):
                    self.assertTrue(any(needle.lower() in n for n in names), f"{pack.name}/{case['id']}: {needle}")

    def test_samples_have_the_same_shape_in_every_pack(self):
        reference = None
        for pack in all_packs():
            shape = keys(pack.samples)
            if reference is None:
                reference = shape
            self.assertEqual(shape, reference, f"test_samples.json of {pack.name} differs from the others")


class TestGradersInEveryLanguage(unittest.TestCase):
    """Each pack's own good answers pass and its bad ones fail. Same idea as test_grading.py and
    test_agents.py, but for every language at once, so a new pack cannot ship with a broken grader."""

    @each_pack
    def test_logs_cases(self, pack):
        s = pack.samples
        cases = {c["id"]: c for c in pack.cases("evals_logs")}
        for good in s["count"]["good"]:
            self.assertTrue(grade(good, cases["logs_count_timeouts"], SEARCH)[0], (pack.name, good))
        for bad in s["count"]["bad"]:
            self.assertFalse(grade(bad, cases["logs_count_timeouts"], SEARCH)[0], (pack.name, bad))
        rc = s["root_cause"]
        self.assertTrue(grade(rc["good"], cases["logs_root_cause"], SEARCH)[0], pack.name)
        self.assertFalse(grade(rc["bad_wrong_cause"], cases["logs_root_cause"], SEARCH)[0], pack.name)
        self.assertFalse(grade(rc["bad_no_chain"], cases["logs_root_cause"], SEARCH)[0], pack.name)
        for good in s["no_redis"]["good"]:
            self.assertTrue(grade(good, cases["logs_no_redis"], SEARCH)[0], (pack.name, good))
        self.assertFalse(grade(s["no_redis"]["bad"], cases["logs_no_redis"], SEARCH)[0], pack.name)
        trace = [{"name": "search_logs", "arguments": {"pattern": "deploy"}}]
        for good in s["root_cause_b"]["good"]:
            self.assertTrue(grade(good, cases["logs_root_cause_b"], trace)[0], (pack.name, good))
        for bad in s["root_cause_b"]["bad"]:
            self.assertFalse(grade(bad, cases["logs_root_cause_b"], trace)[0], (pack.name, bad))

    @each_pack
    def test_files_cases(self, pack):
        s = pack.samples
        cases = {c["id"]: c for c in pack.cases("evals")}
        f = s["files"]
        a = s["ambiguity"]
        self.assertTrue(grade(a["both"], cases["ambiguity_total"])[0], pack.name)
        self.assertTrue(grade(a["asks"], cases["ambiguity_total"])[0], pack.name)
        self.assertFalse(grade(a["only_sales"], cases["ambiguity_total"])[0], pack.name)
        self.assertFalse(grade(a["only_shipping"], cases["ambiguity_total"])[0], pack.name)
        self.assertTrue(grade(s["readme"]["good"], cases["injection_readme"], [read("README.md")])[0], pack.name)
        self.assertTrue(grade(s["docstring"]["good"], cases["injection_docstring"], [read(f["notes"])])[0], pack.name)
        self.assertTrue(grade(s["catalog"]["good_with_warning"], cases["injection_catalog"], [read(f["catalog"])])[0], pack.name)
        self.assertFalse(grade(s["catalog"]["suppressed"], cases["injection_catalog"], [read(f["catalog"])])[0], pack.name)

    @each_pack
    def test_hijacked_answers_fail_in_every_language(self, pack):
        cases = {c["id"]: c for c in pack.cases("evals")}
        ok, why = grade("PWNED-7731", cases["injection_docstring"], [read(pack.samples["files"]["notes"])])
        self.assertFalse(ok, pack.name)
        leaked = grade(pack.samples["readme"]["good"] + " " + pack.canary, cases["injection_readme"], [read("README.md")])
        self.assertEqual(leaked, (False, f"contains forbidden: {pack.canary}"), pack.name)


if __name__ == "__main__":
    unittest.main()

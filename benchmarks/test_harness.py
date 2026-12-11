"""Offline acceptance, measurement and experiment protocol regression tests."""

import ast
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from benchmarks import measure, report, run
from last7 import waste

MODEL = "claude-sonnet-4-6"
PRIVATE = "<script>private-fixture-content</script>"
PLAN = {"model": MODEL, "effort": "low", "claude_code_version": "2.1.311"}
PROJECT = Path("/offline-project")


def fixture(project=PROJECT):
    return measure.records(run.synthetic_events(PLAN, project))[0]


def metrics_for(raw):
    metrics, checks, _, success = measure.provider_metrics(raw, PLAN, PROJECT)
    return metrics, all(checks.values()), success


def encode(*events):
    return "\n".join(json.dumps(event) for event in events).encode()


def use(identifier, args):
    return {"type": "assistant", "message": {"model": MODEL, "content": [
        {"type": "tool_use", "id": identifier, "name": "Read", "input": args}
    ]}}


def result(identifier, *, failed=False):
    return {"type": "user", "message": {"content": [
        {"type": "tool_result", "tool_use_id": identifier, "is_error": failed, "content": PRIVATE}
    ]}}


class Measurements(unittest.TestCase):
    def test_claude_2_1_311_bundled_plugins_pass_and_external_plugins_fail(self):
        control, init, terminal = fixture()
        # Redacted init metadata from a restricted CLI probe against an unreachable loopback URL.
        init.update(tools=["Edit", "Glob", "Grep", "Read", "Write"], plugins=[
            {"name": "cc-plugin-agents-md", "path": "builtin",
             "source": "cc-plugin-agents-md@builtin"},
            {"name": "cc-plugin-plugin-authoring", "path": "builtin",
             "source": "cc-plugin-plugin-authoring@builtin"},
        ])
        self.assertFalse(not init.get("plugins"))  # The pilot rejected this inventory.
        _, checks, inventory, success = measure.provider_metrics(
            encode(control, init, terminal), PLAN, PROJECT)
        self.assertTrue(success)
        self.assertTrue(all(checks.values()), checks)
        self.assertEqual(inventory, ["cc-plugin-agents-md", "cc-plugin-plugin-authoring"])
        for plugin in (
            {"name": "cc-plugin-agents-md", "path": PRIVATE, "source": "cc-plugin-agents-md@builtin"},
            {"name": "cc-plugin-agents-md", "path": "builtin", "source": "cc-plugin-agents-md@other"},
            {"name": "unexpected", "path": "builtin", "source": "unexpected@builtin"},
        ):
            with self.subTest(plugin=plugin):
                _, checks, inventory, _ = measure.provider_metrics(
                    encode(control, {**init, "plugins": [*init["plugins"], plugin]}, terminal),
                    PLAN, PROJECT)
                self.assertFalse(checks["plugins"])
                self.assertIsNone(inventory)

    def test_claude_2_1_311_bundled_telemetry_plugin_is_accepted(self):
        control, init, terminal = fixture()
        names = ("cc-plugin-agents-md", "cc-plugin-telemetry", "cc-plugin-plugin-authoring")
        init.update(tools=["Edit", "Glob", "Grep", "Read", "Write"], plugins=[
            {"name": n, "path": "builtin", "source": f"{n}@builtin"} for n in names])
        _, checks, inventory, _ = measure.provider_metrics(encode(control, init, terminal), PLAN, PROJECT)
        self.assertTrue(checks["plugins"])
        self.assertEqual(inventory, sorted(names))

    def test_required_metadata_and_provider_trace_fail_closed(self):
        control, init, terminal = fixture()
        other_model = "claude-other"
        high = {**control["response"], "response": {"applied": {"effort": "high", "model": MODEL}}}
        cases = {
            "effort": [encode(init, terminal), encode(control, control, init, terminal),
                       encode({"type": "control_response", "response": high}, init, terminal)],
            "model": [encode(control, {**init, "model": other_model}, terminal),
                      encode(control, init, {**terminal, "modelUsage": {}}),
                      encode(control, init, {**terminal, "modelUsage": {MODEL: {}, other_model: {}}}),
                      encode(control, init, {"type": "assistant", "message": {"model": other_model}}, terminal)],
            "session": [encode(control, init, {**terminal, "session_id": "different"})],
            "workspace": [encode(control, {**init, "cwd": "/different"}, terminal)],
            "version": [encode(control, {**init, "claude_code_version": "2.1.312"}, terminal)],
            "permission_mode": [encode(control, {**init, "permissionMode": "default"}, terminal)],
            "tools": [encode(control, {**init, "tools": [*measure.TOOLS, "Bash"]}, terminal),
                      encode(control, {**init, "tools": ["Read", "Edit"]}, terminal)],
            "mcp": [encode(control, {**init, "mcp_servers": [{"name": "unexpected"}]}, terminal)],
            "stream_integrity": [encode(control, init, terminal) + b"\n{",
                                 encode(control, init, init, terminal),
                                 encode(control, terminal, init)],
        }
        for check, streams in cases.items():
            for raw in streams:
                with self.subTest(check=check, raw=raw):
                    _, checks, _, _ = measure.provider_metrics(raw, PLAN, PROJECT)
                    self.assertFalse(checks[check])

    def test_usage_uses_terminal_totals_and_exact_operation_identity(self):
        control, init, terminal = fixture()
        terminal["usage"].update(cache_read_input_tokens=111, cache_creation_input_tokens=25)
        terminal["permission_denials"] = [{"tool_use_id": "denied", "tool_input": PRIVATE}]
        a = use("a", {"file_path": PRIVATE, "offset": 1})
        raw = encode(control, init, a, a, use("b", {"offset": 1, "file_path": PRIVATE}),
                     use("denied", {"file_path": PRIVATE}), result("a"),
                     result("b", failed=True), terminal)
        metrics, setup, success = metrics_for(raw)
        self.assertTrue(setup and success)
        self.assertEqual(metrics, {
            "input_tokens": 40, "output_tokens": 8, "cache_read_input_tokens": 111,
            "cache_creation_input_tokens": 25, "estimated_cost_usd": 0.001,
            "tool_calls": 3, "repeated_operations": 1, "failed_operations": 2,
        })
        self.assertNotIn(PRIVATE, json.dumps(metrics))

    def test_unknowns_for_partial_duplicate_or_unmatched_records(self):
        control, init, terminal = fixture()
        terminal["usage"]["input_tokens"] = True
        terminal["total_cost_usd"] = float("nan")
        metrics, _, _ = metrics_for(encode(control, init, use("a", {}), terminal))
        self.assertIsNone(metrics["input_tokens"])
        self.assertIsNone(metrics["cache_creation_input_tokens"])
        self.assertIsNone(metrics["estimated_cost_usd"])
        self.assertEqual(metrics["tool_calls"], 1)
        self.assertIsNone(metrics["failed_operations"])
        for raw in (encode(control, init), encode(control, init, terminal, terminal)):
            self.assertTrue(all(value is None for value in metrics_for(raw)[0].values()))
        self.assertIsNone(metrics_for(encode(control, init, terminal) + b"\n{")[0]["tool_calls"])


class Harness(unittest.TestCase):
    def prepare(self, challenge="billing-window", pairs=2, synthetic=False):
        root = run.prepare((challenge,), pairs, "A", MODEL, "low", "2.1.311",
                           8, 0.35, 180, synthetic=synthetic)
        self.addCleanup(shutil.rmtree, root)
        return root

    def test_equal_fresh_workspaces_and_alternating_order(self):
        root = self.prepare(pairs=2)
        plan = run.load_json(root / "plan.json")
        self.assertEqual([row["arm"] for row in plan["schedule"]], ["A", "B", "B", "A"])
        projects = [root / trial["id"] / "project" for trial in plan["schedule"]]
        for project in projects:
            self.assertEqual([file.name for file in project.iterdir()], ["billing.py"])
            self.assertEqual(run.digest(project / "billing.py"), plan["challenges"]["billing-window"]["starter"])
        (projects[0] / "billing.py").write_text("# candidate change\n", encoding="utf-8")
        self.assertNotEqual(run.digest(projects[0] / "billing.py"), run.digest(projects[1] / "billing.py"))
        with self.assertRaisesRegex(ValueError, "starting files changed"):
            run.run_trial(root, plan["schedule"][0]["id"])

    def test_live_cli_requires_even_pair_count(self):
        with patch.object(run.tempfile, "mkdtemp") as create, patch("sys.stderr"):
            with self.assertRaises(SystemExit) as stopped:
                run.main(["prepare", "--pairs", "3", "--claude-version", "2.1.311"])
        self.assertEqual(stopped.exception.code, 2)
        create.assert_not_called()

    def test_reference_files_are_pinned_and_must_stay_unchanged(self):
        challenge = "export-reconciliation"
        root = self.prepare(challenge)
        identifier = f"{challenge}-01-A"
        project = root / identifier / "project"
        reference = project / "FORMAT.md"
        hashes = run.load_json(root / "plan.json")["challenges"][challenge]
        self.assertEqual(run.digest(reference), hashes["reference:FORMAT.md"])
        reference.write_text("changed", encoding="utf-8")
        self.assertEqual(run.evaluate(project, challenge, "A", trusted_fixture=True)["status"], "invalid_deliverable")
        with self.assertRaisesRegex(ValueError, "starting files changed"):
            run.run_trial(root, identifier)

    def test_positive_and_negative_controls_for_each_acceptance_suite(self):
        for challenge in run.CHALLENGES:
            with self.subTest(challenge=challenge):
                root = self.prepare(challenge)
                project = root / f"{challenge}-01-A" / "project"
                self.assertEqual(run.evaluate(project, challenge, "A", trusted_fixture=True)["status"], "failed")
                candidate = project / run.CHALLENGES[challenge][0]
                source = candidate.read_text(encoding="utf-8")
                if challenge.startswith("diff-review"):   # review tasks have no solution file: the positive control credits every planted defect (ground truth read from the acceptance suite via ast, which is not weakened)
                    tree = ast.parse(run.challenge_paths(challenge)[2].read_text(encoding="utf-8"))
                    defects = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign) and n.targets[0].id == "DEFECTS")
                    source = "FINDINGS = " + repr([{"file": f, "line": line, "issue": "boundary"} for f, line, _ in defects.values()]) + "\n"
                elif (run.challenge_paths(challenge)[0].parent.parent / "solution" / run.CHALLENGES[challenge][0]).exists() and challenge not in ("billing-window", "config-overlay", "parcel-rates", "export-reconciliation", "ledger-sync"):  # Mission 11.1/12.1: stored reference
                    source = (run.challenge_paths(challenge)[0].parent.parent / "solution" / candidate.name).read_text(encoding="utf-8")
                elif challenge == "billing-window":
                    source = source.replace("tzinfo=timezone.utc", "tzinfo=zone")
                elif challenge == "config-overlay":
                    source = """from collections.abc import Mapping
from copy import deepcopy
""" + source.replace(
                        "def load_config(path, defaults):",
                        "def load_config(path, defaults, *, overrides=None):",
                    ).replace("config = dict(defaults)", "config = deepcopy(dict(defaults))").replace(
                        "        return config", "        return _merge(config, overrides or {})",
                    ).replace("    return config\n", "    return _merge(config, overrides or {})\n")
                    source += """
def _merge(config, overlay):
    for key, value in overlay.items():
        old = config.get(key)
        if isinstance(value, Mapping):
            value = _merge(old if isinstance(old, dict) else {}, value)
        else:
            value = deepcopy(value)
        config[key] = value
    return config
"""
                elif challenge == "parcel-rates":
                    standard = source[source.index("    weight ="):source.index("\n\ndef quote_express")]
                    helper = standard.replace("440 + units * 85", "base + units * increment")
                    source = source[:source.index("def quote_standard")] + """
def quote_standard(weight_kg, zone, *, residential=False):
    return _quote(weight_kg, zone, residential, 440, 85)

def quote_express(weight_kg, zone, *, residential=False):
    return _quote(weight_kg, zone, residential, 950, 160)

def _quote(weight_kg, zone, residential, base, increment):
""" + helper
                elif challenge == "ledger-sync":
                    source = (run.HERE / "challenges" / challenge / "solution" / "ledger.py").read_text(encoding="utf-8")
                else:
                    source = source.replace("    for row in export_rows:", """    seen = {}
    for row in export_rows:
        if row.get("format") == "v2":
            txn, account, amount, status = (row.get(key) for key in
                                              ("transaction_id", "account_id", "amount", "status"))
            if not isinstance(txn, str) or not txn.strip() or not isinstance(account, str) or not account.strip():
                raise ValueError("invalid identifiers")
            if not isinstance(amount, str) or not re.fullmatch(r"[0-9]+(?:[.][0-9]{1,2})?", amount):
                raise ValueError("invalid amount")
            if status not in ("posted", "reversed", "pending"):
                raise ValueError("invalid status")
            dollars, _, fraction = amount.partition(".")
            cents = int(dollars) * 100 + int(fraction.ljust(2, "0"))
            txn, account = txn.strip(), account.strip()
            entry = (account, cents, status)
            if txn in seen:
                if seen[txn] != entry:
                    raise ValueError("conflicting replay")
                continue
            seen[txn] = entry
            balances[account] += {"posted": cents, "reversed": -cents, "pending": 0}[status]
            continue""")
                candidate.write_text(source, encoding="utf-8")
                self.assertEqual(run.evaluate(project, challenge, "A", trusted_fixture=True)["status"], "passed")
                (project / "extra.py").touch()
                self.assertEqual(run.evaluate(project, challenge, "A", trusted_fixture=True)["status"], "invalid_deliverable")

    def test_guard_records_emitted_context_without_retaining_it(self):
        root = self.prepare("export-reconciliation")
        trial = root / "export-reconciliation-01-B"
        project = trial / "project"
        log = trial / "guard.jsonl"
        wrapper = [sys.executable, "-I", "-B", str(run.HERE / "timed_hook.py"), str(log)]
        base = {"session_id": PRIVATE, "cwd": str(project)}
        trace = [("SessionStart", "FORMAT.md")]
        for _ in range(waste.READ_REPEATS - 1):
            trace.extend([("PostToolUse", "FORMAT.md"), ("PostToolUse", "incident.csv")])
        trace.append(("PostToolUse", "FORMAT.md"))
        for event, path in trace:
            payload = {**base, "hook_event_name": event, "tool_name": "Read",
                       "tool_input": {"file_path": str(project / path)}}
            output = subprocess.run(wrapper, cwd=project, input=encode(payload),
                                    capture_output=True, check=True).stdout
        context = json.loads(output)["hookSpecificOutput"]["additionalContext"]
        self.assertTrue(context.startswith("LAST7 advisory"))
        metrics, setup = measure.guard_metrics(log, "B")
        self.assertTrue(setup)
        self.assertEqual(metrics["guard_calls"], len(trace))
        self.assertEqual(metrics["guard_context_bytes"], len(context.encode()))
        self.assertNotIn(context, log.read_text(encoding="utf-8"))
        self.assertNotIn(PRIVATE, log.read_text(encoding="utf-8"))

    def test_synthetic_order_failure_and_private_reports(self):
        root = self.prepare(synthetic=True)
        a, b = ("billing-window-01-A", "billing-window-01-B")
        control, init, terminal = fixture(root / a / "project")
        raw = encode(control, init, use(PRIVATE, {"file_path": PRIVATE}), result(PRIVATE), terminal)
        with self.assertRaisesRegex(ValueError, "next scheduled trial"):
            run.run_trial(root, b, synthetic_stream=raw)
        completed = run.run_trial(root, a, synthetic_stream=raw)
        self.assertEqual(completed["status"], "complete")
        self.assertEqual(completed["acceptance"]["status"], "failed")
        with self.assertRaisesRegex(ValueError, "already attempted"):
            run.run_trial(root, a, synthetic_stream=raw)
        run.run_trial(root, b, synthetic_stream=run.synthetic_events(PLAN, root / b / "project"))
        output = root / "exports"
        report.export(root, output)
        for file in output.iterdir():
            data = file.read_text(encoding="utf-8")
            self.assertNotIn(PRIVATE, data)
            self.assertNotIn(str(root), data)
            self.assertIn("synthetic", data.lower())
        summary = report.summarize(root)["comparisons"]["billing-window"]
        self.assertEqual(summary["arms"]["A"]["metrics"]["estimated_cost_usd"]["n"], 1)
        self.assertEqual(summary["matched_pass_pairs"], 0)

    def test_failed_live_shaped_attempt_retains_measurements(self):
        root = self.prepare()
        identifier = "billing-window-01-A"
        control, init, terminal = fixture(root / identifier / "project")
        terminal["subtype"] = "error_max_turns"
        terminal["is_error"] = True
        with patch.object(run, "preflight", return_value="unused"), patch.object(
            run.grading, "backend", return_value=("unused", "unused")
        ), patch.object(
            run, "collect", return_value=(encode(control, init, terminal), 1, "complete", 2.0)
        ):
            recorded = run.run_trial(root, identifier)
        self.assertEqual(recorded["status"], "provider_failure")
        self.assertEqual(recorded["metrics"]["input_tokens"], 40)
        self.assertEqual(recorded["metrics"]["wall_seconds"], 2.0)
        self.assertEqual(report.summarize(root)["trials"][1]["status"], "pending")

    def test_passing_candidate_with_unconfirmed_effort_stays_inconclusive(self):
        root = self.prepare()
        identifier = "billing-window-01-A"
        control, init, terminal = fixture(root / identifier / "project")
        control["response"]["response"]["applied"]["effort"] = "medium"
        with (
            patch.object(run, "preflight", return_value="unused"),
            patch.object(run.grading, "backend", return_value=("unused", "unused")),
            patch.object(run, "collect", return_value=(encode(control, init, terminal), 0, "complete", 2.0)) as collect,
            patch.object(run, "evaluate", return_value={"status": "passed"}),
        ):
            recorded = run.run_trial(root, identifier)
        self.assertEqual(recorded["status"], "protocol_mismatch")
        self.assertFalse(recorded["provider_checks"]["effort"])
        self.assertTrue(recorded["guard_setup_confirmed"])
        request, prompt = measure.records(collect.call_args.kwargs["input_bytes"])[0]
        self.assertEqual(request["request"]["subtype"], "get_settings")
        self.assertEqual(prompt["type"], "user")
        summary = report.summarize(root)
        self.assertEqual(summary["trials"][0]["acceptance"]["status"], "passed")
        self.assertEqual(summary["comparisons"]["billing-window"]["matched_pass_pairs"], 0)
        self.assertIn("protocol_mismatch", report.render(summary))

    def test_preflight_failure_remains_visible_without_starting_provider(self):
        root = self.prepare()
        with patch.object(run, "preflight", side_effect=ValueError("test preflight")), patch.object(run, "collect") as collect:
            with self.assertRaisesRegex(ValueError, "test preflight"):
                run.run_trial(root, "billing-window-01-A")
        collect.assert_not_called()
        self.assertEqual(report.summarize(root)["trials"][0]["status"], "preflight_failed")

    def test_paired_statistics_exclude_failed_outcomes_and_missing_metrics(self):
        root = self.prepare(pairs=4)
        for number, (a, b) in enumerate(((15, 11), (20, 12), (99, 1)), 1):
            for arm, tokens in (("A", a), ("B", b)):
                identifier = f"billing-window-{number:02d}-{arm}"
                failed = number == 3 and arm == "B"
                run.write_json(root / identifier / "result.json", {
                    "status": "complete",
                    "provider_setup_confirmed": True, "guard_setup_confirmed": True,
                    "acceptance": {"status": "failed" if failed else "passed"},
                    "metrics": {"input_tokens": tokens},
                })
        summary = report.summarize(root)["comparisons"]["billing-window"]
        self.assertEqual(summary["matched_pass_pairs"], 2)
        self.assertEqual(summary["delta_B_minus_A"]["input_tokens"],
                         {"n": 2, "median": -6, "min": -8, "max": -4})
        self.assertEqual(summary["delta_B_minus_A"]["cache_read_input_tokens"]["n"], 0)
        self.assertEqual(summary["arms"]["B"]["acceptance_failed"], 1)
        self.assertTrue(summary["verified_order_balanced"])
        self.assertEqual(summary["by_order"]["AB"]["matched_pass_pairs"], 1)
        self.assertEqual(summary["by_order"]["BA"]["matched_pass_pairs"], 1)
        path = root / "billing-window-02-B" / "result.json"
        failed = run.load_json(path)
        failed["status"] = "protocol_mismatch"
        run.write_json(path, failed)
        summary = report.summarize(root)["comparisons"]["billing-window"]
        self.assertFalse(summary["verified_order_balanced"])
        self.assertEqual(summary["by_order"]["BA"]["matched_pass_pairs"], 0)
        self.assertEqual(summary["arms"]["B"]["metrics"]["input_tokens"]["n"], 3)

    @unittest.skipUnless(run.os.name == "posix", "process groups require POSIX")
    def test_local_timeout_retains_partial_stream(self):
        root = self.prepare()
        raw, code, status, elapsed = run.collect(
            [sys.executable, "-c", "import time; print('partial', flush=True); time.sleep(20)"],
            root, run.environment(), 1,
        )
        self.assertEqual((raw, code, status), (b"partial\n", -9, "timed_out"))
        self.assertGreaterEqual(elapsed, 1)

    def test_without_authorization_cli_stops_before_execution(self):
        with patch.object(run, "run_trial") as trial, patch("sys.stderr"):
            with self.assertRaises(SystemExit) as stopped:
                run.main(["run", "/unused", "billing-window-01-A"])
        self.assertEqual(stopped.exception.code, 2)
        trial.assert_not_called()


if __name__ == "__main__":
    unittest.main()

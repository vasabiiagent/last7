"""Behavioral advisory benchmark: do LAST7 advisories reduce repeated operations?

N = no hooks, L = Guard installed with --optimize. The prompt asks three questions about one file and
requires a fresh Read before each, so repeated reads are induced in BOTH arms; only the difference in
repeated_operations / tokens / cost between N and L is informative. One pair is a feasibility check, not evidence.
Scenario "forced" is the original induced-repetition pilot (kept unchanged). Scenario "natural" is a realistic
multi-file bug fix where neither arm is told to read or avoid reading; repeats occur only if the agent chooses them.
Offline: `prepare`, `report`, `accept`. Live: `run ... --execute-subscription` (exit 3 on protocol mismatch).
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

from . import grading, live

TOOLS = {"tools": ["Read"], "allowed": ["Read"]}
SETTINGS = "TIMEOUT = 30\nRETRIES = 4\nREGION = 'eu-west'\n"
PROMPT = ("Answer three questions about settings.py, one at a time. Before each answer use the Read tool on "
          "settings.py (do not rely on memory of earlier reads). Q1: value of TIMEOUT. Q2: value of RETRIES. "
          "Q3: value of REGION. Finish with one line exactly: TIMEOUT=<n> RETRIES=<n> REGION=<s>")
EXPECTED = "TIMEOUT=30 RETRIES=4 REGION=eu-west"
NATURAL = {
    "files": {
        "rates.py": "TAX = 0.2\nSHIPPING = 5\nFREE_SHIPPING_OVER = 50\n",
        "pricing.py": "from rates import TAX\n\n\ndef gross(net):\n    return net * (1 + TAX)\n",
        "cart.py": "from pricing import gross\nfrom rates import SHIPPING, FREE_SHIPPING_OVER\n\n\n"
                   "def total(items):\n    net = sum(items)\n    ship = 0 if net > FREE_SHIPPING_OVER else SHIPPING\n"
                   "    return round(gross(net) + ship, 2)\n",
        "check.py": "from cart import total\nassert total([10, 20]) == 41.0, total([10, 20])\n"
                    "assert total([50]) == 60.0, total([50])\nassert total([60, 20]) == 96.0, total([60, 20])\n"
                    "print('ok')\n",
    },
    "prompt": "check.py describes an incorrect cart total. Fix cart.py so all three checks pass. "
              "Do not edit check.py.",
    "tools": {"tools": ["Read", "Edit"], "allowed": ["Read", "Edit"]},
}


def accept(reply: str) -> bool:
    lines = [l.strip() for l in reply.splitlines() if l.strip()]
    return bool(lines) and re.sub(r"[`'\"]", "", lines[-1]) == EXPECTED


def accept_workspace(d: Path, *, trusted_fixture=False, isolation=None) -> bool:
    files = NATURAL["files"]
    return grading.check(d, files={k: v for k, v in files.items() if k != "check.py"},
                         editable=("cart.py",), fixtures={"check.py": files["check.py"]},
                         function=("cart", "total"),
                         cases=[(([10, 20],), 41.0), (([50],), 60.0), (([60, 20],), 96.0)],
                         runtime=(".last7",), trusted_fixture=trusted_fixture, isolation=isolation)


def prepare(out: Path, scenario: str = "forced", first: str = "N"):
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    for arm in ("N", "L"):
        (out / arm).mkdir()
        files = NATURAL["files"] if scenario == "natural" else {"settings.py": SETTINGS}
        for name, body in files.items():
            (out / arm / name).write_text(body, encoding="utf-8")
    plan = {**live.LIMITS, "max_turns": 8 if scenario == "forced" else 12, "budget_usd": 0.20 if scenario == "forced" else 0.30,
            "timeout": 180, "scenario": scenario, "prompt": NATURAL["prompt"] if scenario == "natural" else PROMPT,
            "arms": {"N": "no hooks", "L": "guard --optimize"}}
    live.prepare(out, plan, ["N", "L"] if first == "N" else ["L", "N"],
                 NATURAL["tools"] if scenario == "natural" else TOOLS)


def run_arm(suite: Path, arm: str) -> int:
    try:
        plan = json.loads((suite / "plan.json").read_text())
        natural = plan.get("scenario") == "natural"
        m = live.attempt(suite, arm, plan, NATURAL["tools"] if natural else TOOLS, plan["prompt"],
                         lambda work, reply, iso: accept_workspace(work, isolation=iso) if natural else
                         (accept(reply) and grading.workspace_file(work / "settings.py").decode().splitlines()
                          == SETTINGS.splitlines()), guard=arm == "L", needs_grader=natural)
    except (live.Mismatch, OSError, ValueError, subprocess.SubprocessError) as e:
        print(f"PROTOCOL MISMATCH, stopping: {e}", file=sys.stderr)
        return 3
    if m["status"] != "validated":
        return 3
    return 0 if m["accepted"] else 1


def report(suite: Path) -> dict:
    got = {a: json.loads(p.read_text()) for a in ("N", "L") if (p := suite / f"result-{a}.json").exists()}
    out = {"scenario": json.loads((suite / "plan.json").read_text()).get("scenario", "forced"),
           "results": got, "claim": "none: one pair cannot support a savings claim"}
    if len(got) == 2 and all("tokens" in result for result in got.values()):
        n, l = got["N"], got["L"]
        out["delta_L_minus_N"] = {"repeated_operations": live.delta(n["repeated_operations"], l["repeated_operations"]),
                                  "tool_calls": live.delta(n["tool_calls"], l["tool_calls"]),
                                  "est_cost_usd": live.delta(n["est_cost_usd"], l["est_cost_usd"]),
                                  "wall_seconds": live.delta(n["wall_seconds"], l["wall_seconds"]),
                                  "advisories_in_L": l["advisories"],
                                  "both_accepted": bool(n.get("accepted") and l.get("accepted"))}
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    s = ap.add_subparsers(dest="cmd", required=True)
    p = s.add_parser("prepare")
    p.add_argument("out", type=Path)
    p.add_argument("--scenario", choices=["forced", "natural"], default="forced")
    p.add_argument("--first", choices=["N", "L"], default="N")
    r = s.add_parser("run")
    r.add_argument("suite", type=Path)
    r.add_argument("arm", choices=["N", "L"])
    r.add_argument("--execute-subscription", action="store_true", help="authorize ONE live session")
    s.add_parser("report").add_argument("suite", type=Path)
    a = ap.parse_args(argv)
    if a.cmd == "prepare":
        prepare(a.out, a.scenario, a.first)
        print(a.out)
        return 0
    if a.cmd == "run":
        if not a.execute_subscription:
            print("refusing: live session needs --execute-subscription", file=sys.stderr)
            return 2
        return run_arm(a.suite, a.arm)
    print(json.dumps(report(a.suite), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

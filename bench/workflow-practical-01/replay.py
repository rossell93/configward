"""Reproduce a synthetic dependency/reopen exercise through the installed CLI."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def replay(root):
    root = Path(root)
    invocation_count = 0

    def cli(*args, expected=0, evidence=None):
        nonlocal invocation_count
        invocation_count += 1
        result = subprocess.run(
            [sys.executable, "-I", "-m", "configward_workflow", *map(str, args)],
            input=evidence, text=True, capture_output=True, cwd=root,
            timeout=15, check=False,
        )
        require(result.returncode == expected,
                f"{args[0]} returned {result.returncode}, expected {expected}")
        return result.stdout

    def report(path, expected=0, gate=False):
        args = ["status", path, "--json"]
        if gate:
            args.append("--require-complete")
        return json.loads(cli(*args, expected=expected))

    def task(task_id, title, depends_on, criterion):
        return dict(id=task_id, title=title, profile="standard",
                    depends_on=depends_on, acceptance=[criterion])

    plan = json.loads(cli("init", "--title", "Synthetic quote",
                          "--task-id", "source", "--profile", "standard",
                          "--accept", "Approved unit price is 12 EUR"))
    plan["tasks"] = [
        task("source", "Confirm unit price", [], "Unit price is 12 EUR"),
        task("quote", "Calculate quote", ["source"], "4 units cost 48 EUR"),
        task("delivery", "Check pickup note", [], "Pickup only"),
        task("review", "Review quote", ["quote"], "Total 48 EUR"),
    ]
    snapshots = {}
    current = root / "plan-00.json"
    current.write_text(json.dumps(plan), encoding="utf-8")
    snapshots[current] = current.read_bytes()
    initial = report(current)
    require(initial["summary"]["ready"] == 2 and
            initial["summary"]["blocked"] == 2, "Unexpected initial states")
    cli("record", current, "quote", "plan", "--stdin",
        evidence="Premature dependency attempt", expected=2)

    phases = ("plan", "implement", "check", "review", "verify")
    records = 0

    def record(task_id, phase, note):
        nonlocal current, records
        records += 1
        next_path = root / f"plan-{records:02}.json"
        text = cli("record", current, task_id, phase, "--stdin", evidence=note)
        next_path.write_text(text, encoding="utf-8")
        snapshots[next_path] = next_path.read_bytes()
        current = next_path

    def complete(task_id, notes):
        for phase, note in zip(phases, notes, strict=True):
            record(task_id, phase, note)

    price_path = root / "price.json"
    quote_path = root / "quote.json"
    pickup_path = root / "pickup.txt"
    # Real external checks on synthetic fixtures, then explicitly attest observations.
    price_path.write_text('{"eur":12}', encoding="utf-8")
    price = json.loads(price_path.read_text(encoding="utf-8"))["eur"]
    require(price == 12, "Synthetic price mismatch")
    complete("source", ["Reviewed criterion", "Created synthetic price input",
                        "Read fixture and checked 12 EUR", "Reviewed numeric value",
                        "Confirmed selected synthetic source"])
    quote_path.write_text(json.dumps({"qty": 4, "total": 4 * price}), encoding="utf-8")
    require(json.loads(quote_path.read_text(encoding="utf-8")) ==
            {"qty": 4, "total": 48}, "Quote mismatch")
    complete("quote", ["Reviewed source dependency", "Calculated quote",
                       "Verified quantity 4 and total 48", "Reviewed multiplication",
                       "Confirmed output matches fixture"])
    pickup_path.write_text("Pickup only\n", encoding="utf-8")
    require(pickup_path.read_text(encoding="utf-8") == "Pickup only\n",
            "Pickup note mismatch")
    complete("delivery", ["Reviewed independent notice", "Wrote pickup note",
                          "Verified exact note", "Reviewed no delivery pricing",
                          "Confirmed pickup only"])
    require(json.loads(quote_path.read_text(encoding="utf-8"))["total"] == 48,
            "Review total mismatch")
    complete("review", ["Reviewed quote scope", "Read quote fields",
                        "Checked total 48", "Reviewed synthetic data only",
                        "Confirmed selected total"])
    finished = report(current, gate=True)
    require(finished["recorded_complete"] and records == 20 and
            finished["summary"]["recorded_phases"] == 20, "Incomplete recorded evidence")

    price_path.write_text('{"eur":15}', encoding="utf-8")
    require(json.loads(price_path.read_text(encoding="utf-8"))["eur"] * 4 == 60,
            "Changed source mismatch")
    # Workflow does not inspect sources; the explicit reopen is required.
    require(report(current, gate=True)["recorded_complete"],
            "Unexpected implicit invalidation")
    reopened_path = root / "reopened.json"
    reopened_path.write_text(cli("reopen", current, "source", "--discard-evidence"),
                             encoding="utf-8")
    reopened = report(reopened_path, expected=1, gate=True)
    states = {item["task"]: item["state"] for item in reopened["tasks"]}
    require(states == {"source": "ready", "quote": "blocked",
                       "delivery": "recorded-complete", "review": "blocked"},
            "Reopen did not preserve the independent task")
    require(reopened["summary"]["recorded_phases"] == 5 and
            not reopened["recorded_complete"], "Invalid reopened evidence count")
    require(all(path.read_bytes() == original for path, original in snapshots.items()),
            "An original plan snapshot changed")
    return {
        "version": finished["version"], "initial": initial["summary"],
        "premature_record_exit": 2, "completed": finished["summary"],
        "record_commands": records, "cli_invocations": invocation_count,
        "stale_until_explicit_reopen": True, "reopen_gate_exit": 1,
        "reopened": reopened["summary"], "reopened_states": states,
        "plan_snapshots_unchanged": len(snapshots),
        "scope": "synthetic, user-attested evidence; not independent verification",
    }


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="configward-workflow-pilot-") as directory:
        print(json.dumps(replay(directory), indent=2))

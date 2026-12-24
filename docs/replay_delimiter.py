"""Reproduce the Global-MMLU delimiter check. See replay-delimiter.md."""
import hashlib
from importlib.metadata import version
from importlib.resources import files
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import yaml
from lm_eval import simple_evaluate
from lm_eval.loggers.evaluation_tracker import EvaluationTracker


EN = "86e985fb70b49130d751c7c5b255767348a8590793dc794ff0f34f1b8bd2d16f"
CLI = Path(__file__).resolve().parents[1] / "tools" / "compare_arguments.py"


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def samples(path, delimiter):
    template = files("lm_eval").joinpath("tasks/global_mmlu/full/en/_en_template_yaml")
    cfg = yaml.safe_load(template.read_text(encoding="utf-8"))
    for key in ("dataset_name", "fewshot_split", "fewshot_config"):
        cfg.pop(key)
    cfg.update(task="probe_en", dataset_path="parquet", target_delimiter=delimiter,
               dataset_kwargs={"data_files": {"test": str(path.resolve())}})
    run = simple_evaluate(model="dummy", tasks=[cfg], num_fewshot=0,
                          bootstrap_iters=0, log_samples=True)
    rows = run["samples"]["probe_en"]
    index = {row["doc"]["sample_id"]: row for row in rows}
    require(len(index) == len(rows) == 285, "Expected 285 unique sample IDs")
    return index


def compare(left, right, expected_code, changes):
    run = subprocess.run([sys.executable, "-I", "-B", str(CLI), str(left), str(right)],
                         capture_output=True, text=True)
    require(run.returncode == expected_code, "Unexpected comparator exit code")
    report = json.loads(run.stdout)
    require(report["matched"] == 285 and report["counts"] == changes,
            "Unexpected comparator counts")
    print(right.name, report["status"], report["counts"])


def main(path):
    require(version("lm-eval") == "0.4.13", "Use lm-eval 0.4.13")
    require(hashlib.sha256(path.read_bytes()).hexdigest() == EN,
            "Expected the pinned English dev split")
    base, changed = samples(path, " "), samples(path, "")
    require(base.keys() == changed.keys(), "Sample IDs changed")
    spaces = 0
    for key, before in base.items():
        after = changed[key]
        for field in ("doc_hash", "target_hash", "prompt_hash"):
            require(before[field] == after[field], f"{field} changed")
        a, b = before["arguments"], after["arguments"]
        require(len(a) == len(b) == 4, "Expected four choices")
        for (ctx, choice), (ctx2, choice2) in zip(a, b):
            require(ctx == ctx2 and choice == " " + choice2, "Unexpected input delta")
            spaces += 1
    print("Equal prompt hashes", len(base), "changed continuations", spaces)
    with TemporaryDirectory() as tmp:
        # Use the release's sample writer. It mutates the rows during serialization.
        writer = EvaluationTracker(output_path=tmp)
        writer.date_id = "probe"
        writer.general_config_tracker.model_name_sanitized = "dummy"
        output = Path(tmp) / "dummy"
        for label, rows in (("base", base), ("changed", changed)):
            writer.save_results_samples(label, list(rows.values()))
        left = output / "samples_base_probe.jsonl"
        reversed_file = output / "reversed.jsonl"
        reversed_file.write_bytes(b"".join(reversed(left.read_bytes().splitlines(True))))
        compare(left, reversed_file, 0, {})
        compare(left, output / "samples_changed_probe.jsonl", 1, {"arguments_mismatch": 285})


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python docs/replay_delimiter.py en.parquet")
    main(Path(sys.argv[1]))

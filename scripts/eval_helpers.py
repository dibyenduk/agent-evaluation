"""
Shared helpers for evaluation scripts.
Handles eval definition reuse (create once, run many times) and result polling.
"""

import json
import os
import time

EVAL_CONFIG_PATH = os.path.join(os.path.dirname(__file__), "..", "evaluation_results", "eval_config.json")


def load_eval_config() -> dict:
    """Load saved eval IDs from config file."""
    if os.path.exists(EVAL_CONFIG_PATH):
        with open(EVAL_CONFIG_PATH) as f:
            return json.load(f)
    return {}


def save_eval_config(config: dict):
    """Persist eval IDs to config file."""
    os.makedirs(os.path.dirname(EVAL_CONFIG_PATH), exist_ok=True)
    with open(EVAL_CONFIG_PATH, "w") as f:
        json.dump(config, f, indent=2)


def find_or_create_eval(client, eval_key: str, eval_name: str, data_source_config, testing_criteria, force_create=False):
    """
    Find an existing eval by stored ID, or create a new one.
    Returns the eval object.
    """
    config = load_eval_config()

    if not force_create and eval_key in config:
        eval_id = config[eval_key]
        try:
            eval_obj = client.evals.retrieve(eval_id=eval_id)
            print(f"   ♻️  Reusing existing eval: {eval_obj.id} ({eval_obj.name})")
            return eval_obj
        except Exception:
            print(f"   ⚠️  Saved eval {eval_id} not found, creating new one...")

    eval_obj = client.evals.create(
        name=eval_name,
        data_source_config=data_source_config,
        testing_criteria=testing_criteria,
    )
    print(f"   ✅ Created eval: {eval_obj.id}")

    config[eval_key] = eval_obj.id
    save_eval_config(config)
    return eval_obj


def run_eval_and_poll(client, eval_id: str, run_name: str, uploaded_file_id: str, poll_interval=10):
    """Create an eval run, poll until complete, and return the run object."""
    from openai.types.evals.create_eval_jsonl_run_data_source_param import (
        CreateEvalJSONLRunDataSourceParam,
        SourceFileID,
    )

    run = client.evals.runs.create(
        eval_id=eval_id,
        name=run_name,
        data_source=CreateEvalJSONLRunDataSourceParam(
            type="jsonl",
            source=SourceFileID(type="file_id", id=uploaded_file_id),
        ),
    )
    print(f"   Run started: {run.id}")

    print("\n⏳ Waiting for evaluation to complete...")
    while run.status in ("queued", "in_progress"):
        time.sleep(poll_interval)
        run = client.evals.runs.retrieve(eval_id=eval_id, run_id=run.id)
        print(f"   Status: {run.status}")

    return run


def print_run_results(run, label="EVALUATION"):
    """Print evaluation run results in a consistent format."""
    if run.status == "completed":
        print(f"\n✅ {label} COMPLETED!")
        print(f"   📊 Results URL: {run.report_url}")
        print("\n   Per-evaluator summary:")
        if hasattr(run, "per_testing_criteria_results") and run.per_testing_criteria_results:
            for result in run.per_testing_criteria_results:
                name = getattr(result, "name", None) or getattr(result, "testing_criteria", "unknown")
                passed = getattr(result, "passed", "N/A")
                failed = getattr(result, "failed", "N/A")
                print(f"     • {name}: {passed} passed, {failed} failed")
    else:
        print(f"\n❌ {label} FAILED with status: {run.status}")
        if hasattr(run, "error"):
            print(f"   Error: {run.error}")

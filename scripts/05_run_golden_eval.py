"""
Script 05: Run Golden Dataset Evaluation
==========================================
Runs the full evaluation suite (built-in agent evaluators + custom) against
the golden dataset which includes tool_definitions and expected_actions.

First run creates the eval definition; subsequent runs reuse it.
Use --create to force creating a new eval definition.

Usage:
  python scripts/05_run_golden_eval.py           # reuse existing eval
  python scripts/05_run_golden_eval.py --create   # force new eval definition
"""

import argparse
import os
from dotenv import load_dotenv
from azure.identity import DefaultAzureCredential
from azure.ai.projects import AIProjectClient
from openai.types.eval_create_params import DataSourceConfigCustom
from eval_helpers import find_or_create_eval, run_eval_and_poll, print_run_results

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"), override=True)

parser = argparse.ArgumentParser()
parser.add_argument("--create", action="store_true", help="Force create a new eval definition")
args = parser.parse_args()

endpoint = os.environ["AZURE_AI_PROJECT_ENDPOINT"]
model_deployment = os.environ["AZURE_AI_MODEL_DEPLOYMENT_NAME"]

credential = DefaultAzureCredential()
project_client = AIProjectClient(endpoint=endpoint, credential=credential)
client = project_client.get_openai_client()

# --- Upload Golden Dataset ---
print("📤 Uploading golden evaluation dataset...")
data_path = os.path.join(os.path.dirname(__file__), "..", "evaluation_results", "golden_eval.jsonl")

if not os.path.exists(data_path):
    print("❌ No evaluation data found. Run 02_generate_responses.py --dataset golden first.")
    raise SystemExit(1)

with open(data_path, "rb") as f:
    uploaded_file = client.files.create(file=f, purpose="evals")
print(f"   File uploaded: {uploaded_file.id}")

# --- Define Schema (golden dataset has richer fields) ---
data_source_config = DataSourceConfigCustom(
    type="custom",
    item_schema={
        "type": "object",
        "properties": {
            "query": {"type": "array"},
            "response": {"type": "array"},
            "response_text": {"type": "string"},
            "ground_truth": {"type": "string"},
            "tool_definitions": {"type": "array"},
            "expected_actions": {"type": "array"},
        },
        "required": ["query", "response", "response_text"],
    },
)

# --- Define Full Evaluator Suite ---
testing_criteria = [
    {
        "type": "azure_ai_evaluator",
        "name": "task_adherence",
        "evaluator_name": "builtin.task_adherence",
        "initialization_parameters": {"deployment_name": model_deployment},
        "data_mapping": {
            "query": "{{item.query}}",
            "response": "{{item.response_text}}",
        },
    },
    {
        "type": "azure_ai_evaluator",
        "name": "intent_resolution",
        "evaluator_name": "builtin.intent_resolution",
        "initialization_parameters": {"deployment_name": model_deployment},
        "data_mapping": {
            "query": "{{item.query}}",
            "response": "{{item.response_text}}",
        },
    },
    {
        "type": "azure_ai_evaluator",
        "name": "tool_call_accuracy",
        "evaluator_name": "builtin.tool_call_accuracy",
        "initialization_parameters": {"deployment_name": model_deployment},
        "data_mapping": {
            "query": "{{item.query}}",
            "response": "{{item.response}}",
            "tool_definitions": "{{item.tool_definitions}}",
        },
    },
    {
        "type": "azure_ai_evaluator",
        "name": "tool_selection",
        "evaluator_name": "builtin.tool_selection",
        "initialization_parameters": {"deployment_name": model_deployment},
        "data_mapping": {
            "query": "{{item.query}}",
            "response": "{{item.response}}",
            "tool_definitions": "{{item.tool_definitions}}",
        },
    },
    {
        "type": "azure_ai_evaluator",
        "name": "tool_input_accuracy",
        "evaluator_name": "builtin.tool_input_accuracy",
        "initialization_parameters": {"deployment_name": model_deployment},
        "data_mapping": {
            "query": "{{item.query}}",
            "response": "{{item.response}}",
            "tool_definitions": "{{item.tool_definitions}}",
        },
    },
    {
        "type": "azure_ai_evaluator",
        "name": "tool_output_utilization",
        "evaluator_name": "builtin.tool_output_utilization",
        "initialization_parameters": {"deployment_name": model_deployment},
        "data_mapping": {
            "query": "{{item.query}}",
            "response": "{{item.response}}",
            "tool_definitions": "{{item.tool_definitions}}",
        },
    },
    {
        "type": "azure_ai_evaluator",
        "name": "tool_call_success",
        "evaluator_name": "builtin.tool_call_success",
        "initialization_parameters": {"deployment_name": model_deployment},
        "data_mapping": {
            "response": "{{item.response}}",
        },
    },
    {
        "type": "azure_ai_evaluator",
        "name": "task_navigation_efficiency",
        "evaluator_name": "builtin.task_navigation_efficiency",
        "initialization_parameters": {"matching_mode": "in_order_match"},
        "data_mapping": {
            "actions": "{{item.response}}",
            "expected_actions": "{{item.expected_actions}}",
        },
    },
    # Custom evaluators
    {
        "type": "azure_ai_evaluator",
        "name": "response_length_scorer",
        "evaluator_name": "response_length_scorer",
        "initialization_parameters": {
            "deployment_name": model_deployment,
            "pass_threshold": 0.5,
        },
        "data_mapping": {
            "response_text": "{{item.response_text}}",
        },
    },
    {
        "type": "azure_ai_evaluator",
        "name": "helpfulness_evaluator",
        "evaluator_name": "helpfulness_evaluator",
        "initialization_parameters": {
            "deployment_name": model_deployment,
            "threshold": 3,
        },
        "data_mapping": {
            "query": "{{item.response_text}}",
            "response": "{{item.response_text}}",
        },
    },
]

# --- Find or Create Evaluation ---
print("\n🧪 Setting up golden evaluation...")
eval_object = find_or_create_eval(
    client, "golden_full", "golden-dataset-full-evaluation",
    data_source_config, testing_criteria, force_create=args.create,
)

# --- Run Evaluation ---
print("\n🚀 Starting evaluation run against golden dataset...")
run = run_eval_and_poll(client, eval_object.id, "golden-eval-run", uploaded_file.id, poll_interval=15)

print_run_results(run, "GOLDEN EVALUATION")

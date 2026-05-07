"""
Script 03: Run Built-in Evaluators
===================================
Runs built-in evaluators (coherence, relevance, task_adherence,
intent_resolution, f1_score) against the basic evaluation dataset.

First run creates the eval definition; subsequent runs reuse it.
Use --create to force creating a new eval definition.

Usage:
  python scripts/03_run_builtin_eval.py           # reuse existing eval
  python scripts/03_run_builtin_eval.py --create   # force new eval definition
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

# --- Upload Dataset ---
print("📤 Uploading basic evaluation dataset...")
data_path = os.path.join(os.path.dirname(__file__), "..", "evaluation_results", "basic_eval.jsonl")

if not os.path.exists(data_path):
    print("❌ No evaluation data found. Run 02_generate_responses.py first.")
    raise SystemExit(1)

with open(data_path, "rb") as f:
    uploaded_file = client.files.create(file=f, purpose="evals")
print(f"   File uploaded: {uploaded_file.id}")

# --- Define Data Schema ---
data_source_config = DataSourceConfigCustom(
    type="custom",
    item_schema={
        "type": "object",
        "properties": {
            "query": {"type": "array"},
            "response": {"type": "array"},
            "response_text": {"type": "string"},
            "ground_truth": {"type": "string"},
            "tools_called": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["query", "response"],
    },
)

# --- Define Built-in Evaluators ---
testing_criteria = [
    {
        "type": "azure_ai_evaluator",
        "name": "coherence",
        "evaluator_name": "builtin.coherence",
        "initialization_parameters": {"deployment_name": model_deployment},
        "data_mapping": {
            "query": "{{item.query}}",
            "response": "{{item.response_text}}",
        },
    },
    {
        "type": "azure_ai_evaluator",
        "name": "relevance",
        "evaluator_name": "builtin.relevance",
        "initialization_parameters": {"deployment_name": model_deployment},
        "data_mapping": {
            "query": "{{item.query}}",
            "response": "{{item.response_text}}",
        },
    },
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
        "name": "f1_score",
        "evaluator_name": "builtin.f1_score",
        "data_mapping": {
            "response": "{{item.response_text}}",
            "ground_truth": "{{item.ground_truth}}",
        },
    },
]

# --- Find or Create Evaluation ---
print("\n🧪 Setting up evaluation...")
eval_object = find_or_create_eval(
    client, "builtin_basic", "builtin-evaluators-basic-dataset",
    data_source_config, testing_criteria, force_create=args.create,
)

# --- Run Evaluation ---
print("\n🚀 Starting evaluation run...")
run = run_eval_and_poll(client, eval_object.id, "builtin-eval-run", uploaded_file.id)

print_run_results(run, "BUILT-IN EVALUATION")

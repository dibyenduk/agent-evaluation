"""
Script 04: Run Custom Evaluators
=================================
Creates custom evaluator definitions (if needed) and runs them:
  1. response_length_scorer (code-based) - checks response is within acceptable length
  2. helpfulness_evaluator (prompt-based) - LLM judges if response is helpful/actionable

First run creates the eval definition; subsequent runs reuse it.
Use --create to force creating a new eval definition.

Usage:
  python scripts/04_run_custom_eval.py           # reuse existing eval
  python scripts/04_run_custom_eval.py --create   # force new eval definition
"""

import argparse
import os
import time
from dotenv import load_dotenv
from azure.identity import DefaultAzureCredential
from azure.ai.projects import AIProjectClient
from azure.ai.projects.models import (
    CodeBasedEvaluatorDefinition,
    PromptBasedEvaluatorDefinition,
    EvaluatorMetric,
    EvaluatorCategory,
    EvaluatorDefinitionType,
)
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

# =============================================================================
# STEP 1: Create Code-Based Custom Evaluator
# =============================================================================
print("📝 Creating code-based evaluator: response_length_scorer...")

code_evaluator = project_client.beta.evaluators.create_version(
    name="response_length_scorer",
    evaluator_version={
        "name": "response_length_scorer",
        "categories": [EvaluatorCategory.QUALITY],
        "display_name": "Response Length Scorer",
        "description": "Scores responses based on length, preferring 20-800 characters",
        "definition": {
            "type": EvaluatorDefinitionType.CODE,
            "code_text": (
                'def grade(sample: dict, item: dict) -> float:\n'
                '    """Score based on response length (prefer 20-800 chars)."""\n'
                '    response = item.get("response_text", "")\n'
                '    if not response:\n'
                '        return 0.0\n'
                '    length = len(response)\n'
                '    if length < 20:\n'
                '        return 0.0\n'
                '    elif length <= 800:\n'
                '        return 1.0\n'
                '    elif length <= 1500:\n'
                '        return round(1.0 - ((length - 800) / 700.0), 2)\n'
                '    return 0.0\n'
            ),
            "init_parameters": {
                "type": "object",
                "properties": {
                    "deployment_name": {"type": "string"},
                    "pass_threshold": {"type": "number"},
                },
                "required": ["deployment_name", "pass_threshold"],
            },
            "metrics": {
                "result": {
                    "type": "continuous",
                    "desirable_direction": "increase",
                    "min_value": 0.0,
                    "max_value": 1.0,
                }
            },
            "data_schema": {
                "type": "object",
                "properties": {
                    "response_text": {"type": "string"},
                },
                "required": ["response_text"],
            },
        },
    },
)
print(f"   ✅ Created: {code_evaluator.name} v{code_evaluator.version}")

# =============================================================================
# STEP 2: Create Prompt-Based Custom Evaluator
# =============================================================================
print("\n📝 Creating prompt-based evaluator: helpfulness_evaluator...")

helpfulness_prompt = """You are evaluating the helpfulness of a travel assistant's response.

Given a user query and the assistant's response, rate the helpfulness on a scale of 1-5:
1 = Not helpful at all (irrelevant, wrong, or missing information)
2 = Slightly helpful (partially addresses the query but major gaps)
3 = Moderately helpful (addresses the query but could be more complete)
4 = Very helpful (addresses the query well with useful details)
5 = Extremely helpful (comprehensive, actionable, proactive suggestions)

User Query: {{query}}
Assistant Response: {{response}}

Provide your rating as a JSON object:
{"result": <score>, "reason": "<brief explanation>"}
"""

prompt_evaluator = project_client.beta.evaluators.create_version(
    name="helpfulness_evaluator",
    evaluator_version={
        "name": "helpfulness_evaluator",
        "categories": [EvaluatorCategory.QUALITY],
        "display_name": "Helpfulness Evaluator",
        "description": "Evaluates how helpful and actionable the response is for a travel query",
        "definition": {
            "type": EvaluatorDefinitionType.PROMPT,
            "prompt_text": helpfulness_prompt,
            "init_parameters": {
                "type": "object",
                "properties": {
                    "deployment_name": {"type": "string"},
                    "threshold": {"type": "number"},
                },
                "required": ["deployment_name", "threshold"],
            },
            "data_schema": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "response": {"type": "string"},
                },
                "required": ["query", "response"],
            },
            "metrics": {
                "custom_prompt": {
                    "type": "ordinal",
                    "desirable_direction": "increase",
                    "min_value": 1,
                    "max_value": 5,
                }
            },
        },
    },
)
print(f"   ✅ Created: {prompt_evaluator.name} v{prompt_evaluator.version}")

# =============================================================================
# STEP 3: Run Evaluation with Custom Evaluators
# =============================================================================
print("\n📤 Uploading dataset...")
data_path = os.path.join(os.path.dirname(__file__), "..", "evaluation_results", "basic_eval.jsonl")

with open(data_path, "rb") as f:
    uploaded_file = client.files.create(file=f, purpose="evals")

data_source_config = DataSourceConfigCustom(
    type="custom",
    item_schema={
        "type": "object",
        "properties": {
            "query": {"type": "array"},
            "response": {"type": "array"},
            "response_text": {"type": "string"},
            "ground_truth": {"type": "string"},
        },
        "required": ["query", "response_text"],
    },
)

testing_criteria = [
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

print("\n🧪 Setting up evaluation...")
eval_object = find_or_create_eval(
    client, "custom_basic", "custom-evaluators-basic-dataset",
    data_source_config, testing_criteria, force_create=args.create,
)

print("\n🚀 Starting evaluation run...")
run = run_eval_and_poll(client, eval_object.id, "custom-eval-run", uploaded_file.id)

if run.status == "completed":
    print_run_results(run, "CUSTOM EVALUATION")

    # Show per-item sample results
    print("\n🔍 Sample output items (first 3):")
    output_items = client.evals.runs.output_items.list(eval_id=eval_object.id, run_id=run.id)
    for i, item in enumerate(output_items):
        if i >= 3:
            break
        print(f"\n   Item {i+1}:")
        if hasattr(item, "results"):
            for r in item.results:
                print(f"     {getattr(r, 'name', '?')}: score={getattr(r, 'score', '?')}, "
                      f"passed={getattr(r, 'passed', '?')}")
else:
    print_run_results(run, "CUSTOM EVALUATION")

"""
Script 02b: Generate Agent Responses for Evaluation
====================================================
Sends queries from input datasets to the live Foundry agent, captures real
responses (including tool call traces), and outputs evaluation-ready JSONL files.

Usage:
  python scripts/02_generate_responses.py [--dataset basic|golden|both]
"""

import argparse
import json
import os
import sys
import time

from dotenv import load_dotenv
from azure.identity import DefaultAzureCredential
from azure.ai.projects import AIProjectClient

sys.path.insert(0, os.path.dirname(__file__))
from create_agent_tools import tool_functions, TOOLS_RESPONSES_FORMAT, SYSTEM_PROMPT

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"), override=True)

endpoint = os.environ["AZURE_AI_PROJECT_ENDPOINT"]
agent_name = os.environ.get("AGENT_NAME", "travel-assistant")
agent_version = os.environ.get("AGENT_VERSION", "1")

credential = DefaultAzureCredential()
project_client = AIProjectClient(endpoint=endpoint, credential=credential, allow_preview=True)
client = project_client.get_openai_client(agent_name=agent_name)


def run_agent_query(query: str) -> dict:
    """Run a single query and capture the full conversation trace."""
    response = client.responses.create(input=query)

    conversation_trace = []
    tools_called = []

    # Multi-turn tool-calling loop
    max_iterations = 10
    for _ in range(max_iterations):
        function_calls = [
            item for item in response.output
            if item.type == "function_call"
        ]

        if not function_calls:
            break

        # Execute each tool call locally and record it
        tool_outputs = []
        # Collect all tool calls for this turn into one assistant message
        assistant_tool_calls = []
        tool_results = []
        for call in function_calls:
            fn = tool_functions.get(call.name)
            if fn:
                try:
                    args = json.loads(call.arguments)
                    result = fn(**args)
                except Exception as e:
                    result = f"Error executing {call.name}: {e}"
            else:
                result = f"Unknown tool: {call.name}"
                args = {}

            tools_called.append(call.name)
            assistant_tool_calls.append({
                "id": call.call_id,
                "type": "function",
                "function": {"name": call.name, "arguments": json.dumps(args)},
            })
            tool_results.append({
                "role": "tool",
                "tool_call_id": call.call_id,
                "content": result,
            })

            tool_outputs.append({
                "type": "function_call_output",
                "call_id": call.call_id,
                "output": result,
            })

        # Record in standard OpenAI message format
        conversation_trace.append({
            "role": "assistant",
            "content": "",
            "tool_calls": assistant_tool_calls,
        })
        conversation_trace.extend(tool_results)

        # Send tool outputs back
        response = client.responses.create(
            previous_response_id=response.id,
            input=tool_outputs,
        )

    # Extract final text response
    response_text = ""
    for item in response.output:
        if item.type == "message":
            for content in item.content:
                if content.type == "output_text":
                    response_text += content.text

    if response_text:
        conversation_trace.append({
            "role": "assistant",
            "content": response_text,
        })

    return {
        "response_text": response_text,
        "conversation_trace": conversation_trace,
        "tools_called": tools_called,
    }


def generate_basic_eval(input_path: str, output_path: str):
    """Generate evaluation data for basic dataset (simple query/response format)."""
    print(f"\n📂 Reading: {input_path}")
    with open(input_path, "r") as f:
        items = [json.loads(line) for line in f]

    print(f"   {len(items)} queries to process")
    results = []

    for i, item in enumerate(items, 1):
        query = item["query"]
        print(f"   [{i}/{len(items)}] {query[:60]}...")

        try:
            agent_result = run_agent_query(query)
            # Build a response string that includes tool call evidence
            # This helps evaluators see that data was obtained via tools
            response_with_tools = ""
            for trace_item in agent_result["conversation_trace"]:
                if trace_item.get("role") == "assistant" and "tool_calls" in trace_item:
                    for tc in trace_item["tool_calls"]:
                        fn = tc["function"]
                        response_with_tools += f"[Called tool: {fn['name']}({fn['arguments']})]\n"
                elif trace_item.get("role") == "tool":
                    response_with_tools += f"[Tool result: {trace_item['content']}]\n"
            response_with_tools += "\n" + agent_result["response_text"]

            results.append({
                "query": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": query},
                ],
                "response": agent_result["conversation_trace"],
                "response_text": response_with_tools.strip(),
                "ground_truth": item["ground_truth"],
                "tools_called": agent_result["tools_called"],
            })
        except Exception as e:
            print(f"      ❌ Error: {e}")
            results.append({
                "query": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": query},
                ],
                "response": [],
                "response_text": f"ERROR: {e}",
                "ground_truth": item["ground_truth"],
                "tools_called": [],
            })

        # Small delay to avoid rate limits
        time.sleep(0.5)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w") as f:
        for r in results:
            f.write(json.dumps(r) + "\n")

    print(f"   ✅ Saved {len(results)} results to {output_path}")
    return results


def generate_golden_eval(input_path: str, output_path: str):
    """Generate evaluation data for golden dataset (conversation trace format)."""
    print(f"\n📂 Reading: {input_path}")
    with open(input_path, "r") as f:
        items = [json.loads(line) for line in f]

    print(f"   {len(items)} queries to process")
    results = []

    # Tool definitions in the format evaluators expect
    tool_definitions = TOOLS_RESPONSES_FORMAT

    for i, item in enumerate(items, 1):
        query = item["query"]
        print(f"   [{i}/{len(items)}] {query[:60]}...")

        try:
            agent_result = run_agent_query(query)

            # Build conversation in message format for tool evaluators
            query_messages = [
                {"role": "user", "content": query}
            ]

            # Build response_text with tool call evidence (for custom evaluators)
            response_with_tools = ""
            for trace_item in agent_result["conversation_trace"]:
                if trace_item.get("role") == "assistant" and "tool_calls" in trace_item:
                    for tc in trace_item["tool_calls"]:
                        fn = tc["function"]
                        response_with_tools += f"[Called tool: {fn['name']}({fn['arguments']})]\n"
                elif trace_item.get("role") == "tool":
                    response_with_tools += f"[Tool result: {trace_item['content']}]\n"
            response_with_tools += "\n" + agent_result["response_text"]

            results.append({
                "query": query_messages,
                "response": agent_result["conversation_trace"],
                "response_text": response_with_tools.strip(),
                "ground_truth": item["ground_truth"],
                "tool_definitions": tool_definitions,
                "expected_actions": item.get("expected_tools", []),
                "tools_called": agent_result["tools_called"],
            })
        except Exception as e:
            print(f"      ❌ Error: {e}")
            results.append({
                "query": [{"role": "user", "content": query}],
                "response": [],
                "response_text": f"ERROR: {e}",
                "ground_truth": item["ground_truth"],
                "tool_definitions": tool_definitions,
                "expected_actions": item.get("expected_tools", []),
                "tools_called": [],
            })

        time.sleep(0.5)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w") as f:
        for r in results:
            f.write(json.dumps(r) + "\n")

    print(f"   ✅ Saved {len(results)} results to {output_path}")
    return results


def main():
    parser = argparse.ArgumentParser(description="Generate agent responses for evaluation")
    parser.add_argument("--dataset", choices=["basic", "golden", "both"], default="both",
                        help="Which dataset to generate responses for")
    args = parser.parse_args()

    base_dir = os.path.join(os.path.dirname(__file__), "..")
    data_dir = os.path.join(base_dir, "data")
    output_dir = os.path.join(base_dir, "evaluation_results")

    print(f"🤖 Using Foundry agent: {agent_name} v{agent_version}")
    print(f"🔗 Endpoint: {endpoint}")
    print("=" * 60)

    if args.dataset in ("basic", "both"):
        generate_basic_eval(
            input_path=os.path.join(data_dir, "basic_questions.jsonl"),
            output_path=os.path.join(output_dir, "basic_eval.jsonl"),
        )

    if args.dataset in ("golden", "both"):
        generate_golden_eval(
            input_path=os.path.join(data_dir, "golden_questions.jsonl"),
            output_path=os.path.join(output_dir, "golden_eval.jsonl"),
        )

    print("\n" + "=" * 60)
    print("✅ Response generation complete!")
    print(f"   Output: {output_dir}/")
    print("\n   Next steps:")
    print("   • Run script 03 for built-in evaluation")
    print("   • Run script 05 for golden evaluation")


if __name__ == "__main__":
    main()

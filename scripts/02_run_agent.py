"""
Script 02: Run the Travel Assistant Agent
==========================================
Runs the Foundry agent using the agent-scoped OpenAI client. The agent's model,
instructions, and tool declarations are defined server-side; local tool
implementations are executed client-side in the tool-calling loop.

Usage:
  python scripts/02_run_agent.py
"""

import asyncio
import os
import sys
import json

from dotenv import load_dotenv
from azure.identity import DefaultAzureCredential
from azure.ai.projects import AIProjectClient

sys.path.insert(0, os.path.dirname(__file__))
from create_agent_tools import tool_functions

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"), override=True)

endpoint = os.environ["AZURE_AI_PROJECT_ENDPOINT"]
agent_name = os.environ.get("AZURE_AI_AGENT_NAME", "travel-assistant")
agent_version = os.environ.get("AZURE_AI_AGENT_VERSION", "1")

credential = DefaultAzureCredential()
project_client = AIProjectClient(endpoint=endpoint, credential=credential, allow_preview=True)
client = project_client.get_openai_client(agent_name=agent_name)


def run_agent_query(query: str) -> dict:
    """Run a single query through the Foundry agent with client-side tool execution."""
    response = client.responses.create(input=query)

    # Multi-turn tool-calling loop
    max_iterations = 10
    for _ in range(max_iterations):
        function_calls = [
            item for item in response.output
            if item.type == "function_call"
        ]

        if not function_calls:
            break

        # Execute each tool call locally
        tool_outputs = []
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

            tool_outputs.append({
                "type": "function_call_output",
                "call_id": call.call_id,
                "output": result,
            })

        # Send tool outputs back
        response = client.responses.create(
            previous_response_id=response.id,
            input=tool_outputs,
        )

    # Extract final text
    response_text = ""
    for item in response.output:
        if item.type == "message":
            for content in item.content:
                if content.type == "output_text":
                    response_text += content.text

    return {"query": query, "response": response_text, "response_id": response.id}


def main():
    print(f"Using Foundry agent: {agent_name} v{agent_version}")
    print(f"Endpoint: {endpoint}")
    print("=" * 60)

    test_queries = [
        "What's the weather like in Paris right now?",
        "Find me flights from Seattle to Tokyo on 2025-03-15",
        "Book a hotel in London for March 20-23 for 2 guests",
        "I want to plan a trip to New York next week. What's the weather and can you find flights from Seattle?",
    ]

    results = []
    for i, query in enumerate(test_queries, 1):
        print(f"\n[Query {i}] {query}")
        print("-" * 40)
        result = run_agent_query(query)
        results.append(result)
        preview = result["response"][:200]
        print(f"  Response: {preview}{'...' if len(result['response']) > 200 else ''}")

    # Save results
    output_path = os.path.join(os.path.dirname(__file__), "..", "evaluation_results")
    os.makedirs(output_path, exist_ok=True)
    with open(os.path.join(output_path, "agent_test_run.json"), "w") as f:
        json.dump(results, f, indent=2)

    print(f"\n\n✅ All queries completed. Results saved to evaluation_results/agent_test_run.json")


if __name__ == "__main__":
    main()

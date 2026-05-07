"""
Script 01: Create the Travel Assistant Agent
=============================================
Creates a Foundry V2 agent with three tools: search_flights, get_weather, book_hotel.

Prerequisites:
  1. Copy .env.sample to .env and fill in values
  2. pip install -r requirements.txt
  3. az login

Usage:
  python scripts/01_create_agent.py
"""

import os
import sys
from dotenv import load_dotenv
from azure.identity import DefaultAzureCredential
from azure.ai.projects import AIProjectClient
from azure.ai.projects.models import PromptAgentDefinition

# Import shared tool definitions
sys.path.insert(0, os.path.dirname(__file__))
from create_agent_tools import TOOLS, SYSTEM_PROMPT

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"), override=True)

endpoint = os.environ["AZURE_AI_PROJECT_ENDPOINT"]
model = os.environ["AZURE_AI_MODEL_DEPLOYMENT_NAME"]

credential = DefaultAzureCredential()
project_client = AIProjectClient(endpoint=endpoint, credential=credential)

# --- Create Agent ---

definition = PromptAgentDefinition(
    model=model,
    instructions=SYSTEM_PROMPT,
    tools=TOOLS,
)

agent = project_client.agents.create_version(
    agent_name="travel-assistant",
    definition=definition,
    description="Travel assistant agent for evaluation demo. Helps with flights, weather, and hotels.",
)

print(f"✅ Agent created successfully!")
print(f"   Name: {agent.name}")
print(f"   Version: {agent.version}")
print(f"   Status: {agent.status}")
print(f"   Model: {agent.definition.model}")
print(f"\nNext step: Run 'python scripts/02_run_agent.py' to test the agent.")

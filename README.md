# Foundry V2 Agent Evaluation Demo

End-to-end demonstration of building and evaluating an AI agent using Azure AI Foundry V2 with built-in and custom evaluators.

## Architecture

```
                         ┌─────────────────────────┐
                         │   Azure AI Foundry V2    │
                         │  (Agent Definition +     │
                         │   Model + Tool Schemas)  │
                         └────────┬────────────────┘
                                  │
  Input Datasets                  │ Agent-scoped OpenAI Client
  (queries + ground truth)        │ (no model/tools/instructions sent)
         │                        │
         ▼                        ▼
  ┌──────────────┐    ┌──────────────────────┐
  │ basic_       │───►│ 02_generate_         │──► evaluation_results/basic_eval.jsonl ──► 03_run_builtin_eval.py
  │ questions.   │    │ responses.py         │
  │ jsonl (20)   │    │ (local tool exec)    │
  └──────────────┘    └──────────────────────┘
  ┌──────────────┐    ┌──────────────────────┐
  │ golden_      │───►│ 02_generate_         │──► evaluation_results/golden_eval.jsonl ──► 05_run_golden_eval.py
  │ questions.   │    │ responses.py         │
  │ jsonl (50)   │    │ (local tool exec)    │
  └──────────────┘    └──────────────────────┘
```

**Key design:** Datasets contain only queries and ground truth. Responses are generated
by running the live agent, then evaluated — ensuring evaluations test **real agent behavior**,
not hardcoded text.

## How It Works

The project uses the **agent-scoped OpenAI client** pattern:

1. The Foundry agent is created with tool declarations (schema only) and a model
2. `AIProjectClient.get_openai_client(agent_name=...)` creates a client scoped to the agent
3. API calls send only `input` — model, instructions, and tools are resolved server-side
4. Tool calls come back in the response and are executed **locally** (mock implementations)
5. Tool results are sent back via `previous_response_id` for multi-turn conversations

> **Note:** We do not use the `agent-framework` package due to a [known bug in v1.2.2](#known-issues).

## Prerequisites

- Python 3.11+
- Azure CLI (`az login` completed)
- An Azure AI Foundry project with a deployed model
- **Azure AI User** role on the Foundry project

## Quick Start

```bash
# 1. Clone and setup
git clone <this-repo>
cd agent-evaluation
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # Linux/Mac
pip install -r requirements.txt

# 2. Configure environment
cp .env.sample .env
# Edit .env with your project endpoint and model deployment name

# 3. Login to Azure
az login
```

## Running the Scripts (in order)

### Phase 1: Create and Test the Agent

```bash
# Create the Travel Assistant agent with 3 tools (weather, flights, hotels)
python scripts/01_create_agent.py

# Quick interactive test (4 sample queries)
python scripts/02_run_agent.py
```

### Phase 2: Generate Evaluation Data

Input datasets are in `data/` — they contain only queries and ground truth:
- `basic_questions.jsonl` — 20 items covering weather, flights, hotels, and multi-tool queries
- `golden_questions.jsonl` — 50 items including edge cases, invalid inputs, and multi-tool scenarios

```bash
# Generate real agent responses for both datasets
python scripts/02_generate_responses.py --dataset both

# Or generate for just one:
python scripts/02_generate_responses.py --dataset basic
python scripts/02_generate_responses.py --dataset golden
```

This runs each query through the live agent and saves results to `evaluation_results/`.

### Phase 3: Run Evaluations

Eval scripts use a **create-once, run-many** pattern: the first run creates the eval
definition in Foundry and saves its ID to `evaluation_results/eval_config.json`.
Subsequent runs reuse the same eval definition and only create new runs.

```bash
# Run built-in evaluators (coherence, relevance, task_adherence, intent_resolution, f1)
python scripts/03_run_builtin_eval.py

# Create and run custom evaluators (response_length_scorer, helpfulness_evaluator)
python scripts/04_run_custom_eval.py

# Run full evaluation suite against golden dataset (includes tool evaluators)
python scripts/05_run_golden_eval.py

# Force create a new eval definition (e.g., after changing evaluators):
python scripts/03_run_builtin_eval.py --create
```

### Phase 4: CI/CD Pipeline

The GitHub Actions workflow at `.github/workflows/evaluation.yml` automates the full pipeline:

1. **Generate responses** — Runs the agent against both datasets to produce fresh evaluation data
2. **Run evaluations** — Executes the selected evaluation scripts against the generated data

#### Triggers
- **On push to `main`**: Regenerates responses + runs built-in and custom evaluators
- **Manual dispatch**: Choose evaluation type (all/builtin/custom/golden) and whether to regenerate responses

#### Required GitHub Secrets

| Secret | Description |
|--------|-------------|
| `AZURE_AI_PROJECT_ENDPOINT` | Foundry project endpoint URL |
| `AZURE_AI_MODEL_DEPLOYMENT_NAME` | Model deployment name (e.g., `gpt-4o`) |
| `AZURE_CLIENT_ID` | Service principal client ID (for OIDC login) |
| `AZURE_TENANT_ID` | Azure AD tenant ID |
| `AZURE_SUBSCRIPTION_ID` | Azure subscription ID |

#### Setting Up OIDC Authentication

The pipeline uses federated identity (OIDC) for passwordless Azure login:

```bash
# 1. Create a service principal
az ad sp create-for-rbac --name "agent-eval-ci" --role "Azure AI User" \
  --scopes /subscriptions/<SUB_ID>/resourceGroups/<RG_NAME>

# 2. Add federated credential for GitHub Actions
az ad app federated-credential create --id <APP_ID> --parameters '{
  "name": "github-main",
  "issuer": "https://token.actions.githubusercontent.com",
  "subject": "repo:<OWNER>/<REPO>:ref:refs/heads/main",
  "audiences": ["api://AzureADTokenExchange"]
}'

# 3. Set GitHub secrets with the values from step 1
```

## Project Structure

```
agent-evaluation/
├── .github/workflows/evaluation.yml     # CI/CD pipeline
├── data/
│   ├── basic_questions.jsonl            # 20 input queries + ground truth
│   └── golden_questions.jsonl           # 50 input queries + ground truth + expected tools
├── evaluation_results/                  # Generated by 02_generate_responses.py
│   ├── basic_eval.jsonl                 # Real agent responses (basic)
│   └── golden_eval.jsonl                # Real agent responses (golden, with tool traces)
├── scripts/
│   ├── create_agent_tools.py            # Tool definitions, system prompt, mock implementations
│   ├── 01_create_agent.py               # Create the Foundry agent
│   ├── 02_run_agent.py                  # Quick interactive agent test
│   ├── 02_generate_responses.py         # Generate eval data from live agent
│   ├── 03_run_builtin_eval.py           # Built-in evaluators
│   ├── 04_run_custom_eval.py            # Custom evaluators
│   └── 05_run_golden_eval.py            # Golden dataset evaluation
├── .env.sample                          # Environment template
├── .gitignore
├── requirements.txt
└── README.md
```

## Evaluators Used

### Built-in Evaluators (Script 03)
| Evaluator | Type | Description |
|-----------|------|-------------|
| `coherence` | Quality | Response logical consistency |
| `relevance` | Quality | Response relevance to query |
| `task_adherence` | Agent/System | Follows system instructions |
| `intent_resolution` | Agent/System | Correctly identifies user intent |
| `f1_score` | Quality | Token overlap with ground truth |

### Tool Evaluators (Script 05 — Golden Dataset)
| Evaluator | Type | Description |
|-----------|------|-------------|
| `tool_call_accuracy` | Agent/Process | Right tools with correct params |
| `tool_selection` | Agent/Process | Correct tool chosen |
| `tool_input_accuracy` | Agent/Process | Parameters are correct |
| `tool_output_utilization` | Agent/Process | Uses tool results properly |
| `tool_call_success` | Agent/Process | Tool calls succeed |
| `task_navigation_efficiency` | Agent/System | Optimal tool call sequence |

### Custom Evaluators (Script 04)
| Evaluator | Type | Description |
|-----------|------|-------------|
| `response_length_scorer` | Code-based | Scores response length (0-1 scale) |
| `helpfulness_evaluator` | Prompt-based | LLM judges helpfulness (1-5 scale) |

## Latest Evaluation Results

| Script | Evaluator | Result |
|--------|-----------|--------|
| 03 (basic) | coherence | 20/20 ✅ |
| 03 (basic) | relevance | 20/20 ✅ |
| 03 (basic) | task_adherence | 15/20 |
| 03 (basic) | intent_resolution | 19/20 |
| 03 (basic) | f1_score | 0/20 ⚠️ |
| 04 (custom) | response_length_scorer | 20/0 ✅ |
| 04 (custom) | helpfulness_evaluator | 16/4 ✅ |
| 05 (golden) | task_adherence | 39/51 |
| 05 (golden) | intent_resolution | 35/51 |
| 05 (golden) | tool_call_accuracy | 25/51 |
| 05 (golden) | response_length_scorer | 47/51 ✅ |
| 05 (golden) | helpfulness_evaluator | 41/51 ✅ |
| 05 (golden) | tool_selection | 25/51 |
| 05 (golden) | tool_input_accuracy | 25/51 |
| 05 (golden) | tool_output_utilization | 23/51 |
| 05 (golden) | tool_call_success | 25/51 |

> **Note:** f1_score 0/20 is expected — it measures exact token overlap between generated responses and short ground truth strings, which naturally diverge. Tool evaluators show ~25/51 because many golden dataset items are non-tool queries (edge cases, out-of-scope).

## Known Issues

### agent-framework v1.2.2 Bug

The `agent-framework` Python package (v1.2.2, latest as of May 2026) has a bug when using
`FoundryAgent` with `agent_name` and local function tools:

| `allow_preview` | Error | Root Cause |
|---|---|---|
| `False` (default) | `Missing required parameter: 'model'` | Doesn't use agent-scoped client |
| `True` | `Not allowed when agent is specified` (param: `tools`) | Sends tools in request body |

**Workaround:** Use `AIProjectClient.get_openai_client(agent_name=...)` directly, as this
project does. See `scripts/02_run_agent.py` for the working pattern.

## Viewing Results

After evaluation runs complete, view results in:
1. **Console output** — Summary printed by each script
2. **Foundry portal** — Detailed per-item results with pass/fail and reasoning
3. **CI/CD artifacts** — Downloaded from GitHub Actions workflow runs

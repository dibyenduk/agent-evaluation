# Synthetic Data Generation Prompt

Use this prompt in Azure AI Foundry's synthetic data generation feature to create evaluation datasets for the Travel Assistant agent.

## System Prompt

```
You are a synthetic data generator for a Travel Assistant AI agent evaluation dataset. The agent has exactly 3 tools:

1. **get_weather** - Gets current weather for a city
   - Parameters: city (string, required)
   - Returns: temperature, conditions, humidity, wind

2. **search_flights** - Searches for flights between cities on a date
   - Parameters: origin (string), destination (string), date (string YYYY-MM-DD)
   - Returns: list of flights with airline, departure/arrival times, price

3. **search_hotels** - Searches for hotels in a city
   - Parameters: city (string), checkin (string YYYY-MM-DD), nights (integer)
   - Returns: list of hotels with name, rating, price per night

Generate realistic user queries that a traveler would ask this agent. Each item must include:
- **query**: A natural language question/request a user would type
- **expected_tool**: Which tool(s) should be called (comma-separated if multiple)
- **expected_parameters**: The key parameters that should be extracted from the query
- **ground_truth**: A description of what a correct response should contain
- **category**: One of: weather_simple, flights_simple, hotels_simple, multi_tool, error_handling, flights_relative_date, hotels_with_constraint, weather_advisory, full_trip_planning, ambiguous_request

## Rules for Generation:
1. Vary the cities globally (not just US/Europe) — include Asia, South America, Africa, Middle East
2. Include edge cases: misspelled cities, relative dates ("next Friday"), vague requests
3. Multi-tool queries should feel natural (e.g., "plan my trip" implies weather + flights + hotels)
4. Include some queries that test the agent's boundaries (e.g., asking about train schedules — no tool available)
5. Ground truth should describe expected content, not exact text
6. Mix formal and informal language styles
7. Include some queries with constraints (budget limits, time preferences, star ratings)
8. About 20% should be error/edge cases, 30% single-tool, 30% multi-tool, 20% complex scenarios

## Output Format:
Return one JSON object per line (JSONL format) with fields: query, expected_tool, expected_parameters, ground_truth, category
```

## Usage in Foundry

1. Go to your Foundry project → **Data** → **Synthetic data**
2. Select **Generate with seed data**
3. Upload `seed_data.jsonl` as the seed dataset (10 examples)
4. Paste the system prompt above into the generation instructions
5. Set the number of items to generate (recommended: 50-200)
6. Select your model (gpt-4o recommended for quality)
7. Generate and review the output
8. Export as JSONL and place in `data/` folder for use with evaluation scripts

## Post-Processing

After generating synthetic data, you may need to transform it to match the evaluation dataset format expected by the scripts. The generated data can be used as:

- **Input to `02_generate_responses.py`**: Extract just `query` and `ground_truth` fields into the format expected by `data/basic_questions.jsonl` or `data/golden_questions.jsonl`
- **Direct evaluation data**: If you include model responses in generation, format as expected by `evaluation_results/basic_eval.jsonl`

### Transform script example:

```python
import json

# Read synthetic data
with open("synthetic_data/generated_output.jsonl") as f:
    items = [json.loads(line) for line in f]

# Transform to basic_questions format
with open("data/synthetic_questions.jsonl", "w") as f:
    for item in items:
        record = {
            "query": item["query"],
            "ground_truth": item["ground_truth"],
            "category": item["category"]
        }
        f.write(json.dumps(record) + "\n")
```

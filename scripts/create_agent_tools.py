"""
Shared tool definitions, implementations, and system prompt for the Travel Assistant agent.
Single source of truth used by all scripts.
"""

from azure.ai.projects.models import FunctionTool

# =============================================================================
# System Prompt
# =============================================================================

SYSTEM_PROMPT = """You are a helpful travel assistant. You help users plan trips by:
- Searching for flights between cities
- Checking weather forecasts at destinations
- Booking hotels

Rules:
- Always check the weather before recommending a destination.
- When booking flights, confirm the date and cities with the user first.
- Provide prices when available.
- Be concise and actionable in your responses.
- If a request is unclear, ask for clarification.
- Do not make up information - only use data from your tools.
"""

# =============================================================================
# Tool Definitions (FunctionTool objects for Foundry agent creation)
# =============================================================================

TOOLS = [
    FunctionTool(
        name="search_flights",
        description="Search for available flights between two cities on a given date.",
        parameters={
            "type": "object",
            "properties": {
                "origin": {"type": "string", "description": "Departure city (e.g., 'Seattle')"},
                "destination": {"type": "string", "description": "Arrival city (e.g., 'Paris')"},
                "date": {"type": "string", "description": "Travel date in YYYY-MM-DD format"},
            },
            "required": ["origin", "destination", "date"],
        },
        strict=False,
    ),
    FunctionTool(
        name="get_weather",
        description="Get the current weather forecast for a city.",
        parameters={
            "type": "object",
            "properties": {
                "city": {"type": "string", "description": "City name (e.g., 'Tokyo')"},
            },
            "required": ["city"],
        },
        strict=False,
    ),
    FunctionTool(
        name="book_hotel",
        description="Book a hotel room in a city for specified check-in and check-out dates.",
        parameters={
            "type": "object",
            "properties": {
                "city": {"type": "string", "description": "City name"},
                "check_in": {"type": "string", "description": "Check-in date in YYYY-MM-DD format"},
                "check_out": {"type": "string", "description": "Check-out date in YYYY-MM-DD format"},
                "guests": {"type": "integer", "description": "Number of guests", "default": 1},
            },
            "required": ["city", "check_in", "check_out"],
        },
        strict=False,
    ),
]

# Responses API format (used when calling oai.responses.create)
TOOLS_RESPONSES_FORMAT = [
    {
        "type": "function",
        "name": t.name,
        "description": t.description,
        "parameters": t.parameters,
    }
    for t in TOOLS
]

# =============================================================================
# Tool Implementations (mock)
# =============================================================================


def search_flights(origin: str, destination: str, date: str) -> str:
    """Mock flight search returning sample results."""
    return (
        f"Found 3 flights from {origin} to {destination} on {date}: "
        f"1) FL101 departing 08:00 ($450), "
        f"2) FL202 departing 14:30 ($380), "
        f"3) FL303 departing 20:15 ($520)"
    )


def get_weather(city: str) -> str:
    """Mock weather forecast."""
    forecasts = {
        "paris": "Paris: 18°C, partly cloudy, light breeze",
        "tokyo": "Tokyo: 24°C, sunny, humid",
        "seattle": "Seattle: 12°C, rainy, cool",
        "new york": "New York: 22°C, clear skies",
        "london": "London: 14°C, overcast, drizzle expected",
        "rome": "Rome: 26°C, sunny, warm",
        "sydney": "Sydney: 16°C, windy, cool",
        "dubai": "Dubai: 38°C, clear, very hot",
        "berlin": "Berlin: 15°C, cloudy, mild",
        "barcelona": "Barcelona: 22°C, sunny, pleasant",
    }
    return forecasts.get(city.lower(), f"{city}: 20°C, mild conditions")


def book_hotel(city: str, check_in: str, check_out: str, guests: int = 1) -> str:
    """Mock hotel booking."""
    return (
        f"Hotel booked in {city}: Check-in {check_in}, Check-out {check_out}, "
        f"{guests} guest(s). Confirmation #HTL-{abs(hash(city + check_in)) % 10000:04d}. "
        f"Total: ${150 * guests}/night."
    )


# Map function names to implementations
tool_functions = {
    "search_flights": search_flights,
    "get_weather": get_weather,
    "book_hotel": book_hotel,
}

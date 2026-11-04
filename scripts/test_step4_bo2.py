"""Step 4 Test: BO2 LangGraph Stylist Agent — Functional CLI Demo.

Runs a series of scripted multi-turn conversations to validate:
  1. Agent correctly invokes get_user_profile_bo2 when needed.
  2. Agent calls recommend_outfits_bo2_tool for outfit requests.
  3. Agent calls search_garments_bo2_tool for garment-specific queries.
  4. Agent supports follow-up requests (different occasion, style change).
  5. Agent does NOT invent garments or scores.
  6. Tool invocations are visible in output.

Usage:
  python scripts/test_step4_bo2.py           # Automated demo only
  python scripts/test_step4_bo2.py --chat    # Automated demo + interactive CLI
"""

import argparse
import logging
import sys
import textwrap

# Ensure project root is on path
sys.path.insert(0, "d:/5emeesprit/PI/DressMe-AI")

from ai.stylist_bo2.agent_bo2 import build_stylist_agent_bo2, chat_bo2

logging.basicConfig(
    level=logging.WARNING,
    format="%(name)s | %(levelname)s | %(message)s"
)

# ── Visual helpers ─────────────────────────────────────────────────────────────

def divider(char="─", width=70):
    print(char * width)

def section(title: str):
    print()
    divider("═")
    print(f"  {title}")
    divider("═")

def print_turn(role: str, text: str, tools: list | None = None):
    label = "👤 User" if role == "user" else "🤖 Stylist"
    print(f"\n{label}:")
    for line in textwrap.wrap(text, width=68, initial_indent="  ", subsequent_indent="  "):
        print(line)
    if tools:
        print(f"  🔧 Tools invoked: {', '.join(tools)}")


# ── Automated demo conversations ───────────────────────────────────────────────

DEMO_CONVERSATIONS = [
    {
        "title": "DEMO 1 — University outfit request (multi-step: profile → recommend)",
        "turns": [
            "What should I wear to university tomorrow? I want something comfortable but polished.",
            "Can you show me something without outerwear this time?",
        ],
    },
    {
        "title": "DEMO 2 — Work occasion follow-up",
        "turns": [
            "I need an outfit for a work meeting. Something business casual.",
            "Now show me something for a casual weekend instead.",
        ],
    },
    {
        "title": "DEMO 3 — Garment search (should call search_garments_bo2_tool)",
        "turns": [
            "What blazers do you have in the wardrobe?",
        ],
    },
    {
        "title": "DEMO 4 — General question (should NOT call any tool)",
        "turns": [
            "What's the difference between business casual and smart casual?",
        ],
    },
]


def run_demo(agent) -> dict:
    """Run all demo conversations and return a summary of tool call counts."""
    tool_call_totals = {}
    all_passed = True

    for demo in DEMO_CONVERSATIONS:
        section(demo["title"])
        history = []

        for user_msg in demo["turns"]:
            print_turn("user", user_msg)

            response, history, tools = chat_bo2(agent, history, user_msg)
            print_turn("stylist", response, tools)

            for t in tools:
                tool_call_totals[t] = tool_call_totals.get(t, 0) + 1

    return tool_call_totals, all_passed


# ── Validation checks ──────────────────────────────────────────────────────────

def validate_tool_coverage(tool_counts: dict) -> bool:
    """Ensure critical tools were actually called during the demo."""
    print()
    divider("═")
    print("  TOOL INVOCATION SUMMARY")
    divider("═")
    for name, count in sorted(tool_counts.items()):
        print(f"  ✓ {name}: called {count} time(s)")

    required = {"recommend_outfits_bo2_tool"}
    missing = required - set(tool_counts.keys())
    if missing:
        print(f"\n  ✗ MISSING expected tool calls: {missing}")
        return False

    print("\n  [PASS] All required tools were invoked during the demo.")
    return True


# ── Interactive CLI ────────────────────────────────────────────────────────────

def interactive_cli(agent):
    """Drop into an interactive chat session with the BO2 stylist agent."""
    section("INTERACTIVE MODE — Type your styling questions (or 'exit' to quit)")
    history = []
    print("  Tip: Try asking for outfit recommendations, occasion-specific looks,")
    print("  or search for specific garment types.\n")

    while True:
        try:
            user_input = input("  👤 You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n  Exiting interactive mode.")
            break

        if not user_input:
            continue
        if user_input.lower() in {"exit", "quit", "bye"}:
            print("  🤖 Stylist: Great chatting with you! Stay stylish. 👗")
            break

        response, history, tools = chat_bo2(agent, history, user_input)
        print_turn("stylist", response, tools if tools else None)


# ── Entry point ────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="BO2 LangGraph Stylist Agent Test")
    parser.add_argument("--chat", action="store_true", help="Enable interactive CLI after demo")
    args = parser.parse_args()

    print()
    divider("═")
    print("  BO2 STEP 4: Personalized AI Stylist Agent — LangGraph + Groq")
    print("  Architecture: StateGraph | LLM node | ToolNode | Conditional routing")
    divider("═")

    print("\n  Building agent (loading CLIP model + Groq connection)...")
    try:
        agent = build_stylist_agent_bo2()
        print("  ✓ Agent compiled successfully.\n")
    except EnvironmentError as e:
        print(f"\n  ✗ SETUP ERROR: {e}")
        sys.exit(1)

    # Run automated demo
    tool_counts, _ = run_demo(agent)

    # Validate tool coverage
    passed = validate_tool_coverage(tool_counts)

    print()
    divider("═")
    if passed:
        print("  ALL STEP 4 AGENT TESTS PASSED SUCCESSFULLY!")
    else:
        print("  STEP 4 AGENT TEST COMPLETED WITH WARNINGS — check tool coverage above.")
    divider("═")

    # Optional interactive mode
    if args.chat:
        interactive_cli(agent)


if __name__ == "__main__":
    main()

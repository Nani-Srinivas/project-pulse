import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from pulse.agent import Agent  # noqa: E402
from pulse.llm import LLMError  # noqa: E402


def approve(name: str, args: dict) -> bool:
    return input(f"\nAllow {name} {args}? (y/n) ").strip().lower() == "y"


def answer(agent: Agent, question: str) -> None:
    try:
        result = agent.ask(question)
    except LLMError as e:
        print(f"Error: {e}")
        return
    print(f"\n{result['text']}\n(tools used: {', '.join(result['tools']) or 'none'})")


if __name__ == "__main__":
    agent = Agent(approve=approve)
    if len(sys.argv) > 1:
        answer(agent, " ".join(sys.argv[1:]))
    else:
        print("Project Pulse. Type a question, or 'exit' to quit.")
        while (question := input("\n> ").strip()).lower() != "exit":
            if question:
                answer(agent, question)

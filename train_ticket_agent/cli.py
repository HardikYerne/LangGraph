"""Run the train-ticket assistant in a local terminal."""

from dotenv import load_dotenv
from langgraph.types import Command

from train_ticket_agent.config import Settings
from train_ticket_agent.graph import build_agent
from train_ticket_agent.platform import MockTicketPlatform


def main() -> None:
    load_dotenv()
    settings = Settings.from_env()
    platform = MockTicketPlatform()
    agent = build_agent(settings, platform)
    config = {"configurable": {"thread_id": "local-train-ticket-session"}}

    print("Train ticket assistant (demo provider)")
    print("Search: Find trains from Delhi to Mumbai on 2026-12-20 for 1 passenger")
    print("Ask a question, or type 'exit' to quit.")

    while True:
        try:
            user_input = input("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            return
        if user_input.lower() in {"exit", "quit"}:
            print("Goodbye.")
            return
        if not user_input:
            continue

        result = agent.invoke({"user_input": user_input}, config=config)
        interrupts = result.get("__interrupt__", ())
        if interrupts:
            payload = interrupts[0].value
            print(f"\n{payload['question']}")
            print(
                f"{payload['train']} | {payload['route']} | "
                f"{payload['travel_date']} | {payload['departure_time']}-"
                f"{payload['arrival_time']} | {payload['passengers']} passenger(s) | "
                f"{payload['currency']} {payload['total_fare']:.2f}"
            )
            while True:
                decision = input("Type CONFIRM to book or CANCEL to stop: ").strip().lower()
                if decision in {"confirm", "yes"}:
                    approved = True
                    break
                if decision in {"cancel", "no"}:
                    approved = False
                    break
                print("Please type CONFIRM or CANCEL.")
            result = agent.invoke(Command(resume=approved), config=config)

        reply = result.get("reply", "I could not complete that request.")
        print(f"\nAgent: {reply}")


if __name__ == "__main__":
    main()

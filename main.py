"""Optional BNBU command-line chat; the web API is api.main:app."""
from dotenv import load_dotenv
from api.agent_service import AgentService
from api.knowledge_base import DEFAULT_PATH

def main():
    load_dotenv(DEFAULT_PATH.parents[1] / ".env")
    service = AgentService()
    print("BNBU Information Chatbot. Ask a complete question in English; type exit to quit.")
    while True:
        try:
            question = input("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if question.lower() in {"exit", "quit"}:
            break
        if not question:
            continue
        try:
            result = service.process_user_input(question)
            print("\nBNBU:", result["response"])
            for source in result["sources"]:
                print("Source:", source["source_title"], source["source_url"])
        except (OSError, ValueError, TypeError):
            print("The knowledge base is unavailable. Please check knowledge_base/faq.json.")

if __name__ == "__main__":
    main()


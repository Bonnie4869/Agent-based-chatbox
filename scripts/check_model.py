"""Run explicitly to check provider connectivity using a synthetic message only."""
import sys
import json
from pathlib import Path
from urllib.error import HTTPError, URLError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv
from api.agent_service import AgentService
from api.knowledge_base import DEFAULT_PATH


def main():
    load_dotenv(DEFAULT_PATH.parents[1] / ".env")
    if not AgentService.generation_status()["configured"]:
        print("Model is not configured. For Zhipu, fill ZHIPU_API_KEY in the project .env file.")
        return 1
    try:
        answer = AgentService._generate("Return only CONNECTION_OK from the supplied evidence.",
                                       [{"question": "Connection test", "answer": "CONNECTION_OK"}])
    except HTTPError as error:
        try:
            code = str(json.load(error).get("error", {}).get("code", ""))
        except (ValueError, AttributeError, TypeError):
            code = ""
        explanations = {
            "1305": "The selected model is busy. Please try again later.",
            "1302": "Account rate limit reached. Please reduce request frequency.",
            "1113": "The provider reports an account balance issue. Check your account settings.",
            "1000": "Authentication failed. Check your API key.",
            "1003": "The authentication token has expired. Check your API key.",
        }
        if code in explanations:
            print(f"Provider returned HTTP {error.code}, code {code}. {explanations[code]}")
        else:
            print(f"Provider returned HTTP {error.code}. Check API key, model access and rate limits.")
        return 1
    except (URLError, TimeoutError):
        print("Connection failed or timed out. Check network access and try again.")
        return 1
    except Exception:
        print("No usable answer returned. Check provider settings and try again.")
        return 1
    if "CONNECTION_OK" not in answer:
        print("Provider responded, but the connection test answer was unexpected.")
        return 1
    print("Model connection verified. The knowledge base was not changed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

import sys
from src.config import check_configuration


def run_check() -> int:
    status = check_configuration()
    gemini_mode = "Gemini enabled" if status["gemini_configured"] else "Rule-based fallback mode"
    print("Multi-Agent Project Scheduling and Scope Optimization")
    print(f"Database status: {status['mysql_message']}")
    print(f"Request parser status: {gemini_mode}")
    return 0 if status["mysql_connected"] else 1


if __name__ == "__main__":
    sys.exit(run_check())

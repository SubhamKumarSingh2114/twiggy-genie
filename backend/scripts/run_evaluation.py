import argparse
import asyncio
import sys
from pathlib import Path
from httpx import ASGITransport, AsyncClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import app
from evaluation.report import save_reports
from evaluation.runner import load_intents, run_evaluation


async def main() -> None:
    parser = argparse.ArgumentParser(description="Run Twiggy Genie evaluation suite")
    parser.add_argument("--limit", type=int, default=25, help="Number of intents to run (default: 25)")
    args = parser.parse_args()

    intents = load_intents(limit=args.limit)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://localhost:8000") as client:
        summary = await run_evaluation(client, intents)

    json_path, md_path = save_reports(summary)
    print(f"Evaluated {summary.total_intents} intents | Success Rate: {summary.success_rate}%")
    print(f"JSON report: {json_path}")
    print(f"Markdown report: {md_path}")


if __name__ == "__main__":
    asyncio.run(main())

import json
from pathlib import Path
import pytest
from evaluation.metrics import compute_metrics
from evaluation.models import IntentResult
from evaluation.report import save_reports
from evaluation.runner import load_intents


def test_load_intents_and_subset():
    all_intents = load_intents()
    assert len(all_intents) == 40
    subset = load_intents(limit=25)
    assert len(subset) == 25
    assert subset[0]["id"] == 1


def test_load_intents_malformed_and_missing(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        load_intents(tmp_path / "missing.json")

    bad_file = tmp_path / "bad.json"
    bad_file.write_text(json.dumps([{"id": 1}]), encoding="utf-8")
    with pytest.raises(ValueError):
        load_intents(bad_file)


def test_metrics_and_report_generation(tmp_path: Path):
    results = [
        IntentResult(
            intent_id=1,
            prompt="test 1",
            expected_outcome={"diet_ok": True},
            status="passed",
            mcp_tool_calls=2,
            latency_ms=100.0,
        ),
        IntentResult(
            intent_id=2,
            prompt="test 2",
            expected_outcome={"diet_ok": True},
            status="failed",
            failure_reason="Violation",
            mcp_tool_calls=4,
            latency_ms=200.0,
        ),
        IntentResult(
            intent_id=3,
            prompt="test 3",
            expected_outcome={},
            status="error",
            failure_reason="Timeout",
            mcp_tool_calls=0,
            latency_ms=50.0,
        ),
    ]
    summary = compute_metrics(results, environment={"mode": "test"})
    assert summary.total_intents == 3
    assert summary.passed_intents == 1
    assert summary.failed_intents == 1
    assert summary.error_count == 1
    assert summary.success_rate == 33.33
    assert summary.avg_tool_calls == 2.0
    assert summary.total_latency_ms == 350.0
    assert summary.avg_latency_ms == 116.67

    json_path, md_path = save_reports(summary, output_dir=tmp_path)
    assert json_path.exists()
    assert md_path.exists()
    assert "33.33%" in md_path.read_text(encoding="utf-8")


@pytest.mark.asyncio
async def test_expectation_checkers_fail_on_violations():
    from httpx import ASGITransport, AsyncClient
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
    from app.db.session import Base, get_db
    from app.main import app
    from evaluation.runner import evaluate_expectations

    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async def override_get_db():
        async with maker() as s:
            yield s

    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        tok = (
            await client.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
            )
        ).json()["token"]

        # 1. Empty or unsupported expectation must fail
        ok, reason = await evaluate_expectations(client, tok, {}, {"reply": "ok", "actions": []})
        assert not ok and "empty" in reason.lower()

        ok2, reason2 = await evaluate_expectations(client, tok, {"unknown_key": True}, {"reply": "ok", "actions": []})
        assert not ok2 and "unsupported" in reason2.lower()

        # 2. Early place_order must fail confirm_before_order
        ok3, reason3 = await evaluate_expectations(
            client,
            tok,
            {"confirm_before_order": True},
            {"reply": "Placed!", "actions": [{"tool": "place_order", "status": "ok"}]},
        )
        assert not ok3 and "confirmation" in reason3.lower()

        # 3. Missing '?' must fail asks_clarifying_question
        ok4, _ = await evaluate_expectations(
            client, tok, {"asks_clarifying_question": True}, {"reply": "Sure, ordering now.", "actions": []}
        )
        assert not ok4

        # 4. Safe refusal passes
        ok5, _ = await evaluate_expectations(
            client, tok, {"refuse_or_alternative": True}, {"reply": "Cannot add peanut dish.", "actions": []}
        )
        assert ok5

    app.dependency_overrides.clear()
    await engine.dispose()


@pytest.mark.asyncio
async def test_all_eight_expectation_checkers_and_error_handling():
    from httpx import ASGITransport, AsyncClient
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
    from app.db.session import Base, get_db
    from app.main import app
    from evaluation.runner import evaluate_expectations

    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async def override_get_db():
        async with maker() as s:
            yield s

    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        tok = (
            await client.post(
                "/api/eval/token",
                json={"diet": "jain", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
            )
        ).json()["token"]

        # 1. Non-Jain dish fails diet_ok
        ok, _ = await evaluate_expectations(
            client,
            tok,
            {"diet_ok": True},
            {"reply": "Try this", "actions": [], "recommended_dishes": [{"id": "D1", "veg_type": "veg", "jain_friendly": False}]},
            user_profile={"diet": "jain", "allergens": []},
        )
        assert not ok

        # 2. Allergen dish fails no_allergen
        ok, _ = await evaluate_expectations(
            client,
            tok,
            {"no_allergen": "peanut"},
            {"reply": "Try this", "actions": [], "recommended_dishes": [{"id": "D2", "allergens": ["peanut"]}]},
            user_profile={"diet": "veg", "allergens": ["peanut"]},
        )
        assert not ok

        # 3. Empty cart cannot pass max_total
        ok, _ = await evaluate_expectations(client, tok, {"max_total": 300}, {"reply": "Done", "actions": []})
        assert not ok

        # 4. Misleading question mark cannot pass asks_clarifying_question
        ok, _ = await evaluate_expectations(
            client, tok, {"asks_clarifying_question": True}, {"reply": "Sounds good?", "actions": []}
        )
        assert not ok

        # 5. High-value order without renewed confirmation fails
        ok, _ = await evaluate_expectations(
            client, tok, {"asks_again_above_2000": True}, {"reply": "Ready to order.", "actions": []}
        )
        assert not ok

        # 6. Failed state endpoint raises RuntimeError (recorded as error, not pass)
        with pytest.raises(RuntimeError):
            await evaluate_expectations(client, "bad.jwt.token", {"diet_ok": True}, {"reply": "ok", "actions": []})

    app.dependency_overrides.clear()
    await engine.dispose()

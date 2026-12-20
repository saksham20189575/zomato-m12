"""Phase 2: prompt, parser, fallback, and recommend orchestration tests."""

from __future__ import annotations

import json

import pandas as pd

from restaurant_rec.config import Settings
from restaurant_rec.data.store import RestaurantStore
from restaurant_rec.engine.llm_client import LLMError
from restaurant_rec.engine.prompts import (
    SYSTEM_PROMPT,
    build_messages,
    build_user_prompt,
    truncate_additional,
)
from restaurant_rec.engine.recommend import (
    extract_json_object,
    fallback_recommendations,
    join_recommendations,
    parse_llm_rank_response,
    recommend,
)
from restaurant_rec.models import BudgetBand, Restaurant, UserPreferences


def _restaurant(**overrides: object) -> Restaurant:
    data = {
        "id": "r1",
        "name": "Trattoria",
        "location": "Banashankari",
        "cuisine": ["Italian"],
        "cost_for_two": 800.0,
        "budget_band": BudgetBand.MEDIUM,
        "rating": 4.5,
        "votes": 100,
        "address": "1 Main Rd",
    }
    data.update(overrides)
    return Restaurant(**data)  # type: ignore[arg-type]


def _prefs(**overrides: object) -> UserPreferences:
    data = {
        "location": "Banashankari",
        "budget": BudgetBand.MEDIUM,
        "cuisine": "Italian",
        "min_rating": 4.0,
        "additional": "quiet ambience",
    }
    data.update(overrides)
    return UserPreferences(**data)  # type: ignore[arg-type]


def _store(*restaurants: Restaurant) -> RestaurantStore:
    rows = []
    for r in restaurants:
        rows.append(
            {
                "id": r.id,
                "name": r.name,
                "location": r.location,
                "cuisine": r.cuisine,
                "cost_for_two": r.cost_for_two,
                "budget_band": r.budget_band.value if r.budget_band else None,
                "rating": r.rating,
                "votes": r.votes,
                "address": r.address,
                "extra": {"city": "Bangalore"},
            }
        )
    return RestaurantStore(pd.DataFrame(rows))


class _FakeLLM:
    def __init__(self, content: str | Exception) -> None:
        self.content = content
        self.calls = 0

    def complete(self, messages: list[dict[str, str]]) -> str:
        self.calls += 1
        if isinstance(self.content, Exception):
            raise self.content
        return self.content


def test_truncate_additional() -> None:
    assert truncate_additional(None, 10) is None
    assert truncate_additional("  hello  ", 10) == "hello"
    assert truncate_additional("abcdefghij", 5) == "abcd…"


def test_prompt_contains_required_fields() -> None:
    prefs = _prefs()
    candidates = [_restaurant(), _restaurant(id="r2", name="Other", rating=4.1)]
    user = build_user_prompt(prefs, candidates, top_n=3)
    assert "Banashankari" in user
    assert "Italian" in user
    assert "quiet ambience" in user
    assert "restaurant_id" in user
    assert "r1" in user and "r2" in user
    assert "Return at most 3" in user

    messages = build_messages(prefs, candidates, top_n=3)
    assert messages[0]["role"] == "system"
    assert "ONLY from the candidate list" in SYSTEM_PROMPT
    assert messages[0]["content"] == SYSTEM_PROMPT
    assert messages[1]["role"] == "user"


def test_prompt_omits_blank_additional() -> None:
    prefs = _prefs(additional=None)
    user = build_user_prompt(prefs, [_restaurant()], top_n=2)
    payload = json.loads(user.split("User preferences (JSON):\n")[1].split("\n\n")[0])
    assert payload["additional"] is None


def test_extract_json_strips_fences() -> None:
    raw = '```json\n{"summary": "ok", "recommendations": []}\n```'
    data = extract_json_object(raw)
    assert data["summary"] == "ok"


def test_extract_json_from_prose() -> None:
    raw = 'Sure!\n{"summary": null, "recommendations": [{"restaurant_id": "r1", "rank": 1, "explanation": "Great"}]}\nDone.'
    data = extract_json_object(raw)
    assert data["recommendations"][0]["restaurant_id"] == "r1"


def test_parser_rejects_hallucinated_ids() -> None:
    parsed = parse_llm_rank_response(
        json.dumps(
            {
                "summary": "picks",
                "recommendations": [
                    {
                        "restaurant_id": "fake",
                        "rank": 1,
                        "explanation": "nope",
                    },
                    {
                        "restaurant_id": "r1",
                        "rank": 2,
                        "explanation": "real",
                    },
                ],
            }
        )
    )
    joined = join_recommendations(parsed, [_restaurant()], top_n=5)
    assert len(joined) == 1
    assert joined[0].restaurant_id == "r1"
    assert joined[0].rank == 1


def test_parser_dedupes_and_truncates_top_n() -> None:
    parsed = parse_llm_rank_response(
        json.dumps(
            {
                "recommendations": [
                    {"restaurant_id": "r1", "rank": 2, "explanation": "a"},
                    {"restaurant_id": "r1", "rank": 1, "explanation": "dup"},
                    {"restaurant_id": "r2", "rank": 3, "explanation": "b"},
                    {"restaurant_id": "r3", "rank": 4, "explanation": "c"},
                ]
            }
        )
    )
    cands = [
        _restaurant(id="r1"),
        _restaurant(id="r2", name="B"),
        _restaurant(id="r3", name="C"),
    ]
    joined = join_recommendations(parsed, cands, top_n=2)
    assert [r.restaurant_id for r in joined] == ["r1", "r2"]
    assert [r.rank for r in joined] == [1, 2]


def test_fallback_preserves_rating_order() -> None:
    cands = [
        _restaurant(id="high", rating=4.9, votes=10),
        _restaurant(id="mid", rating=4.2, votes=200),
        _restaurant(id="low", rating=4.0, votes=5),
    ]
    results = fallback_recommendations(cands, top_n=2)
    assert [r.restaurant_id for r in results] == ["high", "mid"]
    assert results[0].rank == 1
    assert "Fallback" in results[0].explanation


def test_recommend_empty_candidates_skips_llm() -> None:
    store = RestaurantStore(
        pd.DataFrame(
            [
                {
                    "id": "r1",
                    "name": "X",
                    "location": "Delhi",
                    "cuisine": ["Italian"],
                    "cost_for_two": 800.0,
                    "budget_band": "medium",
                    "rating": 4.5,
                    "votes": 10,
                    "address": None,
                    "extra": {"city": "Delhi"},
                }
            ]
        )
    )
    fake = _FakeLLM("should not be called")
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        llm_api_key="test-key",
        candidate_limit=10,
        top_n=3,
    )
    response = recommend(
        store,
        _prefs(location="Bangalore"),
        settings=settings,
        llm_client=fake,
    )
    assert response.source == "empty"
    assert response.recommendations == []
    assert fake.calls == 0


def test_recommend_llm_success() -> None:
    store = _store(
        _restaurant(id="r1", rating=4.5),
        _restaurant(id="r2", name="Other", rating=4.2, votes=50),
    )
    payload = {
        "summary": "Italian picks in Banashankari.",
        "recommendations": [
            {
                "restaurant_id": "r2",
                "rank": 1,
                "explanation": "Best soft-pref fit.",
            },
            {
                "restaurant_id": "r1",
                "rank": 2,
                "explanation": "Solid classic.",
            },
        ],
    }
    fake = _FakeLLM(json.dumps(payload))
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        llm_api_key="test-key",
        candidate_limit=10,
        top_n=5,
    )
    response = recommend(
        store,
        _prefs(),
        settings=settings,
        llm_client=fake,
    )
    assert response.source == "llm"
    assert response.summary == "Italian picks in Banashankari."
    assert [r.restaurant_id for r in response.recommendations] == ["r2", "r1"]
    assert response.candidate_count == 2
    assert fake.calls == 1


def test_recommend_invalid_json_falls_back() -> None:
    store = _store(_restaurant(id="r1"), _restaurant(id="r2", name="B", rating=4.1))
    fake = _FakeLLM("not json at all")
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        llm_api_key="test-key",
        llm_max_retries=0,
        candidate_limit=10,
        top_n=1,
    )
    response = recommend(store, _prefs(), settings=settings, llm_client=fake)
    assert response.source == "fallback"
    assert len(response.recommendations) == 1
    assert response.recommendations[0].restaurant_id == "r1"


def test_recommend_llm_error_retries_then_fallback() -> None:
    store = _store(_restaurant(id="r1"))
    fake = _FakeLLM(LLMError("boom"))
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        llm_api_key="test-key",
        llm_max_retries=1,
        candidate_limit=10,
        top_n=1,
    )
    response = recommend(store, _prefs(), settings=settings, llm_client=fake)
    assert response.source == "fallback"
    assert fake.calls == 2


def test_recommend_missing_key_via_real_client_falls_back() -> None:
    store = _store(_restaurant(id="r1"))
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        llm_api_key=None,
        llm_max_retries=0,
        candidate_limit=10,
        top_n=1,
    )
    response = recommend(store, _prefs(), settings=settings)
    assert response.source == "fallback"
    assert response.recommendations[0].restaurant_id == "r1"


def test_force_fallback_skips_llm() -> None:
    store = _store(_restaurant(id="r1"))
    fake = _FakeLLM("unused")
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        llm_api_key="test-key",
        candidate_limit=10,
        top_n=1,
    )
    response = recommend(
        store,
        _prefs(),
        settings=settings,
        llm_client=fake,
        force_fallback=True,
    )
    assert response.source == "fallback"
    assert fake.calls == 0


def test_all_hallucinated_ids_trigger_fallback() -> None:
    store = _store(_restaurant(id="r1"))
    fake = _FakeLLM(
        json.dumps(
            {
                "recommendations": [
                    {
                        "restaurant_id": "nope",
                        "rank": 1,
                        "explanation": "x",
                    }
                ]
            }
        )
    )
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        llm_api_key="test-key",
        candidate_limit=10,
        top_n=3,
    )
    response = recommend(store, _prefs(), settings=settings, llm_client=fake)
    assert response.source == "fallback"
    assert response.recommendations[0].restaurant_id == "r1"

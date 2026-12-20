"""Phase 3: FastAPI contract tests (mocked LLM)."""

from __future__ import annotations

import json

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from restaurant_rec.api.app import create_app
from restaurant_rec.config import Settings
from restaurant_rec.data.store import RestaurantStore
from restaurant_rec.engine.llm_client import LLMError


def _row(**overrides: object) -> dict:
    row = {
        "id": "r1",
        "name": "Trattoria",
        "location": "Banashankari",
        "cuisine": ["Italian", "Cafe"],
        "cost_for_two": 800.0,
        "budget_band": "medium",
        "rating": 4.5,
        "votes": 100,
        "address": "1 Main Rd, Banashankari, Bangalore",
        "extra": {"city": "Bangalore", "listed_in_city": "Banashankari"},
    }
    row.update(overrides)
    return row


class _FakeLLM:
    def __init__(self, content: str | Exception) -> None:
        self.content = content
        self.calls = 0

    def complete(self, messages: list[dict[str, str]]) -> str:
        self.calls += 1
        if isinstance(self.content, Exception):
            raise self.content
        return self.content


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        llm_api_key="test-key",
        candidate_limit=10,
        top_n=3,
        llm_max_retries=0,
    )


@pytest.fixture
def store() -> RestaurantStore:
    return RestaurantStore(
        pd.DataFrame(
            [
                _row(id="r1", name="Trattoria", rating=4.5, votes=100),
                _row(id="r2", name="Pasta House", rating=4.2, votes=50),
                _row(
                    id="r3",
                    name="Delhi Dhaba",
                    location="Connaught Place",
                    cuisine=["North Indian"],
                    rating=4.8,
                    votes=200,
                    extra={"city": "Delhi"},
                ),
            ]
        )
    )


@pytest.fixture
def llm_payload() -> str:
    return json.dumps(
        {
            "summary": "Italian picks near Banashankari.",
            "recommendations": [
                {
                    "restaurant_id": "r1",
                    "rank": 1,
                    "explanation": "Best Italian match.",
                },
                {
                    "restaurant_id": "r2",
                    "rank": 2,
                    "explanation": "Solid alternative.",
                },
            ],
        }
    )


@pytest.fixture
def client(settings: Settings, store: RestaurantStore, llm_payload: str):
    fake = _FakeLLM(llm_payload)
    application = create_app(settings=settings, store=store, llm_client=fake)
    with TestClient(application) as test_client:
        test_client.fake_llm = fake  # type: ignore[attr-defined]
        yield test_client


def test_health_ok(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["store_loaded"] is True
    assert body["restaurant_count"] == 3


def test_meta_cities_and_cuisines(client: TestClient) -> None:
    cities = client.get("/api/meta/cities")
    assert cities.status_code == 200
    names = cities.json()["cities"]
    # Neighborhood + city-level labels from extra.city / listed_in_city
    assert "Banashankari" in names
    assert "Bangalore" in names

    cuisines = client.get("/api/meta/cuisines")
    assert cuisines.status_code == 200
    cuisine_names = cuisines.json()["cuisines"]
    assert "Italian" in cuisine_names
    assert "North Indian" in cuisine_names


def test_recommend_happy_path(client: TestClient) -> None:
    response = client.post(
        "/api/recommend",
        json={
            "location": "Bangalore",
            "budget": "medium",
            "cuisine": "Italian",
            "min_rating": 4.0,
            "additional": "quiet",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "llm"
    assert body["summary"] == "Italian picks near Banashankari."
    assert body["candidate_count"] == 2
    assert body["filters_applied"]["location"] == "Bangalore"
    assert body["filters_applied"]["budget"] == "medium"
    assert len(body["recommendations"]) == 2
    top = body["recommendations"][0]
    assert top["rank"] == 1
    assert top["name"] == "Trattoria"
    assert top["cuisine"] == ["Italian", "Cafe"]
    assert top["rating"] == 4.5
    assert top["estimated_cost"] == 800.0
    assert top["explanation"]
    assert top["restaurant_id"] == "r1"
    assert client.fake_llm.calls == 1  # type: ignore[attr-defined]


def test_recommend_validation_missing_location(client: TestClient) -> None:
    response = client.post(
        "/api/recommend",
        json={"budget": "medium"},
    )
    assert response.status_code == 422


def test_recommend_validation_blank_location(client: TestClient) -> None:
    response = client.post(
        "/api/recommend",
        json={"location": "   ", "budget": "medium"},
    )
    assert response.status_code == 422


def test_recommend_validation_invalid_budget(client: TestClient) -> None:
    response = client.post(
        "/api/recommend",
        json={"location": "Bangalore", "budget": "expensive"},
    )
    assert response.status_code == 422


def test_recommend_validation_min_rating_out_of_range(client: TestClient) -> None:
    response = client.post(
        "/api/recommend",
        json={"location": "Bangalore", "budget": "medium", "min_rating": 6},
    )
    assert response.status_code == 422


def test_recommend_empty_candidates(client: TestClient) -> None:
    response = client.post(
        "/api/recommend",
        json={
            "location": "Nowhereville",
            "budget": "medium",
            "cuisine": "Italian",
            "min_rating": 4.0,
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "empty"
    assert body["recommendations"] == []
    assert body["candidate_count"] == 0
    assert body["message"]
    assert client.fake_llm.calls == 0  # type: ignore[attr-defined]


def test_recommend_llm_failure_returns_fallback(
    settings: Settings, store: RestaurantStore
) -> None:
    fake = _FakeLLM(LLMError("down"))
    application = create_app(settings=settings, store=store, llm_client=fake)
    with TestClient(application) as client:
        response = client.post(
            "/api/recommend",
            json={
                "location": "Bangalore",
                "budget": "medium",
                "cuisine": "Italian",
                "min_rating": 4.0,
            },
        )
    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "fallback"
    assert len(body["recommendations"]) >= 1
    assert body["recommendations"][0]["name"]


def test_recommend_unexpected_error_returns_500(
    settings: Settings, store: RestaurantStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    application = create_app(settings=settings, store=store, llm_client=_FakeLLM("{}"))

    def _boom(*_args, **_kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr("restaurant_rec.api.routes.recommend", _boom)
    with TestClient(application) as client:
        response = client.post(
            "/api/recommend",
            json={"location": "Bangalore", "budget": "medium"},
        )
    assert response.status_code == 500
    assert "unexpected" in response.json()["detail"].lower()


def test_openapi_docs_available(client: TestClient) -> None:
    docs = client.get("/docs")
    assert docs.status_code == 200
    schema = client.get("/openapi.json")
    assert schema.status_code == 200
    paths = schema.json()["paths"]
    assert "/api/health" in paths
    assert "/api/recommend" in paths
    assert "/api/meta/cities" in paths
    assert "/api/meta/cuisines" in paths
    recommend_schema = paths["/api/recommend"]["post"]
    assert "UserPreferences" in str(schema.json()["components"]["schemas"])
    assert recommend_schema["responses"]["200"] is not None

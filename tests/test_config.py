"""Phase 0: settings validation."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from restaurant_rec.config import Settings
from restaurant_rec.models import BudgetBand, UserPreferences


def test_settings_defaults() -> None:
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        llm_api_key=None,
    )
    assert settings.candidate_limit == 20
    assert settings.top_n == 5
    assert settings.llm_model == "openai/gpt-oss-120b"
    assert settings.llm_base_url == "https://api.groq.com/openai/v1"
    assert settings.llm_max_retries == 1
    assert settings.additional_max_length == 500


def test_candidate_limit_must_be_positive() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, candidate_limit=0)  # type: ignore[call-arg]


def test_top_n_cannot_exceed_candidate_limit() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            candidate_limit=5,
            top_n=10,
        )


def test_budget_thresholds_must_be_ordered() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            budget_low_max=1500,
            budget_med_max=500,
        )


def test_user_preferences_reject_blank_location() -> None:
    with pytest.raises(ValidationError):
        UserPreferences(location="   ", budget=BudgetBand.MEDIUM)


def test_user_preferences_strip_location() -> None:
    prefs = UserPreferences(location="  Bangalore  ", budget=BudgetBand.LOW)
    assert prefs.location == "Bangalore"

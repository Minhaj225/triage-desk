from pathlib import Path

import pytest
from app.config import Settings
from pydantic import ValidationError


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep ambient CI or host variables out of the default-value assertions.

    `_env_file=None` only skips `.env`; process variables still win over field
    defaults. CI exports `ENVIRONMENT`, `JWT_SECRET` and `WEBHOOK_SECRET`, which
    would otherwise make the development defaults untestable.
    """
    for field_name in Settings.model_fields:
        monkeypatch.delenv(field_name.upper(), raising=False)


def make_settings(**overrides: object) -> Settings:
    return Settings(_env_file=None, **overrides)  # type: ignore[arg-type]


def test_defaults_are_development_safe() -> None:
    settings = make_settings()

    assert settings.environment == "development"
    assert settings.jwt_expire_minutes == 60
    assert settings.sla_minutes("p1") == 60
    assert settings.sla_minutes("p4") == 4320


def test_cors_origins_are_split_and_trimmed() -> None:
    settings = make_settings(cors_origins="http://a.test, http://b.test,,")

    assert settings.cors_origin_list == ["http://a.test", "http://b.test"]


def test_relative_classifier_path_resolves_under_backend() -> None:
    settings = make_settings(classifier_path="ml/models/classifier-v1.joblib")

    assert settings.classifier_path_resolved.name == "classifier-v1.joblib"
    assert settings.classifier_path_resolved.parent.name == "models"


def test_relative_classifier_path_falls_back_to_working_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    models = tmp_path / "models"
    models.mkdir()
    artifact = models / "custom.joblib"
    artifact.write_bytes(b"artifact")
    monkeypatch.chdir(tmp_path)

    settings = make_settings(classifier_path="models/custom.joblib")

    assert settings.classifier_path_resolved == artifact


def test_short_jwt_secret_is_rejected() -> None:
    with pytest.raises(ValidationError, match="at least 32 characters"):
        make_settings(jwt_secret="too-short")


def test_unknown_log_level_is_rejected() -> None:
    with pytest.raises(ValidationError, match="must be one of"):
        make_settings(log_level="verbose")


def test_production_rejects_development_secrets() -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        make_settings(environment="production")

    with pytest.raises(ValidationError, match="WEBHOOK_SECRET"):
        make_settings(
            environment="production",
            jwt_secret="a" * 48,
        )


def test_production_accepts_real_secrets() -> None:
    settings = make_settings(
        environment="production",
        jwt_secret="j" * 48,
        webhook_secret="w" * 48,
    )

    assert settings.environment == "production"

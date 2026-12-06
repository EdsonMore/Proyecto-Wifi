import pytest

from app.config import DEFAULT_SECRET_KEY, Settings, assert_secure_secret


def test_default_secret_is_rejected_when_production_flag_is_set():
    with pytest.raises(RuntimeError):
        assert_secure_secret(Settings(_env_file=None, secret_key=DEFAULT_SECRET_KEY, environment="production"))


def test_default_secret_is_allowed_in_development():
    assert_secure_secret(Settings(_env_file=None, secret_key=DEFAULT_SECRET_KEY, environment="development"))


def test_custom_secret_is_accepted_in_production():
    assert_secure_secret(Settings(_env_file=None, secret_key="x" * 40, environment="production"))

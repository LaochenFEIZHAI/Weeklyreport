from app.core.config import Settings


def test_database_url_is_built_without_losing_special_password_characters() -> None:
    password = "fake%percent!at@dollar$hash#equals=value"
    settings = Settings(
        _env_file=None,
        database_url=None,
        postgres_user="weeklyreport",
        postgres_password=password,
        postgres_host="db",
        postgres_port=5432,
        postgres_db="weeklyreport",
    )

    url = settings.sqlalchemy_url
    assert url.password == password
    assert url.host == "db"
    assert url.database == "weeklyreport"

    rendered = url.render_as_string(hide_password=False)
    assert "%25" in rendered
    assert "%40" in rendered
    assert "%24" in rendered
    assert "%23" in rendered


def test_explicit_database_url_still_takes_precedence() -> None:
    settings = Settings(
        _env_file=None,
        database_url="sqlite+pysqlite:///:memory:",
        postgres_password="ignored",
    )

    assert settings.sqlalchemy_url.get_backend_name() == "sqlite"

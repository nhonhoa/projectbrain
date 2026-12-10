import pytest

try:
    import django
    from django.conf import settings
except ImportError:  # pragma: no cover
    django = None

HUB_FEATURES = {"REGISTRY": "tests.registry", "BASE_TEMPLATE": "base.html"}


def pytest_configure():
    if django is None or settings.configured:
        return
    from pathlib import Path

    settings.configure(
        DEBUG=True,
        SECRET_KEY="test",
        ALLOWED_HOSTS=["*", "testserver"],
        ROOT_URLCONF="tests.urls",
        INSTALLED_APPS=[
            "django.contrib.auth",
            "django.contrib.contenttypes",
            "django.contrib.sessions",
            "django.contrib.messages",
            "django.contrib.staticfiles",
            "hub_features.releases",
        ],
        MIDDLEWARE=[
            "django.contrib.sessions.middleware.SessionMiddleware",
            "django.contrib.auth.middleware.AuthenticationMiddleware",
            "django.contrib.messages.middleware.MessageMiddleware",
            "hub_features.releases.middleware.FeatureGateMiddleware",
        ],
        DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
        STATIC_URL="/static/",
        LOGIN_URL="/login/",
        TEMPLATES=[
            {
                "BACKEND": "django.template.backends.django.DjangoTemplates",
                "DIRS": [str(Path(__file__).parent / "templates")],
                "APP_DIRS": True,
                "OPTIONS": {
                    "context_processors": [
                        "django.template.context_processors.request",
                        "django.contrib.messages.context_processors.messages",
                        "hub_features.releases.context_processors.feature_flags",
                    ]
                },
            }
        ],
        PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
        USE_TZ=True,
        DEFAULT_AUTO_FIELD="django.db.models.BigAutoField",
        HUB_FEATURES=HUB_FEATURES,
    )
    django.setup()


@pytest.fixture(autouse=True)
def _fresh_registry():
    from hub_features.releases import registry

    registry.clear_cache()
    yield
    registry.clear_cache()


@pytest.fixture
def scoped(settings):
    """Enable the optional SCOPE (scopes ``a`` / ``b``)."""
    settings.HUB_FEATURES = {
        **HUB_FEATURES,
        "SCOPE": {"current": "tests.scope.current", "choices": "tests.scope.choices"},
    }


@pytest.fixture
def user(django_user_model):
    return django_user_model.objects.create_user("worker", password="x")


@pytest.fixture
def admin(django_user_model):
    return django_user_model.objects.create_superuser("root", password="x")


@pytest.fixture
def user_client(client, user):
    client.force_login(user)
    return client

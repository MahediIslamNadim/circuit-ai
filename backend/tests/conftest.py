"""Global test fixtures — disable rate limit, provide auth headers."""
import pytest
import os
import sys
import tempfile
import uuid

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))


@pytest.fixture(autouse=True)
def relax_rate_limit():
    """Relax rate limiting for all tests (30 -> 1000 req per 60s)."""
    import app.middleware.rate_limit as rl
    orig_init = rl.RateLimitMiddleware.__init__

    def patched_init(self, app, max_requests=1000, window_seconds=60):
        orig_init(self, app, max_requests=max_requests, window_seconds=window_seconds)

    rl.RateLimitMiddleware.__init__ = patched_init
    yield
    rl.RateLimitMiddleware.__init__ = orig_init


@pytest.fixture
def auth_headers(tmp_path):
    """Create a test user, register, login, return auth headers."""
    from app.services.auth_service import _create_access_token

    user_id = str(uuid.uuid4())
    token = _create_access_token(user_id)

    return {"Authorization": f"Bearer {token}"}

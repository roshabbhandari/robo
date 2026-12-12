from app.security import AdminTokenMiddleware


def test_api_token_comparison():
    middleware = AdminTokenMiddleware(lambda *_: None, "a" * 32)
    assert middleware.token_matches("Bearer " + "a" * 32)
    assert not middleware.token_matches("")
    assert not middleware.token_matches("Bearer " + "a" * 31)

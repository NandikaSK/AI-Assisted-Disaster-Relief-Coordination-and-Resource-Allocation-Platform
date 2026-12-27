"""Tests for the Phase 1 application foundation."""


def test_testing_configuration_is_loaded(app):
    """The factory must create an isolated test configuration."""
    assert app.config["TESTING"] is True
    assert app.config["WTF_CSRF_ENABLED"] is False


def test_homepage_is_available(client):
    """The basic health-check homepage renders successfully."""
    response = client.get("/")

    assert response.status_code == 200
    assert b"Disaster Relief Coordination Platform" in response.data
    assert response.data.count(b'id="incident-map"') == 1
    assert b'Send a voice-only report' in response.data
    assert b'Relief team sign-in' in response.data


def test_unknown_page_uses_custom_not_found_page(client):
    """The foundation handles missing routes cleanly."""
    response = client.get("/not-a-real-page")

    assert response.status_code == 404
    assert b"Page not found" in response.data

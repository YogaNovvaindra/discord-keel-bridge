import json as json_lib
from unittest.mock import MagicMock, patch

import requests

from discord_keel_bridge import _build_embed


def test_incoming_returns_error(client):
    mock_response = MagicMock()
    mock_response.raise_for_status.side_effect = requests.exceptions.HTTPError("404 Client Error")
    mock_response.status_code = 400

    with patch("discord_keel_bridge.requests.post", return_value=mock_response) as mock_post:
        response = client.post(
            "/v1/incoming",
            json={"name": "Test User", "message": "Error Test", "createdAt": "2024-01-01T00:00:00Z"},
        )

    assert response.status_code == 400
    assert response.get_json() == {"success": False}
    mock_post.assert_called_once()
    payload = json_lib.loads(mock_post.call_args.kwargs["data"])
    assert payload["embeds"][0]["title"].endswith("Test User")


def test_incoming_returns_success(client):
    mock_response = MagicMock()
    mock_response.raise_for_status.return_value = None
    mock_response.status_code = 204

    with patch("discord_keel_bridge.requests.post", return_value=mock_response) as mock_post:
        response = client.post(
            "/v1/incoming",
            json={"name": "Test User", "message": "Hello", "createdAt": "2024-01-01T00:00:00Z"},
        )

    assert response.status_code == 200
    assert response.get_json() == {"success": True}
    mock_post.assert_called_once()
    payload = json_lib.loads(mock_post.call_args.kwargs["data"])
    assert "content" not in payload
    assert len(payload["embeds"]) == 1
    assert payload["embeds"][0]["title"].endswith("Test User")
    assert payload["embeds"][0]["description"] == "Hello"
    assert payload["embeds"][0]["timestamp"] == "2024-01-01T00:00:00Z"
    assert "color" in payload["embeds"][0]


def test_incoming_missing_name_falls_back(client):
    mock_response = MagicMock()
    mock_response.raise_for_status.return_value = None
    mock_response.status_code = 204

    with patch("discord_keel_bridge.requests.post", return_value=mock_response) as mock_post:
        response = client.post(
            "/v1/incoming",
            json={"message": "no name here", "createdAt": "2024-01-01T00:00:00Z"},
        )

    assert response.status_code == 200
    payload = json_lib.loads(mock_post.call_args.kwargs["data"])
    assert payload["embeds"][0]["title"].endswith("Keel notification")
    assert payload["embeds"][0]["description"] == "no name here"


def test_build_embed_keel_update():
    embed = _build_embed({
        "name": "preparing to update resource",
        "message": (
            "Preparing to update deployment pamawas/pamawas-scheduler dev "
            "(sha256:32acde7fae5d34c73159d9e13537a529bca68ce7521af80523c54812f41f7c75)"
            "->dev (sha256:3b8ce8a9338f461ff5da7f773623c1bb6cda65ec3f2960cb79558123ededcb33) "
            "(ghcr.io/pamawas/pamawas-scheduler:dev)."
        ),
        "createdAt": "2026-11-18T04:30:28.807132688Z",
    })

    assert embed["title"] == "\U0001f504 Preparing to update resource"
    assert embed["description"] == "Preparing to update deployment **pamawas/pamawas-scheduler**"
    assert embed["timestamp"] == "2026-11-18T04:30:28.807132688Z"
    assert embed["color"] == 0xE67E22
    assert embed["fields"][0]["name"] == "Image"
    assert "ghcr.io/pamawas/pamawas-scheduler:dev" in embed["fields"][0]["value"]
    assert embed["fields"][1]["name"] == "Digest"
    assert "32acde7fae5d" in embed["fields"][1]["value"]
    assert "3b8ce8a9338f" in embed["fields"][1]["value"]
    assert embed["footer"]["text"] == "Keel · pamawas"


def test_build_embed_plain_message():
    embed = _build_embed({"name": "Alert", "message": "Something happened"})
    assert embed["description"] == "Something happened"
    assert "fields" not in embed

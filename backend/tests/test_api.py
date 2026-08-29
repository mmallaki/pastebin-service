import pytest
from datetime import datetime, timedelta, timezone
from sqlalchemy import select

from app.models import Paste
from app.services import cleanup_expired_pastes


async def test_health(client):
    r = await client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "healthy"


async def test_root(client):
    r = await client.get("/")
    assert r.status_code == 200
    assert "Pastebin" in r.json()["message"]


async def test_create_paste(client):
    r = await client.post("/api/v1/pastes", json={
        "content": "print('hello')",
        "language": "python",
        "title": "test",
    })
    assert r.status_code == 201
    data = r.json()
    assert data["content"] == "print('hello')"
    assert data["language"] == "python"
    assert data["title"] == "test"
    assert data["id"]
    assert len(data["delete_token"]) == 32


async def test_get_paste(client):
    r = await client.post("/api/v1/pastes", json={"content": "x", "language": "text"})
    paste_id = r.json()["id"]

    r = await client.get(f"/api/v1/pastes/{paste_id}")
    assert r.status_code == 200
    assert r.json()["id"] == paste_id


async def test_get_paste_not_found(client):
    r = await client.get("/api/v1/pastes/nonexistent")
    assert r.status_code == 404


async def test_list_pastes(client):
    await client.post("/api/v1/pastes", json={"content": "a", "language": "python"})
    await client.post("/api/v1/pastes", json={"content": "b", "language": "javascript"})

    r = await client.get("/api/v1/pastes")
    assert r.status_code == 200
    data = r.json()
    assert data["total"] >= 2
    assert len(data["pastes"]) >= 2


async def test_list_pastes_filter_language(client):
    await client.post("/api/v1/pastes", json={"content": "py", "language": "python"})
    await client.post("/api/v1/pastes", json={"content": "js", "language": "javascript"})

    r = await client.get("/api/v1/pastes", params={"language": "python"})
    assert r.status_code == 200
    for p in r.json()["pastes"]:
        assert p["language"] == "python"


async def test_delete_paste(client):
    r = await client.post("/api/v1/pastes", json={"content": "del", "language": "text"})
    data = r.json()

    r = await client.delete(
        f"/api/v1/pastes/{data['id']}",
        headers={"X-Delete-Token": data["delete_token"]},
    )
    assert r.status_code == 204

    r = await client.get(f"/api/v1/pastes/{data['id']}")
    assert r.status_code == 404


async def test_delete_paste_requires_token(client):
    r = await client.post("/api/v1/pastes", json={"content": "locked", "language": "text"})
    paste_id = r.json()["id"]

    r = await client.delete(f"/api/v1/pastes/{paste_id}")
    assert r.status_code == 403

    r = await client.delete(
        f"/api/v1/pastes/{paste_id}",
        headers={"X-Delete-Token": "wrong-token"},
    )
    assert r.status_code == 403


async def test_delete_paste_with_admin_key(client):
    r = await client.post("/api/v1/pastes", json={"content": "admin del", "language": "text"})
    paste_id = r.json()["id"]

    r = await client.delete(
        f"/api/v1/pastes/{paste_id}",
        headers={"X-Admin-Key": "test-admin-key"},
    )
    assert r.status_code == 204

    r = await client.get(f"/api/v1/pastes/{paste_id}")
    assert r.status_code == 404


async def test_delete_paste_not_found(client):
    r = await client.delete("/api/v1/pastes/nonexistent")
    assert r.status_code == 404


async def test_languages(client):
    r = await client.get("/api/v1/languages")
    assert r.status_code == 200
    assert "python" in r.json()["languages"]


async def test_stats(client):
    await client.post("/api/v1/pastes", json={"content": "s", "language": "python"})
    r = await client.get("/api/v1/stats")
    assert r.status_code == 200
    data = r.json()
    assert data["total_pastes"] >= 1
    assert data["active_pastes"] >= 1


async def test_create_paste_validation(client):
    r = await client.post("/api/v1/pastes", json={"content": ""})
    assert r.status_code == 422


async def test_paste_has_share_key(client):
    r = await client.post("/api/v1/pastes", json={"content": "share test", "language": "text"})
    assert r.status_code == 201
    data = r.json()
    assert "share_key" in data
    assert len(data["share_key"]) == 8


async def test_get_paste_by_share_key(client):
    r = await client.post("/api/v1/pastes", json={"content": "key test", "language": "python"})
    share_key = r.json()["share_key"]

    r = await client.get(f"/api/v1/view/{share_key}")
    assert r.status_code == 200
    assert r.json()["content"] == "key test"


async def test_get_paste_by_share_key_not_found(client):
    r = await client.get("/api/v1/view/nonexist1")
    assert r.status_code == 404


async def test_rate_limit_headers(client):
    r = await client.get("/api/v1/languages")
    assert "x-ratelimit-limit" in r.headers
    assert "x-ratelimit-remaining" in r.headers
    assert "x-ratelimit-hourlimit" in r.headers
    assert "x-ratelimit-hourremaining" in r.headers


async def test_metrics(client):
    r = await client.get("/metrics")
    assert r.status_code == 200
    assert "http_requests_total" in r.text


async def test_cleanup_removes_expired_pastes(db_session):
    expired = Paste(content="expired", language="text", expiration="10min",
                    expires_at=datetime.now(timezone.utc) - timedelta(minutes=5))
    db_session.add(expired)
    await db_session.commit()
    expired_id = expired.id

    live = Paste(content="alive", language="text", expiration="never")
    db_session.add(live)
    await db_session.commit()
    live_id = live.id

    count = await cleanup_expired_pastes(db=db_session)
    assert count == 1

    r = await db_session.execute(select(Paste).where(Paste.id == expired_id))
    assert r.scalar_one_or_none() is None

    r = await db_session.execute(select(Paste).where(Paste.id == live_id))
    assert r.scalar_one_or_none() is not None


async def test_health_ready(client):
    r = await client.get("/health/ready")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "ready"
    assert data["database"] is True
    assert data["redis"] is True


async def test_view_share_page(client):
    r = await client.post("/api/v1/pastes", json={"content": "page test", "language": "text"})
    share_key = r.json()["share_key"]

    r = await client.get(f"/view/{share_key}")
    assert r.status_code == 200
    assert share_key in r.text


async def test_view_share_invalid_key(client):
    r = await client.get("/view/short")
    assert r.status_code == 404

import pytest


@pytest.mark.asyncio
async def test_register_and_login(client):
    reg = await client.post("/api/v1/auth/register", json={
        "username": "testuser",
        "email": "test@example.com",
        "password": "password123",
        "display_name": "Pranshu",
    })
    assert reg.status_code == 201
    token = reg.json()["access_token"]

    me = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "test@example.com"

    login = await client.post("/api/v1/auth/login", json={
        "email": "test@example.com",
        "password": "password123",
    })
    assert login.status_code == 200


@pytest.mark.asyncio
async def test_refresh_rotation_and_password_change_revoke_old_cookies(client):
    registered = await client.post("/api/v1/auth/register", json={
        "username": "refresh_owner",
        "email": "refresh@example.com",
        "password": "password123",
        "display_name": "Owner",
    })
    assert registered.status_code == 201
    original = registered.cookies["refresh_token"]

    def cookie(token):
        return {"Cookie": f"refresh_token={token}"}

    rotated = await client.post("/api/v1/auth/refresh", headers=cookie(original))
    assert rotated.status_code == 200
    active = rotated.cookies["refresh_token"]
    assert (await client.post("/api/v1/auth/refresh", headers=cookie(original))).status_code == 401

    access = rotated.json()["access_token"]
    changed = await client.post("/api/v1/auth/me/change-password", json={
        "current_password": "password123", "new_password": "newpassword123",
    }, headers={"Authorization": f"Bearer {access}"})
    assert changed.status_code == 204
    assert (await client.post("/api/v1/auth/refresh", headers=cookie(active))).status_code == 401

    login = await client.post("/api/v1/auth/login", json={
        "email": "refresh@example.com", "password": "newpassword123",
    })
    assert login.status_code == 200
    current = login.cookies["refresh_token"]
    assert (await client.post("/api/v1/auth/logout", headers=cookie(current))).status_code == 200
    assert (await client.post("/api/v1/auth/refresh", headers=cookie(current))).status_code == 401

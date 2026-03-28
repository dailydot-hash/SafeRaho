import os
import time
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests
from dotenv import dotenv_values
from pymongo import MongoClient


# Mood tracker + critical regression coverage: check-in, contacts/messaging, subscription, and rate limiting
frontend_env = dotenv_values("/app/frontend/.env")
backend_env = dotenv_values("/app/backend/.env")
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL") or frontend_env.get("REACT_APP_BACKEND_URL")
MONGO_URL = os.environ.get("MONGO_URL") or backend_env.get("MONGO_URL")
DB_NAME = os.environ.get("DB_NAME") or backend_env.get("DB_NAME")

VALID_MOODS = {"happy", "neutral", "sad", "angry", "tired"}


@pytest.fixture(scope="session")
def api_client():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL is missing")
    session = requests.Session()
    session.headers.update({"Content-Type": "application/json"})
    return session


@pytest.fixture(scope="session")
def mongo_db():
    if not MONGO_URL or not DB_NAME:
        pytest.skip("Mongo env not available for retention-window checks")
    client = MongoClient(MONGO_URL)
    database = client[DB_NAME]
    yield database
    client.close()


@pytest.fixture(scope="session")
def users(api_client):
    uniq = str(int(time.time()))
    phone_a = f"+9193{str(int(time.time() * 1000))[-8:]}"
    phone_b = f"+9194{str(int(time.time() * 1000) + 9)[-8:]}"

    def signup_mobile_user(phone: str, name: str):
        otp_send = api_client.post(f"{BASE_URL}/api/auth/signup-mobile", json={"phone": phone})
        assert otp_send.status_code == 200
        assert otp_send.json().get("test_otp") == "123456"

        verify = api_client.post(
            f"{BASE_URL}/api/auth/verify-otp",
            json={"phone": phone, "otp": "123456", "full_name": name, "preferred_language": "en"},
        )
        assert verify.status_code == 200
        data = verify.json()
        return {
            "phone": phone,
            "name": name,
            "token": data["token"],
            "user_id": data["user"]["user_id"],
            "contact_ids": [],
        }

    return {
        "a": signup_mobile_user(phone_a, f"TEST_MOOD_A_{uniq}"),
        "b": signup_mobile_user(phone_b, f"TEST_MOOD_B_{uniq}"),
    }


def auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_01_mood_today_null_before_selection(api_client, users):
    response = api_client.get(f"{BASE_URL}/api/mood/today", headers=auth_headers(users["a"]["token"]))
    assert response.status_code == 200
    data = response.json()
    assert "date" in data
    assert data["mood"] is None


def test_02_checkin_then_mood_save_and_update_single_day_record(api_client, users):
    checkin = api_client.post(f"{BASE_URL}/api/checkin", headers=auth_headers(users["a"]["token"]))
    assert checkin.status_code == 200
    checkin_data = checkin.json()
    assert isinstance(checkin_data.get("streak_count"), int)

    save_first = api_client.post(
        f"{BASE_URL}/api/mood/today", headers=auth_headers(users["a"]["token"]), json={"mood": "happy"}
    )
    assert save_first.status_code == 200
    first_data = save_first.json()
    assert first_data["mood"] == "happy"
    today_key = first_data["date"]

    save_second = api_client.post(
        f"{BASE_URL}/api/mood/today", headers=auth_headers(users["a"]["token"]), json={"mood": "sad"}
    )
    assert save_second.status_code == 200
    second_data = save_second.json()
    assert second_data["mood"] == "sad"

    today = api_client.get(f"{BASE_URL}/api/mood/today", headers=auth_headers(users["a"]["token"]))
    assert today.status_code == 200
    today_data = today.json()
    assert today_data["mood"] == "sad"

    history = api_client.get(f"{BASE_URL}/api/mood/history", headers=auth_headers(users["a"]["token"]))
    assert history.status_code == 200
    history_data = history.json()
    same_day_entries = [entry for entry in history_data if entry["date"] == today_key]
    assert len(same_day_entries) == 1


def test_03_mood_rejects_invalid_value(api_client, users):
    response = api_client.post(
        f"{BASE_URL}/api/mood/today", headers=auth_headers(users["a"]["token"]), json={"mood": "excited"}
    )
    assert response.status_code == 400
    assert "Invalid mood value" in response.json().get("detail", "")


def test_04_valid_moods_are_accepted(api_client, users):
    for mood in VALID_MOODS:
        response = api_client.post(
            f"{BASE_URL}/api/mood/today", headers=auth_headers(users["b"]["token"]), json={"mood": mood}
        )
        assert response.status_code == 200
        assert response.json()["mood"] == mood


def test_05_contacts_and_messaging_regression(api_client, users):
    contact_create = api_client.post(
        f"{BASE_URL}/api/contacts",
        headers=auth_headers(users["a"]["token"]),
        json={
            "contact_name": "TEST_B_CONTACT",
            "contact_phone": users["b"]["phone"],
            "relationship": "Friend",
            "whatsapp_enabled": True,
        },
    )
    assert contact_create.status_code == 200
    contact = contact_create.json()
    users["a"]["contact_ids"].append(contact["id"])
    assert contact["message_enabled"] is True
    assert contact["linked_user_id"] == users["b"]["user_id"]

    send_message = api_client.post(
        f"{BASE_URL}/api/messages/contact/{contact['id']}",
        headers=auth_headers(users["a"]["token"]),
        json={"content": "TEST_MOOD_REGRESSION_MSG"},
    )
    assert send_message.status_code == 200
    sent = send_message.json()
    assert sent["content"] == "TEST_MOOD_REGRESSION_MSG"

    thread = api_client.get(f"{BASE_URL}/api/messages/threads", headers=auth_headers(users["a"]["token"]))
    assert thread.status_code == 200
    threads = thread.json()
    assert any(item["contact_id"] == contact["id"] for item in threads)


def test_06_messaging_rate_limit_still_enforced(api_client, users):
    contact_id = users["a"]["contact_ids"][0]
    statuses = []

    for i in range(8):
        response = api_client.post(
            f"{BASE_URL}/api/messages/contact/{contact_id}",
            headers=auth_headers(users["a"]["token"]),
            json={"content": f"RATE_TEST_{i}_{uuid.uuid4().hex[:6]}"},
        )
        statuses.append(response.status_code)

    assert 429 in statuses


def test_07_subscription_upgrade_regression(api_client, users):
    create_order = api_client.post(f"{BASE_URL}/api/subscription/create", headers=auth_headers(users["a"]["token"]))
    assert create_order.status_code == 200
    order = create_order.json()
    assert order["provider"] in {"mock", "razorpay"}

    verify = api_client.post(
        f"{BASE_URL}/api/subscription/verify",
        headers=auth_headers(users["a"]["token"]),
        json={"order_id": order["order_id"], "payment_id": f"mock_payment_{uuid.uuid4().hex[:8]}", "signature": "mock_signature"},
    )
    assert verify.status_code == 200

    status = api_client.get(f"{BASE_URL}/api/subscription/status", headers=auth_headers(users["a"]["token"]))
    assert status.status_code == 200
    assert status.json()["is_premium"] is True


def test_08_mood_history_window_30d_free_1y_premium(api_client, mongo_db, users):
    old_created_at = (datetime.now(timezone.utc) - timedelta(days=40)).isoformat()

    mongo_db.mood_logs.update_one(
        {"user_id": users["b"]["user_id"], "date": "1999-01-01"},
        {
            "$set": {"mood": "angry", "created_at": old_created_at},
            "$setOnInsert": {
                "id": str(uuid.uuid4()),
                "user_id": users["b"]["user_id"],
                "date": "1999-01-01",
            },
        },
        upsert=True,
    )

    free_history = api_client.get(f"{BASE_URL}/api/mood/history", headers=auth_headers(users["b"]["token"]))
    assert free_history.status_code == 200
    free_rows = free_history.json()
    assert all(row.get("date") != "1999-01-01" for row in free_rows)

    mongo_db.mood_logs.update_one(
        {"user_id": users["a"]["user_id"], "date": "1999-01-02"},
        {
            "$set": {"mood": "tired", "created_at": old_created_at},
            "$setOnInsert": {
                "id": str(uuid.uuid4()),
                "user_id": users["a"]["user_id"],
                "date": "1999-01-02",
            },
        },
        upsert=True,
    )

    premium_history = api_client.get(f"{BASE_URL}/api/mood/history", headers=auth_headers(users["a"]["token"]))
    assert premium_history.status_code == 200
    premium_rows = premium_history.json()
    assert any(row.get("date") == "1999-01-02" for row in premium_rows)


def test_09_cleanup_contacts(api_client, users):
    for contact_id in users["a"]["contact_ids"]:
        api_client.delete(f"{BASE_URL}/api/contacts/{contact_id}", headers=auth_headers(users["a"]["token"]))

    list_a = api_client.get(f"{BASE_URL}/api/contacts", headers=auth_headers(users["a"]["token"]))
    assert list_a.status_code == 200
    assert list_a.json() == []

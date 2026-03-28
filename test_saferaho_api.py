import os
import time
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests
from dotenv import dotenv_values
from pymongo import MongoClient


# SafeRaho critical API regression: auth, contacts/messaging, subscription, rate-limit, and legacy check-in flows
frontend_env = dotenv_values("/app/frontend/.env")
backend_env = dotenv_values("/app/backend/.env")
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL") or frontend_env.get("REACT_APP_BACKEND_URL")
MONGO_URL = os.environ.get("MONGO_URL") or backend_env.get("MONGO_URL")
DB_NAME = os.environ.get("DB_NAME") or backend_env.get("DB_NAME")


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
        pytest.skip("Mongo env not available for retention-window data assertions")
    client = MongoClient(MONGO_URL)
    database = client[DB_NAME]
    yield database
    client.close()


@pytest.fixture(scope="session")
def test_data():
    uniq = str(int(time.time()))
    phone_a = f"+9191{str(int(time.time() * 1000))[-8:]}"
    phone_b = f"+9192{str(int(time.time() * 1000) + 7)[-8:]}"
    return {
        "uniq": uniq,
        "user_a": {
            "phone": phone_a,
            "name": f"TEST_UserA_{uniq}",
            "token": None,
            "user_id": None,
            "contact_ids": [],
        },
        "user_b": {
            "phone": phone_b,
            "name": f"TEST_UserB_{uniq}",
            "token": None,
            "user_id": None,
            "contact_ids": [],
        },
    }


def auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def signup_mobile_and_verify(api_client, phone: str, full_name: str) -> dict:
    otp_send = api_client.post(f"{BASE_URL}/api/auth/signup-mobile", json={"phone": phone})
    assert otp_send.status_code == 200
    send_data = otp_send.json()
    assert send_data["message"] == "OTP sent successfully"
    assert send_data["test_otp"] == "123456"

    verify = api_client.post(
        f"{BASE_URL}/api/auth/verify-otp",
        json={"phone": phone, "otp": "123456", "full_name": full_name, "preferred_language": "en"},
    )
    assert verify.status_code == 200
    auth_data = verify.json()
    assert isinstance(auth_data.get("token"), str)
    assert auth_data["user"]["phone"] == phone
    return auth_data


# --- Module: API basics and auth guards ---
def test_01_api_root_and_test_mode(api_client):
    response = api_client.get(f"{BASE_URL}/api/")
    assert response.status_code == 200
    data = response.json()
    assert data["message"] == "SafeRaho API is running"
    assert isinstance(data["test_mode"], bool)


def test_02_profile_requires_auth(api_client):
    response = api_client.get(f"{BASE_URL}/api/user/profile")
    assert response.status_code == 401
    assert "detail" in response.json()


# --- Module: Legacy OTP signup/login and check-in flows ---
def test_03_create_two_mobile_users_for_messaging(api_client, test_data):
    auth_a = signup_mobile_and_verify(api_client, test_data["user_a"]["phone"], test_data["user_a"]["name"])
    auth_b = signup_mobile_and_verify(api_client, test_data["user_b"]["phone"], test_data["user_b"]["name"])

    test_data["user_a"]["token"] = auth_a["token"]
    test_data["user_a"]["user_id"] = auth_a["user"]["user_id"]
    test_data["user_b"]["token"] = auth_b["token"]
    test_data["user_b"]["user_id"] = auth_b["user"]["user_id"]

    assert auth_a["user"]["is_premium"] is False
    assert auth_b["user"]["is_premium"] is False


def test_04_checkin_and_history_free_user(api_client, test_data):
    token = test_data["user_a"]["token"]

    checkin = api_client.post(f"{BASE_URL}/api/checkin", headers=auth_headers(token))
    assert checkin.status_code == 200
    checkin_data = checkin.json()
    assert isinstance(checkin_data["last_checkin_date"], str)

    history = api_client.get(f"{BASE_URL}/api/checkin/history", headers=auth_headers(token))
    assert history.status_code == 200
    history_data = history.json()
    assert isinstance(history_data, list)
    assert len(history_data) >= 1
    assert history_data[0]["status"] in {"safe", "alert_sent"}


# --- Module: Contacts and messaging eligibility rules ---
def test_05_free_limit_1_and_contacts_payload_has_messaging_fields(api_client, test_data):
    token_a = test_data["user_a"]["token"]

    create_first = api_client.post(
        f"{BASE_URL}/api/contacts",
        headers=auth_headers(token_a),
        json={
            "contact_name": "TEST_B_as_contact",
            "contact_phone": test_data["user_b"]["phone"],
            "relationship": "Friend",
            "whatsapp_enabled": True,
        },
    )
    assert create_first.status_code == 200
    first_data = create_first.json()
    test_data["user_a"]["contact_ids"].append(first_data["id"])

    assert first_data["message_enabled"] is True
    assert first_data["linked_user_id"] == test_data["user_b"]["user_id"]
    assert first_data["whatsapp_enabled"] is False

    create_second = api_client.post(
        f"{BASE_URL}/api/contacts",
        headers=auth_headers(token_a),
        json={
            "contact_name": "TEST_Second_Free",
            "contact_phone": "+918888888888",
            "relationship": "Mother",
            "whatsapp_enabled": False,
        },
    )
    assert create_second.status_code == 403
    assert "Maximum 1 contacts allowed" in create_second.json()["detail"]

    contacts = api_client.get(f"{BASE_URL}/api/contacts", headers=auth_headers(token_a))
    assert contacts.status_code == 200
    contacts_data = contacts.json()
    assert isinstance(contacts_data[0]["message_enabled"], bool)
    assert "linked_user_id" in contacts_data[0]


def test_06_threads_returns_only_message_enabled_contacts(api_client, test_data):
    token_a = test_data["user_a"]["token"]

    threads = api_client.get(f"{BASE_URL}/api/messages/threads", headers=auth_headers(token_a))
    assert threads.status_code == 200
    thread_data = threads.json()
    assert len(thread_data) == 1
    assert thread_data[0]["linked_user_id"] == test_data["user_b"]["user_id"]


# --- Module: Subscription and premium contact limits ---
def test_07_upgrade_to_premium_and_verify_status(api_client, test_data):
    token_a = test_data["user_a"]["token"]

    create_order = api_client.post(f"{BASE_URL}/api/subscription/create", headers=auth_headers(token_a))
    assert create_order.status_code == 200
    order = create_order.json()
    assert order["provider"] in {"mock", "razorpay"}

    verify = api_client.post(
        f"{BASE_URL}/api/subscription/verify",
        headers=auth_headers(token_a),
        json={
            "order_id": order["order_id"],
            "payment_id": f"mock_payment_{uuid.uuid4().hex[:8]}",
            "signature": "mock_signature",
        },
    )
    assert verify.status_code == 200

    status = api_client.get(f"{BASE_URL}/api/subscription/status", headers=auth_headers(token_a))
    assert status.status_code == 200
    status_data = status.json()
    assert status_data["is_premium"] is True
    assert status_data["plan"] == "premium"


def test_08_premium_contact_limit_is_20(api_client, test_data):
    token_a = test_data["user_a"]["token"]
    existing_count = len(test_data["user_a"]["contact_ids"])

    for index in range(existing_count + 1, 21):
        phone = f"+9176{str(index).zfill(2)}{str(index).zfill(2)}{str(index).zfill(2)}{str(index).zfill(2)}"
        create = api_client.post(
            f"{BASE_URL}/api/contacts",
            headers=auth_headers(token_a),
            json={
                "contact_name": f"TEST_PREMIUM_{index}",
                "contact_phone": phone,
                "relationship": "Other",
                "whatsapp_enabled": True,
            },
        )
        assert create.status_code == 200
        body = create.json()
        test_data["user_a"]["contact_ids"].append(body["id"])

    over_limit = api_client.post(
        f"{BASE_URL}/api/contacts",
        headers=auth_headers(token_a),
        json={
            "contact_name": "TEST_OVER_LIMIT_21",
            "contact_phone": "+917700000001",
            "relationship": "Father",
            "whatsapp_enabled": True,
        },
    )
    assert over_limit.status_code == 403
    assert "Maximum 20 contacts allowed" in over_limit.json()["detail"]


# --- Module: Chat send/get and retention windows ---
def test_09_send_message_and_chat_history_from_contact(api_client, test_data):
    token_a = test_data["user_a"]["token"]
    contact_id = test_data["user_a"]["contact_ids"][0]

    send = api_client.post(
        f"{BASE_URL}/api/messages/contact/{contact_id}",
        headers=auth_headers(token_a),
        json={"content": "TEST_MESSAGE_HELLO"},
    )
    assert send.status_code == 200
    sent = send.json()
    assert sent["sender_id"] == test_data["user_a"]["user_id"]
    assert sent["receiver_id"] == test_data["user_b"]["user_id"]
    assert sent["content"] == "TEST_MESSAGE_HELLO"

    fetch = api_client.get(f"{BASE_URL}/api/messages/contact/{contact_id}", headers=auth_headers(token_a))
    assert fetch.status_code == 200
    msgs = fetch.json()
    assert any(m["content"] == "TEST_MESSAGE_HELLO" for m in msgs)


def test_10_rate_limit_5_per_second_returns_429(api_client, test_data):
    token_a = test_data["user_a"]["token"]
    contact_id = test_data["user_a"]["contact_ids"][0]

    statuses = []
    for i in range(8):
        response = api_client.post(
            f"{BASE_URL}/api/messages/contact/{contact_id}",
            headers=auth_headers(token_a),
            json={"content": f"RATE_LIMIT_TEST_{i}"},
        )
        statuses.append(response.status_code)

    assert 429 in statuses


def test_11_message_history_visibility_30_days_free_vs_1_year_premium(api_client, mongo_db, test_data):
    token_a = test_data["user_a"]["token"]
    token_b = test_data["user_b"]["token"]
    user_a = test_data["user_a"]["user_id"]
    user_b = test_data["user_b"]["user_id"]

    # create B->A contact for B free-user visibility checks
    create_b_contact = api_client.post(
        f"{BASE_URL}/api/contacts",
        headers=auth_headers(token_b),
        json={
            "contact_name": "TEST_A_as_contact",
            "contact_phone": test_data["user_a"]["phone"],
            "relationship": "Friend",
            "whatsapp_enabled": False,
        },
    )
    assert create_b_contact.status_code == 200
    b_contact = create_b_contact.json()
    test_data["user_b"]["contact_ids"].append(b_contact["id"])

    old_ts_40d = (datetime.now(timezone.utc) - timedelta(days=40)).isoformat()
    mongo_db.messages.insert_one(
        {
            "id": str(uuid.uuid4()),
            "sender_id": user_a,
            "receiver_id": user_b,
            "content": "TEST_OLD_40D",
            "timestamp": old_ts_40d,
        }
    )

    # Premium user A should see the 40-day old message (within 1 year)
    contact_id_a = test_data["user_a"]["contact_ids"][0]
    premium_view = api_client.get(f"{BASE_URL}/api/messages/contact/{contact_id_a}", headers=auth_headers(token_a))
    assert premium_view.status_code == 200
    premium_msgs = premium_view.json()
    assert any(m["content"] == "TEST_OLD_40D" for m in premium_msgs)

    # Free user B should not see the 40-day old message (30-day window)
    free_view = api_client.get(f"{BASE_URL}/api/messages/contact/{b_contact['id']}", headers=auth_headers(token_b))
    assert free_view.status_code == 200
    free_msgs = free_view.json()
    assert all(m["content"] != "TEST_OLD_40D" for m in free_msgs)


# --- Module: Cleanup for created contacts ---
def test_12_cleanup_contacts(api_client, test_data):
    for contact_id in test_data["user_a"]["contact_ids"]:
        api_client.delete(f"{BASE_URL}/api/contacts/{contact_id}", headers=auth_headers(test_data["user_a"]["token"]))

    for contact_id in test_data["user_b"]["contact_ids"]:
        api_client.delete(f"{BASE_URL}/api/contacts/{contact_id}", headers=auth_headers(test_data["user_b"]["token"]))

    contacts_a = api_client.get(f"{BASE_URL}/api/contacts", headers=auth_headers(test_data["user_a"]["token"]))
    assert contacts_a.status_code == 200
    assert contacts_a.json() == []

    contacts_b = api_client.get(f"{BASE_URL}/api/contacts", headers=auth_headers(test_data["user_b"]["token"]))
    assert contacts_b.status_code == 200
    assert contacts_b.json() == []

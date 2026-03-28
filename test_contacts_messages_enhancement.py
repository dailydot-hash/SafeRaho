import os
import time
import uuid

import pytest
import requests
from dotenv import dotenv_values
from pymongo import MongoClient


# SafeRaho enhancement regression: contacts limits, messages/invite flows, and critical feature smoke checks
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
        pytest.skip("MONGO_URL/DB_NAME missing for invite log verification")
    client = MongoClient(MONGO_URL)
    database = client[DB_NAME]
    yield database
    client.close()


def auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def signup_mobile_user(api_client, phone: str, full_name: str) -> dict:
    otp_send = api_client.post(f"{BASE_URL}/api/auth/signup-mobile", json={"phone": phone})
    assert otp_send.status_code == 200
    assert otp_send.json().get("test_otp") == "123456"

    verify = api_client.post(
        f"{BASE_URL}/api/auth/verify-otp",
        json={"phone": phone, "otp": "123456", "full_name": full_name, "preferred_language": "en"},
    )
    assert verify.status_code == 200
    body = verify.json()
    assert isinstance(body.get("token"), str)
    assert body["user"]["phone"] == phone

    return {
        "phone": phone,
        "name": full_name,
        "token": body["token"],
        "user_id": body["user"]["user_id"],
        "contact_ids": [],
    }


@pytest.fixture(scope="session")
def scenario(api_client):
    uniq = str(int(time.time()))
    user_a_phone = f"+9195{str(int(time.time() * 1000))[-8:]}"
    user_b_phone = f"+9196{str(int(time.time() * 1000) + 13)[-8:]}"

    data = {
        "uniq": uniq,
        "user_a": signup_mobile_user(api_client, user_a_phone, f"TEST_A_{uniq}"),
        "user_b": signup_mobile_user(api_client, user_b_phone, f"TEST_B_{uniq}"),
        "a_to_b_contact_id": None,
        "a_non_app_contact_ids": [],
        "b_to_a_contact_id": None,
    }

    yield data

    for cid in data["user_a"]["contact_ids"]:
        api_client.delete(f"{BASE_URL}/api/contacts/{cid}", headers=auth_headers(data["user_a"]["token"]))
    for cid in data["user_b"]["contact_ids"]:
        api_client.delete(f"{BASE_URL}/api/contacts/{cid}", headers=auth_headers(data["user_b"]["token"]))


def create_contact(api_client, token: str, name: str, phone: str, relationship: str = "Friend", whatsapp_enabled: bool = False):
    response = api_client.post(
        f"{BASE_URL}/api/contacts",
        headers=auth_headers(token),
        json={
            "contact_name": name,
            "contact_phone": phone,
            "relationship": relationship,
            "whatsapp_enabled": whatsapp_enabled,
        },
    )
    return response


def test_01_api_root_and_test_mode(api_client):
    response = api_client.get(f"{BASE_URL}/api/")
    assert response.status_code == 200
    payload = response.json()
    assert payload["message"] == "SafeRaho API is running"
    assert payload["test_mode"] is True


def test_02_free_contact_limit_is_3_and_4th_blocked(api_client, scenario):
    token_a = scenario["user_a"]["token"]

    c1 = create_contact(api_client, token_a, "TEST_B_LINKED", scenario["user_b"]["phone"], "Friend", True)
    assert c1.status_code == 200
    c1_data = c1.json()
    scenario["user_a"]["contact_ids"].append(c1_data["id"])
    scenario["a_to_b_contact_id"] = c1_data["id"]
    assert c1_data["message_enabled"] is True
    assert c1_data["linked_user_id"] == scenario["user_b"]["user_id"]

    c2 = create_contact(api_client, token_a, "TEST_NONAPP_1", "+918700000101", "Mother", False)
    assert c2.status_code == 200
    c2_data = c2.json()
    scenario["user_a"]["contact_ids"].append(c2_data["id"])
    scenario["a_non_app_contact_ids"].append(c2_data["id"])
    assert c2_data["message_enabled"] is False

    c3 = create_contact(api_client, token_a, "TEST_NONAPP_2", "+918700000102", "Father", False)
    assert c3.status_code == 200
    c3_data = c3.json()
    scenario["user_a"]["contact_ids"].append(c3_data["id"])
    scenario["a_non_app_contact_ids"].append(c3_data["id"])
    assert c3_data["message_enabled"] is False

    c4 = create_contact(api_client, token_a, "TEST_NONAPP_3", "+918700000103", "Sibling", False)
    assert c4.status_code == 403
    assert "Maximum 3 contacts allowed" in c4.json().get("detail", "")


def test_03_messages_tab_threads_include_all_contacts(api_client, scenario):
    token_a = scenario["user_a"]["token"]
    threads = api_client.get(f"{BASE_URL}/api/messages/threads", headers=auth_headers(token_a))
    assert threads.status_code == 200
    rows = threads.json()

    assert len(rows) == 3
    enabled_count = sum(1 for row in rows if row["message_enabled"])
    disabled_count = sum(1 for row in rows if not row["message_enabled"])
    assert enabled_count == 1
    assert disabled_count == 2

    non_app_rows = [row for row in rows if not row["message_enabled"]]
    assert all(row.get("linked_user_id") is None for row in non_app_rows)


def test_04_non_saferaho_invite_whatsapp_sms_and_mock_log(api_client, mongo_db, scenario):
    token_a = scenario["user_a"]["token"]
    target_contact_id = scenario["a_non_app_contact_ids"][0]

    wa = api_client.post(
        f"{BASE_URL}/api/messages/invite/{target_contact_id}",
        headers=auth_headers(token_a),
        json={"channel": "whatsapp"},
    )
    assert wa.status_code == 200
    wa_data = wa.json()
    assert wa_data["channel"] == "whatsapp"
    assert wa_data["invite_url"].startswith("https://wa.me/")

    sms = api_client.post(
        f"{BASE_URL}/api/messages/invite/{target_contact_id}",
        headers=auth_headers(token_a),
        json={"channel": "sms"},
    )
    assert sms.status_code == 200
    sms_data = sms.json()
    assert sms_data["channel"] == "sms"
    assert sms_data["invite_url"].startswith("sms:")

    logs = list(
        mongo_db.invite_logs.find(
            {
                "user_id": scenario["user_a"]["user_id"],
                "contact_id": target_contact_id,
            },
            {"_id": 0, "channel": 1, "status": 1},
        )
    )
    assert len(logs) >= 2
    channels = {row["channel"] for row in logs}
    statuses = {row["status"] for row in logs}
    assert {"whatsapp", "sms"}.issubset(channels)
    assert "mock_sent" in statuses


def test_05_chat_send_polling_fields_and_status_updates(api_client, scenario):
    token_a = scenario["user_a"]["token"]
    token_b = scenario["user_b"]["token"]

    # B creates reciprocal contact to message A
    b_contact = create_contact(
        api_client,
        token_b,
        "TEST_A_LINKED",
        scenario["user_a"]["phone"],
        "Friend",
        False,
    )
    assert b_contact.status_code == 200
    b_contact_data = b_contact.json()
    scenario["user_b"]["contact_ids"].append(b_contact_data["id"])
    scenario["b_to_a_contact_id"] = b_contact_data["id"]
    assert b_contact_data["message_enabled"] is True

    msg_text = f"TEST_MSG_{uuid.uuid4().hex[:8]}"
    send_a = api_client.post(
        f"{BASE_URL}/api/messages/contact/{scenario['a_to_b_contact_id']}",
        headers=auth_headers(token_a),
        json={"content": msg_text},
    )
    assert send_a.status_code == 200
    sent_data = send_a.json()
    assert sent_data["content"] == msg_text
    assert isinstance(sent_data["timestamp"], str)
    assert sent_data["delivered_status"] is False
    assert sent_data["read_status"] is False

    time.sleep(1)
    b_threads_before = api_client.get(f"{BASE_URL}/api/messages/threads", headers=auth_headers(token_b))
    assert b_threads_before.status_code == 200
    before_rows = b_threads_before.json()
    b_row = next(row for row in before_rows if row["contact_id"] == scenario["b_to_a_contact_id"])
    assert b_row["last_message_content"] == msg_text
    assert b_row["unread_count"] >= 1

    open_b_chat = api_client.get(
        f"{BASE_URL}/api/messages/contact/{scenario['b_to_a_contact_id']}",
        headers=auth_headers(token_b),
    )
    assert open_b_chat.status_code == 200
    b_chat_rows = open_b_chat.json()
    assert any(row["content"] == msg_text for row in b_chat_rows)

    b_threads_after = api_client.get(f"{BASE_URL}/api/messages/threads", headers=auth_headers(token_b))
    assert b_threads_after.status_code == 200
    after_rows = b_threads_after.json()
    b_row_after = next(row for row in after_rows if row["contact_id"] == scenario["b_to_a_contact_id"])
    assert b_row_after["unread_count"] == 0

    a_chat = api_client.get(
        f"{BASE_URL}/api/messages/contact/{scenario['a_to_b_contact_id']}",
        headers=auth_headers(token_a),
    )
    assert a_chat.status_code == 200
    a_chat_rows = a_chat.json()
    a_msg = next(row for row in a_chat_rows if row["content"] == msg_text)
    assert a_msg["delivered_status"] is True
    assert a_msg["read_status"] is True


def test_06_upgrade_premium_and_contact_limit_remains_20(api_client, scenario):
    token_a = scenario["user_a"]["token"]

    order = api_client.post(f"{BASE_URL}/api/subscription/create", headers=auth_headers(token_a))
    assert order.status_code == 200
    order_data = order.json()
    assert order_data["provider"] in {"mock", "razorpay"}

    verify = api_client.post(
        f"{BASE_URL}/api/subscription/verify",
        headers=auth_headers(token_a),
        json={
            "order_id": order_data["order_id"],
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

    existing = api_client.get(f"{BASE_URL}/api/contacts", headers=auth_headers(token_a))
    assert existing.status_code == 200
    existing_count = len(existing.json())

    for index in range(existing_count + 1, 21):
        create = create_contact(
            api_client,
            token_a,
            f"TEST_PREMIUM_{index}",
            f"+9178{str(index).zfill(8)}",
            "Other",
            True,
        )
        assert create.status_code == 200
        scenario["user_a"]["contact_ids"].append(create.json()["id"])

    over = create_contact(api_client, token_a, "TEST_PREMIUM_21", "+917900000001", "Other", True)
    assert over.status_code == 403
    assert "Maximum 20 contacts allowed" in over.json().get("detail", "")


def test_07_no_regression_smoke_mood_checkin_profile(api_client, scenario):
    token_a = scenario["user_a"]["token"]

    checkin = api_client.post(f"{BASE_URL}/api/checkin", headers=auth_headers(token_a))
    assert checkin.status_code == 200
    checkin_data = checkin.json()
    assert isinstance(checkin_data.get("streak_count"), int)

    mood_save = api_client.post(f"{BASE_URL}/api/mood/today", headers=auth_headers(token_a), json={"mood": "happy"})
    assert mood_save.status_code == 200
    assert mood_save.json()["mood"] == "happy"

    mood_today = api_client.get(f"{BASE_URL}/api/mood/today", headers=auth_headers(token_a))
    assert mood_today.status_code == 200
    assert mood_today.json()["mood"] == "happy"

    profile_get = api_client.get(f"{BASE_URL}/api/user/profile", headers=auth_headers(token_a))
    assert profile_get.status_code == 200
    old_name = profile_get.json()["full_name"]

    updated_name = f"{old_name}_P"
    profile_put = api_client.put(
        f"{BASE_URL}/api/user/profile",
        headers=auth_headers(token_a),
        json={"full_name": updated_name},
    )
    assert profile_put.status_code == 200
    assert profile_put.json()["full_name"] == updated_name

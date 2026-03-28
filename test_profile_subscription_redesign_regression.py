import os
import time
from datetime import date, datetime

import pytest
import requests
from dotenv import dotenv_values


# Module: Profile subscription redesign + limit policy regression checks
frontend_env = dotenv_values("/app/frontend/.env")
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL") or frontend_env.get("REACT_APP_BACKEND_URL")


@pytest.fixture(scope="session")
def api_client():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL is missing")
    session = requests.Session()
    session.headers.update({"Content-Type": "application/json"})
    return session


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
    payload = verify.json()
    return {
        "token": payload["token"],
        "user": payload["user"],
        "contact_ids": [],
    }


@pytest.fixture(scope="session")
def scenario(api_client):
    uniq = str(int(time.time() * 1000))[-8:]
    primary_phone = f"+9197{uniq}"
    linked_phone = f"+9198{str(int(uniq) + 1).zfill(8)}"

    data = {
        "primary": signup_mobile_user(api_client, primary_phone, f"TEST_ProfilePrimary_{uniq}"),
        "linked": signup_mobile_user(api_client, linked_phone, f"TEST_ProfileLinked_{uniq}"),
    }

    yield data

    token = data["primary"]["token"]
    for contact_id in data["primary"]["contact_ids"]:
        api_client.delete(f"{BASE_URL}/api/contacts/{contact_id}", headers=auth_headers(token))


# Module: Subscription plan payload and expiry behavior

def test_01_yearly_plan_selected_create_and_verify_updates_profile(api_client, scenario):
    token = scenario["primary"]["token"]

    create = api_client.post(
        f"{BASE_URL}/api/subscription/create",
        headers=auth_headers(token),
        json={"plan_type": "yearly"},
    )
    assert create.status_code == 200
    order = create.json()
    assert order["plan_type"] == "yearly"
    assert order["duration_days"] == 365
    assert order["amount"] == 49900

    verify = api_client.post(
        f"{BASE_URL}/api/subscription/verify",
        headers=auth_headers(token),
        json={
            "order_id": order["order_id"],
            "payment_id": f"mock_payment_{int(time.time())}",
            "signature": "mock_signature",
        },
    )
    assert verify.status_code == 200
    assert "activated" in verify.json().get("message", "").lower()

    profile = api_client.get(f"{BASE_URL}/api/user/profile", headers=auth_headers(token))
    assert profile.status_code == 200
    profile_data = profile.json()
    assert profile_data["is_premium"] is True
    assert profile_data["subscription_plan"] == "yearly"

    expiry = date.fromisoformat(profile_data["subscription_expiry"])
    delta_days = (expiry - datetime.utcnow().date()).days
    assert 364 <= delta_days <= 366


def test_02_monthly_plan_create_verify_sets_around_30_day_expiry(api_client):
    uniq = str(int(time.time() * 1000))[-8:]
    phone = f"+9196{uniq}"
    user = signup_mobile_user(api_client, phone, f"TEST_Monthly_{uniq}")
    token = user["token"]

    create = api_client.post(
        f"{BASE_URL}/api/subscription/create",
        headers=auth_headers(token),
        json={"plan_type": "monthly"},
    )
    assert create.status_code == 200
    order = create.json()
    assert order["plan_type"] == "monthly"
    assert order["duration_days"] == 30
    assert order["amount"] == 9900

    verify = api_client.post(
        f"{BASE_URL}/api/subscription/verify",
        headers=auth_headers(token),
        json={
            "order_id": order["order_id"],
            "payment_id": f"mock_payment_{int(time.time())}",
            "signature": "mock_signature",
        },
    )
    assert verify.status_code == 200

    status = api_client.get(f"{BASE_URL}/api/subscription/status", headers=auth_headers(token))
    assert status.status_code == 200
    status_data = status.json()
    assert status_data["is_premium"] is True
    assert status_data["subscription_plan"] == "monthly"

    expiry = date.fromisoformat(status_data["subscription_expiry"])
    delta_days = (expiry - datetime.utcnow().date()).days
    assert 29 <= delta_days <= 31


# Module: Contact policy regression (free=3, premium unlimited/no hard cap)

def test_03_free_user_contact_limit_blocks_4th(api_client):
    uniq = str(int(time.time() * 1000))[-8:]
    phone = f"+9195{uniq}"
    user = signup_mobile_user(api_client, phone, f"TEST_FreeLimit_{uniq}")
    token = user["token"]

    for idx in range(1, 4):
        create = api_client.post(
            f"{BASE_URL}/api/contacts",
            headers=auth_headers(token),
            json={
                "contact_name": f"TEST_FREE_{idx}",
                "contact_phone": f"+91740{idx}{uniq[0:6]}",
                "relationship": "Friend",
                "whatsapp_enabled": False,
            },
        )
        assert create.status_code == 200

    blocked = api_client.post(
        f"{BASE_URL}/api/contacts",
        headers=auth_headers(token),
        json={
            "contact_name": "TEST_FREE_4",
            "contact_phone": f"+917499{uniq[0:6]}",
            "relationship": "Mother",
            "whatsapp_enabled": False,
        },
    )
    assert blocked.status_code == 403
    assert "Maximum 3 contacts allowed" in blocked.json().get("detail", "")


def test_04_premium_user_can_add_more_than_20_contacts_no_hard_cap(api_client, scenario):
    token = scenario["primary"]["token"]

    contacts_before = api_client.get(f"{BASE_URL}/api/contacts", headers=auth_headers(token))
    assert contacts_before.status_code == 200
    before_count = len(contacts_before.json())

    target_total = 22
    to_create = max(0, target_total - before_count)

    for idx in range(to_create):
        suffix = str(int(time.time() * 1000) + idx)[-8:]
        create = api_client.post(
            f"{BASE_URL}/api/contacts",
            headers=auth_headers(token),
            json={
                "contact_name": f"TEST_PREMIUM_{idx}",
                "contact_phone": f"+9177{suffix}",
                "relationship": "Other",
                "whatsapp_enabled": True,
            },
        )
        assert create.status_code == 200
        scenario["primary"]["contact_ids"].append(create.json()["id"])

    contacts_after = api_client.get(f"{BASE_URL}/api/contacts", headers=auth_headers(token))
    assert contacts_after.status_code == 200
    after_rows = contacts_after.json()
    assert len(after_rows) >= 22


# Module: Profile status fields used by redesigned profile UI

def test_05_subscription_status_endpoint_reflects_active_plan(api_client, scenario):
    token = scenario["primary"]["token"]
    response = api_client.get(f"{BASE_URL}/api/subscription/status", headers=auth_headers(token))
    assert response.status_code == 200
    payload = response.json()
    assert payload["is_premium"] is True
    assert payload["subscription_plan"] in {"monthly", "yearly"}
    assert isinstance(payload["subscription_expiry"], str)


def test_06_mood_and_checkin_history_endpoints_accessible_for_profile_widgets(api_client, scenario):
    token = scenario["primary"]["token"]

    mood_save = api_client.post(f"{BASE_URL}/api/mood/today", headers=auth_headers(token), json={"mood": "happy"})
    assert mood_save.status_code == 200
    assert mood_save.json()["mood"] == "happy"

    mood_history = api_client.get(f"{BASE_URL}/api/mood/history", headers=auth_headers(token))
    assert mood_history.status_code == 200
    mood_rows = mood_history.json()
    assert isinstance(mood_rows, list)

    checkin = api_client.post(f"{BASE_URL}/api/checkin", headers=auth_headers(token))
    assert checkin.status_code == 200

    checkin_history = api_client.get(f"{BASE_URL}/api/checkin/history", headers=auth_headers(token))
    assert checkin_history.status_code == 200
    checkin_rows = checkin_history.json()
    assert isinstance(checkin_rows, list)

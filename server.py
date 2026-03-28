from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional
import asyncio
import hashlib
import hmac
import logging
import os
import random
import re
import secrets
import uuid
from urllib.parse import quote

import requests
from dotenv import load_dotenv
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from motor.motor_asyncio import AsyncIOMotorClient
from passlib.context import CryptContext
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from starlette.middleware.cors import CORSMiddleware
from jose import JWTError, jwt


ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

MONGO_URL = os.environ["MONGO_URL"]
DB_NAME = os.environ["DB_NAME"]
SECRET_KEY = os.environ["SECRET_KEY"]
ALGORITHM = "HS256"
TOKEN_EXPIRE_MINUTES = int(os.environ.get("TOKEN_EXPIRE_MINUTES", "10080"))

TEST_MODE = os.environ.get("TEST_MODE", "true").lower() == "true"

TWILIO_ACCOUNT_SID = os.environ.get("TWILIO_ACCOUNT_SID")
TWILIO_AUTH_TOKEN = os.environ.get("TWILIO_AUTH_TOKEN")
TWILIO_FROM_NUMBER = os.environ.get("TWILIO_FROM_NUMBER")
TWILIO_WHATSAPP_FROM = os.environ.get("TWILIO_WHATSAPP_FROM")

ONESIGNAL_APP_ID = os.environ.get("ONESIGNAL_APP_ID")
ONESIGNAL_API_KEY = os.environ.get("ONESIGNAL_API_KEY")

RAZORPAY_KEY_ID = os.environ.get("RAZORPAY_KEY_ID")
RAZORPAY_KEY_SECRET = os.environ.get("RAZORPAY_KEY_SECRET")
RAZORPAY_WEBHOOK_SECRET = os.environ.get("RAZORPAY_WEBHOOK_SECRET")
APP_PUBLIC_URL = os.environ["APP_PUBLIC_URL"]

client = AsyncIOMotorClient(MONGO_URL)
db = client[DB_NAME]

app = FastAPI(title="SafeRaho API")
api_router = APIRouter(prefix="/api")

security = HTTPBearer(auto_error=False)
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

PHONE_REGEX = re.compile(r"^\+91[6-9]\d{9}$")
RELATIONSHIP_OPTIONS = {"Mother", "Father", "Spouse", "Friend", "Sibling", "Other"}
MAX_FREE_CONTACTS = 3
MESSAGE_RATE_LIMIT_PER_SEC = 5
VALID_MOODS = {"happy", "neutral", "sad", "angry", "tired"}
CONTACT_FETCH_LIMIT = 1000

SUBSCRIPTION_PLANS = {
    "monthly": {"amount": 9900, "duration_days": 30, "label": "Monthly Plan"},
    "yearly": {"amount": 49900, "duration_days": 365, "label": "Yearly Plan"},
}

hourly_task: Optional[asyncio.Task] = None


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def dt_to_iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat()


def parse_iso(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def normalize_phone(phone: str) -> str:
    raw = re.sub(r"\D", "", phone)
    if raw.startswith("91") and len(raw) == 12:
        normalized = f"+{raw}"
    elif len(raw) == 10:
        normalized = f"+91{raw}"
    else:
        normalized = phone.strip()
    if not PHONE_REGEX.match(normalized):
        raise HTTPException(status_code=400, detail="Invalid Indian phone number. Use +91 format.")
    return normalized


def create_access_token(data: dict) -> str:
    payload = data.copy()
    payload.update({"exp": now_utc() + timedelta(minutes=TOKEN_EXPIRE_MINUTES)})
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def format_time_12h(time_value: str) -> str:
    hour, minute = [int(part) for part in time_value.split(":")]
    suffix = "AM" if hour < 12 else "PM"
    adjusted = hour % 12 or 12
    return f"{adjusted:02d}:{minute:02d} {suffix}"


def validate_checkin_time(value: str) -> bool:
    try:
        hour, minute = [int(part) for part in value.split(":")]
        if minute not in {0, 15, 30, 45}:
            return False
        minutes_of_day = hour * 60 + minute
        return minutes_of_day >= 18 * 60 or minutes_of_day <= 2 * 60
    except (TypeError, ValueError):
        return False


def compute_missed_days(last_checkin: Optional[datetime]) -> int:
    if not last_checkin:
        return 0
    elapsed = now_utc() - last_checkin
    if elapsed < timedelta(hours=24):
        return 0
    if elapsed < timedelta(hours=48):
        return 1
    return 2


def ist_date_key(reference: Optional[datetime] = None) -> str:
    base = reference or now_utc()
    return (base + timedelta(hours=5, minutes=30)).date().isoformat()


async def get_contact_linked_user(contact_phone: str, current_user_id: str) -> Optional[dict]:
    return await db.users.find_one(
        {"phone": contact_phone, "user_id": {"$ne": current_user_id}},
        {"_id": 0, "user_id": 1, "full_name": 1, "phone": 1},
    )


async def enrich_contact_for_messaging(contact_doc: dict, current_user_id: str) -> dict:
    linked_user = await get_contact_linked_user(contact_doc["contact_phone"], current_user_id)
    enriched = contact_doc.copy()
    enriched["message_enabled"] = bool(linked_user)
    enriched["linked_user_id"] = linked_user["user_id"] if linked_user else None
    enriched["linked_user_name"] = linked_user["full_name"] if linked_user else None
    return enriched


def contact_avatar_seed(contact_name: str) -> str:
    parts = [part for part in contact_name.strip().split(" ") if part]
    if not parts:
        return "SR"
    if len(parts) == 1:
        return parts[0][:2].upper()
    return f"{parts[0][0]}{parts[1][0]}".upper()


def serialize_message_doc(message_doc: dict) -> dict:
    return {
        "id": message_doc.get("id"),
        "sender_id": message_doc.get("sender_id"),
        "receiver_id": message_doc.get("receiver_id"),
        "content": message_doc.get("message_content") or message_doc.get("content") or "",
        "timestamp": message_doc.get("timestamp"),
        "read_status": bool(message_doc.get("read_status", False)),
        "delivered_status": bool(message_doc.get("delivered_status", False)),
    }


async def enforce_message_rate_limit(user_id: str):
    now = now_utc()
    one_second_ago = dt_to_iso(now - timedelta(seconds=1))
    recent_count = await db.message_rate_limits.count_documents(
        {
            "user_id": user_id,
            "created_at": {"$gte": one_second_ago},
        }
    )

    if recent_count >= MESSAGE_RATE_LIMIT_PER_SEC:
        raise HTTPException(status_code=429, detail="Message rate limit exceeded. Max 5 messages per second.")

    await db.message_rate_limits.insert_one(
        {
            "id": str(uuid.uuid4()),
            "bucket_key": f"{user_id}:{now.timestamp()}:{uuid.uuid4()}",
            "user_id": user_id,
            "created_at": dt_to_iso(now),
        }
    )


def message_history_cutoff(current_user: dict) -> str:
    days = 365 if current_user.get("is_premium") else 30
    return dt_to_iso(now_utc() - timedelta(days=days))


def mood_history_cutoff(current_user: dict) -> str:
    days = 365 if current_user.get("is_premium") else 30
    return dt_to_iso(now_utc() - timedelta(days=days))


async def cleanup_old_message_data():
    retention_cutoff = dt_to_iso(now_utc() - timedelta(days=365))
    rate_limit_cutoff = dt_to_iso(now_utc() - timedelta(days=2))
    await db.messages.delete_many({"timestamp": {"$lt": retention_cutoff}})
    await db.message_rate_limits.delete_many({"created_at": {"$lt": rate_limit_cutoff}})


async def ensure_indexes():
    await db.users.create_index("phone", sparse=True)
    await db.contacts.create_index([("user_id", 1), ("created_at", -1)])
    await db.contacts.create_index([("contact_phone", 1)])
    await db.messages.create_index([("sender_id", 1), ("timestamp", -1)])
    await db.messages.create_index([("receiver_id", 1), ("timestamp", -1)])
    await db.messages.create_index([("timestamp", -1)])
    await db.messages.create_index([("sender_id", 1), ("receiver_id", 1), ("timestamp", -1)])
    await db.message_rate_limits.create_index("bucket_key", unique=True)
    await db.message_rate_limits.create_index([("user_id", 1), ("created_at", -1)])
    await db.message_rate_limits.create_index([("created_at", -1)])
    await db.mood_logs.create_index([("user_id", 1), ("date", -1)], unique=True)
    await db.mood_logs.create_index([("user_id", 1), ("created_at", -1)])
    await db.invite_logs.create_index([("user_id", 1), ("created_at", -1)])


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
):
    if not credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")

    token = credentials.credentials
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = payload.get("sub")
        if not user_id:
            raise HTTPException(status_code=401, detail="Invalid token")
    except JWTError as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired token") from exc

    user = await db.users.find_one({"user_id": user_id}, {"_id": 0})
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return user


def user_public_view(user_doc: dict) -> dict:
    last_checkin = parse_iso(user_doc.get("last_checkin_date"))
    user_doc["consecutive_misses"] = compute_missed_days(last_checkin)
    return {
        "user_id": user_doc["user_id"],
        "full_name": user_doc.get("full_name"),
        "email": user_doc.get("email"),
        "phone": user_doc.get("phone"),
        "preferred_language": user_doc.get("preferred_language", "en"),
        "checkin_time": user_doc.get("checkin_time", "21:00"),
        "last_checkin_date": user_doc.get("last_checkin_date"),
        "consecutive_misses": user_doc.get("consecutive_misses", 0),
        "is_premium": user_doc.get("is_premium", False),
        "subscription_plan": user_doc.get("subscription_plan", "free"),
        "subscription_expiry": user_doc.get("subscription_expiry"),
        "alert_sent": user_doc.get("alert_sent", False),
        "streak_count": user_doc.get("streak_count", 0),
        "notifications_enabled": user_doc.get("notifications_enabled", False),
        "checkin_setup_done": user_doc.get("checkin_setup_done", False),
        "onesignal_subscription_id": user_doc.get("onesignal_subscription_id"),
        "created_at": user_doc.get("created_at"),
        "updated_at": user_doc.get("updated_at"),
    }


class MessageResponse(BaseModel):
    message: str


class UserPublic(BaseModel):
    model_config = ConfigDict(extra="ignore")

    user_id: str
    full_name: str
    email: Optional[str] = None
    phone: Optional[str] = None
    preferred_language: str = "en"
    checkin_time: str = "21:00"
    last_checkin_date: Optional[str] = None
    consecutive_misses: int = 0
    is_premium: bool = False
    subscription_plan: str = "free"
    subscription_expiry: Optional[str] = None
    alert_sent: bool = False
    streak_count: int = 0
    notifications_enabled: bool = False
    checkin_setup_done: bool = False
    onesignal_subscription_id: Optional[str] = None
    created_at: str
    updated_at: str


class AuthResponse(BaseModel):
    token: str
    user: UserPublic


class MobileSignupRequest(BaseModel):
    phone: str


class VerifyOtpRequest(BaseModel):
    phone: str
    otp: str = Field(min_length=6, max_length=6)
    full_name: Optional[str] = None
    preferred_language: str = "en"


class EmailSignupRequest(BaseModel):
    full_name: str = Field(min_length=2)
    email: EmailStr
    password: str = Field(min_length=6)
    preferred_language: str = "en"
    phone: Optional[str] = None


class LoginRequest(BaseModel):
    email: Optional[EmailStr] = None
    password: Optional[str] = None
    phone: Optional[str] = None
    otp: Optional[str] = None


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = None
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    notifications_enabled: Optional[bool] = None
    checkin_setup_done: Optional[bool] = None


class CheckinTimeUpdateRequest(BaseModel):
    checkin_time: str


class LanguageUpdateRequest(BaseModel):
    preferred_language: str


class ContactCreateRequest(BaseModel):
    contact_name: str = Field(min_length=2)
    contact_phone: str
    relationship: str
    whatsapp_enabled: bool = False


class ContactUpdateRequest(BaseModel):
    contact_name: Optional[str] = None
    contact_phone: Optional[str] = None
    relationship: Optional[str] = None
    whatsapp_enabled: Optional[bool] = None


class ContactResponse(BaseModel):
    id: str
    user_id: str
    contact_name: str
    contact_phone: str
    relationship: str
    whatsapp_enabled: bool
    created_at: str
    message_enabled: bool = False
    linked_user_id: Optional[str] = None
    linked_user_name: Optional[str] = None


class MessageCreateRequest(BaseModel):
    content: str = Field(min_length=1, max_length=1000)


class ChatMessageResponse(BaseModel):
    id: str
    sender_id: str
    receiver_id: str
    content: str
    timestamp: str
    read_status: bool = False
    delivered_status: bool = False


class ChatThreadResponse(BaseModel):
    contact_id: str
    contact_name: str
    contact_phone: str
    linked_user_id: Optional[str] = None
    linked_user_name: Optional[str] = None
    avatar_seed: str
    message_enabled: bool = False
    last_message_content: Optional[str] = None
    last_message_timestamp: Optional[str] = None
    unread_count: int = 0


class InviteActionRequest(BaseModel):
    channel: str


class InviteActionResponse(BaseModel):
    message: str
    invite_url: str
    channel: str


class CheckinResponse(BaseModel):
    message: str
    streak_count: int
    last_checkin_date: str
    next_reminder: str


class CheckinLogResponse(BaseModel):
    log_id: str
    user_id: str
    checkin_time: str
    status: str
    ip_address: Optional[str] = None
    created_at: str


class SubscriptionCreateRequest(BaseModel):
    plan_type: str = "yearly"


class SubscriptionCreateResponse(BaseModel):
    order_id: str
    amount: int
    currency: str
    provider: str
    plan_type: str
    duration_days: int
    test_mode: bool


class SubscriptionVerifyRequest(BaseModel):
    order_id: str
    payment_id: str
    signature: Optional[str] = None


class NotificationRegisterRequest(BaseModel):
    subscription_id: str


class PushSendRequest(BaseModel):
    title: str
    body: str


class SimulateMissRequest(BaseModel):
    hours_ago: int = 49


class MoodCreateRequest(BaseModel):
    mood: str


class MoodTodayResponse(BaseModel):
    date: str
    mood: Optional[str] = None
    created_at: Optional[str] = None


class MoodLogResponse(BaseModel):
    id: str
    user_id: str
    date: str
    mood: str
    created_at: str


async def send_twilio_message(to_phone: str, message: str, alert_type: str):
    if TEST_MODE:
        logger.info("[TEST_MODE] %s alert to %s :: %s", alert_type, to_phone, message)
        return "sent", "test-mode"

    if not TWILIO_ACCOUNT_SID or not TWILIO_AUTH_TOKEN:
        return "failed", "twilio credentials missing"

    from_number = TWILIO_FROM_NUMBER if alert_type == "sms" else TWILIO_WHATSAPP_FROM
    if not from_number:
        return "failed", "sender number missing"

    destination = to_phone if alert_type == "sms" else f"whatsapp:{to_phone}"
    endpoint = f"https://api.twilio.com/2010-04-01/Accounts/{TWILIO_ACCOUNT_SID}/Messages.json"

    try:
        response = requests.post(
            endpoint,
            data={"To": destination, "From": from_number, "Body": message},
            auth=(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN),
            timeout=20,
        )
        response.raise_for_status()
        return "sent", "ok"
    except requests.RequestException as exc:
        return "failed", str(exc)


async def send_twilio_with_retry(to_phone: str, message: str, alert_type: str):
    reason = "unknown"
    for attempt in range(3):
        status_text, reason = await send_twilio_message(to_phone, message, alert_type)
        if status_text == "sent":
            return status_text, reason
        await asyncio.sleep(2**attempt)
    return "failed", reason


async def send_push_notification(user_doc: dict, title: str, body: str):
    if TEST_MODE:
        logger.info("[TEST_MODE] push to %s :: %s", user_doc["user_id"], title)
        return "sent"

    subscription_id = user_doc.get("onesignal_subscription_id")
    if not ONESIGNAL_APP_ID or not ONESIGNAL_API_KEY or not subscription_id:
        return "failed"

    payload = {
        "app_id": ONESIGNAL_APP_ID,
        "target_channel": "push",
        "include_subscription_ids": [subscription_id],
        "headings": {"en": title},
        "contents": {"en": body},
    }

    try:
        response = requests.post(
            "https://api.onesignal.com/notifications",
            headers={
                "Authorization": f"Key {ONESIGNAL_API_KEY}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=20,
        )
        response.raise_for_status()
        return "sent"
    except requests.RequestException:
        return "failed"


async def maybe_send_daily_reminders(user_doc: dict):
    subscription_id = user_doc.get("onesignal_subscription_id")
    if not subscription_id:
        return

    now = now_utc()
    last_checkin = parse_iso(user_doc.get("last_checkin_date"))
    checkin_time = user_doc.get("checkin_time", "21:00")
    hour, minute = [int(part) for part in checkin_time.split(":")]

    ist_now = now + timedelta(hours=5, minutes=30)
    scheduled = ist_now.replace(hour=hour, minute=minute, second=0, microsecond=0)

    checked_in_today = bool(last_checkin and (last_checkin + timedelta(hours=5, minutes=30)).date() == ist_now.date())
    if checked_in_today:
        return

    reminder_meta = user_doc.get("reminder_meta", {})
    date_key = ist_now.date().isoformat()

    if scheduled <= ist_now < scheduled + timedelta(hours=1):
        if reminder_meta.get("daily") != date_key:
            await send_push_notification(
                user_doc,
                "SafeRaho Reminder",
                "Time for your daily check-in. Press to confirm you're safe.",
            )
            await db.users.update_one(
                {"user_id": user_doc["user_id"]},
                {"$set": {"reminder_meta.daily": date_key, "updated_at": dt_to_iso(now_utc())}},
            )

    late_window_start = scheduled + timedelta(hours=2)
    late_window_end = late_window_start + timedelta(hours=1)
    if late_window_start <= ist_now < late_window_end:
        if reminder_meta.get("missed") != date_key:
            await send_push_notification(
                user_doc,
                "⚠️ You missed your check-in!",
                "Please check in now, or your family will be alerted in 24 hours.",
            )
            await db.users.update_one(
                {"user_id": user_doc["user_id"]},
                {"$set": {"reminder_meta.missed": date_key, "updated_at": dt_to_iso(now_utc())}},
            )


async def trigger_emergency_alert(user_doc: dict):
    contacts = await db.contacts.find({"user_id": user_doc["user_id"]}, {"_id": 0}).to_list(CONTACT_FETCH_LIMIT)
    if not contacts:
        await db.users.update_one(
            {"user_id": user_doc["user_id"]},
            {
                "$set": {
                    "alert_sent": True,
                    "consecutive_misses": 2,
                    "updated_at": dt_to_iso(now_utc()),
                }
            },
        )
        return

    for contact in contacts:
        message = (
            f"🚨 SAFERAHO ALERT: {user_doc['full_name']} has not checked in for 48 hours. "
            "Please check on them immediately. Reply SAFE to this SMS to acknowledge."
        )
        sms_status, sms_reason = await send_twilio_with_retry(contact["contact_phone"], message, "sms")
        await db.alerts_log.insert_one(
            {
                "alert_id": str(uuid.uuid4()),
                "user_id": user_doc["user_id"],
                "contact_id": contact["id"],
                "alert_type": "sms",
                "sent_at": dt_to_iso(now_utc()),
                "status": sms_status,
                "message_content": message,
                "failure_reason": sms_reason,
            }
        )

        if contact.get("whatsapp_enabled") and user_doc.get("is_premium"):
            wa_status, wa_reason = await send_twilio_with_retry(contact["contact_phone"], message, "whatsapp")
            await db.alerts_log.insert_one(
                {
                    "alert_id": str(uuid.uuid4()),
                    "user_id": user_doc["user_id"],
                    "contact_id": contact["id"],
                    "alert_type": "whatsapp",
                    "sent_at": dt_to_iso(now_utc()),
                    "status": wa_status,
                    "message_content": message,
                    "failure_reason": wa_reason,
                }
            )

    await db.checkin_logs.insert_one(
        {
            "log_id": str(uuid.uuid4()),
            "user_id": user_doc["user_id"],
            "checkin_time": dt_to_iso(now_utc()),
            "status": "alert_sent",
            "ip_address": None,
            "created_at": dt_to_iso(now_utc()),
        }
    )
    await db.users.update_one(
        {"user_id": user_doc["user_id"]},
        {
            "$set": {
                "alert_sent": True,
                "consecutive_misses": 2,
                "updated_at": dt_to_iso(now_utc()),
            }
        },
    )


async def run_hourly_checks():
    await cleanup_old_message_data()
    users = await db.users.find({}, {"_id": 0}).to_list(5000)
    threshold = now_utc() - timedelta(hours=48)

    for user_doc in users:
        last_checkin = parse_iso(user_doc.get("last_checkin_date"))
        missed_days = compute_missed_days(last_checkin)
        await db.users.update_one(
            {"user_id": user_doc["user_id"]},
            {"$set": {"consecutive_misses": missed_days, "updated_at": dt_to_iso(now_utc())}},
        )

        if last_checkin and last_checkin < threshold and not user_doc.get("alert_sent", False):
            await trigger_emergency_alert(user_doc)

        await maybe_send_daily_reminders(user_doc)


async def hourly_worker():
    while True:
        try:
            await run_hourly_checks()
        except Exception as exc:  # noqa: BLE001
            logger.exception("Hourly safety check failed: %s", exc)
        await asyncio.sleep(3600)


@api_router.get("/")
async def root():
    return {"message": "SafeRaho API is running", "test_mode": TEST_MODE}


@api_router.post("/auth/signup-mobile")
async def signup_mobile(payload: MobileSignupRequest):
    phone = normalize_phone(payload.phone)
    one_hour_ago = dt_to_iso(now_utc() - timedelta(hours=1))
    attempts = await db.otp_events.count_documents({"phone": phone, "created_at": {"$gte": one_hour_ago}})

    if attempts >= 3:
        raise HTTPException(status_code=429, detail="Too many OTP requests. Try again in 1 hour.")

    otp_code = "123456" if TEST_MODE else f"{random.randint(100000, 999999)}"
    expires_at = dt_to_iso(now_utc() + timedelta(minutes=10))

    await db.otp_store.update_one(
        {"phone": phone},
        {
            "$set": {
                "phone": phone,
                "code": otp_code,
                "expires_at": expires_at,
                "updated_at": dt_to_iso(now_utc()),
            }
        },
        upsert=True,
    )
    await db.otp_events.insert_one({"id": str(uuid.uuid4()), "phone": phone, "created_at": dt_to_iso(now_utc())})

    if not TEST_MODE:
        message = f"Your SafeRaho OTP is {otp_code}. It expires in 10 minutes."
        await send_twilio_with_retry(phone, message, "sms")

    return {
        "message": "OTP sent successfully",
        "expires_in_seconds": 600,
        "test_otp": otp_code if TEST_MODE else None,
    }


@api_router.post("/auth/verify-otp", response_model=AuthResponse)
async def verify_otp(payload: VerifyOtpRequest):
    phone = normalize_phone(payload.phone)
    otp_record = await db.otp_store.find_one({"phone": phone}, {"_id": 0})
    if not otp_record:
        raise HTTPException(status_code=400, detail="OTP not found. Please request again.")

    expires_at = parse_iso(otp_record.get("expires_at"))
    if not expires_at or now_utc() > expires_at:
        raise HTTPException(status_code=400, detail="OTP expired. Please request again.")

    if otp_record.get("code") != payload.otp:
        raise HTTPException(status_code=400, detail="Invalid OTP")

    existing_user = await db.users.find_one({"phone": phone}, {"_id": 0})
    if existing_user:
        user_doc = existing_user
        updates = {"updated_at": dt_to_iso(now_utc())}
        if payload.full_name and payload.full_name.strip():
            updates["full_name"] = payload.full_name.strip()
        if payload.preferred_language in {"en", "hi"}:
            updates["preferred_language"] = payload.preferred_language
        if updates:
            await db.users.update_one({"user_id": existing_user["user_id"]}, {"$set": updates})
            user_doc = await db.users.find_one({"user_id": existing_user["user_id"]}, {"_id": 0})
    else:
        if not payload.full_name or not payload.full_name.strip():
            raise HTTPException(status_code=400, detail="Full name is required for new users")

        user_doc = {
            "user_id": str(uuid.uuid4()),
            "full_name": payload.full_name.strip(),
            "email": None,
            "phone": phone,
            "password_hash": None,
            "preferred_language": payload.preferred_language if payload.preferred_language in {"en", "hi"} else "en",
            "checkin_time": "21:00",
            "last_checkin_date": None,
            "consecutive_misses": 0,
            "is_premium": False,
            "subscription_plan": "free",
            "subscription_expiry": None,
            "alert_sent": False,
            "streak_count": 0,
            "notifications_enabled": False,
            "checkin_setup_done": False,
            "onesignal_subscription_id": None,
            "reminder_meta": {},
            "created_at": dt_to_iso(now_utc()),
            "updated_at": dt_to_iso(now_utc()),
        }
        await db.users.insert_one(user_doc)

    await db.otp_store.delete_one({"phone": phone})

    token = create_access_token({"sub": user_doc["user_id"]})
    return AuthResponse(token=token, user=UserPublic(**user_public_view(user_doc)))


@api_router.post("/auth/signup-email", response_model=AuthResponse)
async def signup_email(payload: EmailSignupRequest):
    email = payload.email.lower().strip()
    existing_email = await db.users.find_one({"email": email}, {"_id": 0})
    if existing_email:
        raise HTTPException(status_code=400, detail="Email already registered")

    normalized_phone = None
    if payload.phone:
        normalized_phone = normalize_phone(payload.phone)
        existing_phone = await db.users.find_one({"phone": normalized_phone}, {"_id": 0})
        if existing_phone:
            raise HTTPException(status_code=400, detail="Phone already registered")

    user_doc = {
        "user_id": str(uuid.uuid4()),
        "full_name": payload.full_name.strip(),
        "email": email,
        "phone": normalized_phone,
        "password_hash": hash_password(payload.password),
        "preferred_language": payload.preferred_language if payload.preferred_language in {"en", "hi"} else "en",
        "checkin_time": "21:00",
        "last_checkin_date": None,
        "consecutive_misses": 0,
        "is_premium": False,
        "subscription_plan": "free",
        "subscription_expiry": None,
        "alert_sent": False,
        "streak_count": 0,
        "notifications_enabled": False,
        "checkin_setup_done": False,
        "onesignal_subscription_id": None,
        "reminder_meta": {},
        "created_at": dt_to_iso(now_utc()),
        "updated_at": dt_to_iso(now_utc()),
    }
    await db.users.insert_one(user_doc)

    token = create_access_token({"sub": user_doc["user_id"]})
    return AuthResponse(token=token, user=UserPublic(**user_public_view(user_doc)))


@api_router.post("/auth/login", response_model=AuthResponse)
async def login(payload: LoginRequest):
    user_doc = None

    if payload.email and payload.password:
        user_doc = await db.users.find_one({"email": payload.email.lower().strip()}, {"_id": 0})
        if not user_doc or not user_doc.get("password_hash"):
            raise HTTPException(status_code=401, detail="Invalid credentials")
        if not verify_password(payload.password, user_doc["password_hash"]):
            raise HTTPException(status_code=401, detail="Invalid credentials")

    elif payload.phone and payload.otp:
        phone = normalize_phone(payload.phone)
        otp_record = await db.otp_store.find_one({"phone": phone}, {"_id": 0})
        if not otp_record:
            raise HTTPException(status_code=400, detail="OTP not found. Please request again.")
        expires_at = parse_iso(otp_record.get("expires_at"))
        if not expires_at or now_utc() > expires_at or otp_record.get("code") != payload.otp:
            raise HTTPException(status_code=401, detail="Invalid OTP")

        user_doc = await db.users.find_one({"phone": phone}, {"_id": 0})
        if not user_doc:
            raise HTTPException(status_code=404, detail="No account found with this mobile number")
        await db.otp_store.delete_one({"phone": phone})
    else:
        raise HTTPException(status_code=400, detail="Use email+password or phone+otp")

    token = create_access_token({"sub": user_doc["user_id"]})
    return AuthResponse(token=token, user=UserPublic(**user_public_view(user_doc)))


@api_router.post("/auth/logout", response_model=MessageResponse)
async def logout(_: dict = Depends(get_current_user)):
    return MessageResponse(message="Logged out successfully")


@api_router.get("/user/profile", response_model=UserPublic)
async def get_profile(current_user: dict = Depends(get_current_user)):
    refreshed_user = await db.users.find_one({"user_id": current_user["user_id"]}, {"_id": 0})
    return UserPublic(**user_public_view(refreshed_user))


@api_router.put("/user/profile", response_model=UserPublic)
async def update_profile(payload: ProfileUpdateRequest, current_user: dict = Depends(get_current_user)):
    updates = {}

    if payload.full_name is not None:
        if len(payload.full_name.strip()) < 2:
            raise HTTPException(status_code=400, detail="Full name is too short")
        updates["full_name"] = payload.full_name.strip()

    if payload.email is not None:
        email = payload.email.lower().strip()
        email_owner = await db.users.find_one({"email": email}, {"_id": 0})
        if email_owner and email_owner["user_id"] != current_user["user_id"]:
            raise HTTPException(status_code=400, detail="Email already used by another account")
        updates["email"] = email

    if payload.phone is not None:
        normalized_phone = normalize_phone(payload.phone)
        phone_owner = await db.users.find_one({"phone": normalized_phone}, {"_id": 0})
        if phone_owner and phone_owner["user_id"] != current_user["user_id"]:
            raise HTTPException(status_code=400, detail="Phone already used by another account")
        updates["phone"] = normalized_phone

    if payload.notifications_enabled is not None:
        updates["notifications_enabled"] = payload.notifications_enabled

    if payload.checkin_setup_done is not None:
        updates["checkin_setup_done"] = payload.checkin_setup_done

    if updates:
        updates["updated_at"] = dt_to_iso(now_utc())
        await db.users.update_one({"user_id": current_user["user_id"]}, {"$set": updates})

    refreshed_user = await db.users.find_one({"user_id": current_user["user_id"]}, {"_id": 0})
    return UserPublic(**user_public_view(refreshed_user))


@api_router.put("/user/checkin-time", response_model=UserPublic)
async def update_checkin_time(payload: CheckinTimeUpdateRequest, current_user: dict = Depends(get_current_user)):
    if not current_user.get("is_premium"):
        raise HTTPException(status_code=403, detail="Custom check-in time is a premium feature")

    if not validate_checkin_time(payload.checkin_time):
        raise HTTPException(status_code=400, detail="Invalid check-in time. Use 15-min intervals from 6 PM to 2 AM")

    await db.users.update_one(
        {"user_id": current_user["user_id"]},
        {
            "$set": {
                "checkin_time": payload.checkin_time,
                "checkin_setup_done": True,
                "updated_at": dt_to_iso(now_utc()),
            }
        },
    )
    refreshed_user = await db.users.find_one({"user_id": current_user["user_id"]}, {"_id": 0})
    return UserPublic(**user_public_view(refreshed_user))


@api_router.put("/user/language", response_model=UserPublic)
async def update_language(payload: LanguageUpdateRequest, current_user: dict = Depends(get_current_user)):
    if payload.preferred_language not in {"en", "hi"}:
        raise HTTPException(status_code=400, detail="Language must be en or hi")

    await db.users.update_one(
        {"user_id": current_user["user_id"]},
        {"$set": {"preferred_language": payload.preferred_language, "updated_at": dt_to_iso(now_utc())}},
    )
    refreshed_user = await db.users.find_one({"user_id": current_user["user_id"]}, {"_id": 0})
    return UserPublic(**user_public_view(refreshed_user))


@api_router.get("/contacts", response_model=list[ContactResponse])
async def get_contacts(current_user: dict = Depends(get_current_user)):
    contacts = await db.contacts.find({"user_id": current_user["user_id"]}, {"_id": 0}).to_list(CONTACT_FETCH_LIMIT)
    enriched_contacts = [await enrich_contact_for_messaging(contact, current_user["user_id"]) for contact in contacts]
    return [ContactResponse(**contact) for contact in enriched_contacts]


@api_router.post("/contacts", response_model=ContactResponse)
async def add_contact(payload: ContactCreateRequest, current_user: dict = Depends(get_current_user)):
    if payload.relationship not in RELATIONSHIP_OPTIONS:
        raise HTTPException(status_code=400, detail="Invalid relationship value")

    normalized_phone = normalize_phone(payload.contact_phone)
    existing_contacts = await db.contacts.find({"user_id": current_user["user_id"]}, {"_id": 0}).to_list(CONTACT_FETCH_LIMIT)

    max_allowed = None if current_user.get("is_premium") else MAX_FREE_CONTACTS
    if max_allowed is not None and len(existing_contacts) >= max_allowed:
        raise HTTPException(status_code=403, detail=f"Maximum {max_allowed} contacts allowed for your plan")

    contact_doc = {
        "id": str(uuid.uuid4()),
        "user_id": current_user["user_id"],
        "contact_name": payload.contact_name.strip(),
        "contact_phone": normalized_phone,
        "relationship": payload.relationship,
        "whatsapp_enabled": bool(payload.whatsapp_enabled and current_user.get("is_premium")),
        "created_at": dt_to_iso(now_utc()),
    }
    await db.contacts.insert_one(contact_doc)
    enriched_contact = await enrich_contact_for_messaging(contact_doc, current_user["user_id"])
    return ContactResponse(**enriched_contact)


@api_router.put("/contacts/{contact_id}", response_model=ContactResponse)
async def update_contact(contact_id: str, payload: ContactUpdateRequest, current_user: dict = Depends(get_current_user)):
    contact_doc = await db.contacts.find_one({"id": contact_id, "user_id": current_user["user_id"]}, {"_id": 0})
    if not contact_doc:
        raise HTTPException(status_code=404, detail="Contact not found")

    updates = {}
    if payload.contact_name is not None:
        updates["contact_name"] = payload.contact_name.strip()
    if payload.contact_phone is not None:
        updates["contact_phone"] = normalize_phone(payload.contact_phone)
    if payload.relationship is not None:
        if payload.relationship not in RELATIONSHIP_OPTIONS:
            raise HTTPException(status_code=400, detail="Invalid relationship value")
        updates["relationship"] = payload.relationship
    if payload.whatsapp_enabled is not None:
        updates["whatsapp_enabled"] = bool(payload.whatsapp_enabled and current_user.get("is_premium"))

    if updates:
        await db.contacts.update_one({"id": contact_id, "user_id": current_user["user_id"]}, {"$set": updates})

    refreshed = await db.contacts.find_one({"id": contact_id, "user_id": current_user["user_id"]}, {"_id": 0})
    enriched_refreshed = await enrich_contact_for_messaging(refreshed, current_user["user_id"])
    return ContactResponse(**enriched_refreshed)


@api_router.delete("/contacts/{contact_id}", response_model=MessageResponse)
async def delete_contact(contact_id: str, current_user: dict = Depends(get_current_user)):
    result = await db.contacts.delete_one({"id": contact_id, "user_id": current_user["user_id"]})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Contact not found")
    return MessageResponse(message="Contact deleted")


@api_router.get("/messages/threads", response_model=list[ChatThreadResponse])
async def get_message_threads(current_user: dict = Depends(get_current_user)):
    contacts = await db.contacts.find({"user_id": current_user["user_id"]}, {"_id": 0}).to_list(CONTACT_FETCH_LIMIT)
    cutoff = message_history_cutoff(current_user)

    threads = []
    for contact in contacts:
        enriched = await enrich_contact_for_messaging(contact, current_user["user_id"])
        linked_user_id = enriched.get("linked_user_id")

        latest = None
        unread_count = 0
        if linked_user_id:
            last_message = (
                await db.messages.find(
                    {
                        "timestamp": {"$gte": cutoff},
                        "$or": [
                            {"sender_id": current_user["user_id"], "receiver_id": linked_user_id},
                            {"sender_id": linked_user_id, "receiver_id": current_user["user_id"]},
                        ],
                    },
                    {"_id": 0},
                )
                .sort("timestamp", -1)
                .to_list(1)
            )
            latest = last_message[0] if last_message else None
            unread_count = await db.messages.count_documents(
                {
                    "timestamp": {"$gte": cutoff},
                    "sender_id": linked_user_id,
                    "receiver_id": current_user["user_id"],
                    "$or": [{"read_status": False}, {"read_status": {"$exists": False}}],
                }
            )

        latest_payload = serialize_message_doc(latest) if latest else None
        threads.append(
            ChatThreadResponse(
                contact_id=enriched["id"],
                contact_name=enriched["contact_name"],
                contact_phone=enriched["contact_phone"],
                linked_user_id=linked_user_id,
                linked_user_name=enriched.get("linked_user_name"),
                avatar_seed=contact_avatar_seed(enriched["contact_name"]),
                message_enabled=bool(linked_user_id),
                last_message_content=latest_payload.get("content") if latest_payload else None,
                last_message_timestamp=latest_payload.get("timestamp") if latest_payload else None,
                unread_count=unread_count,
            )
        )

    threads.sort(key=lambda item: (item.message_enabled, item.last_message_timestamp or ""), reverse=True)
    return threads


async def resolve_chat_target(contact_id: str, current_user_id: str) -> tuple[dict, dict]:
    contact_doc = await db.contacts.find_one({"id": contact_id, "user_id": current_user_id}, {"_id": 0})
    if not contact_doc:
        raise HTTPException(status_code=404, detail="Contact not found")

    linked_user = await get_contact_linked_user(contact_doc["contact_phone"], current_user_id)
    if not linked_user:
        raise HTTPException(status_code=400, detail="This contact is not available on SafeRaho messaging yet")
    return contact_doc, linked_user


@api_router.get("/messages/contact/{contact_id}", response_model=list[ChatMessageResponse])
async def get_contact_messages(contact_id: str, current_user: dict = Depends(get_current_user)):
    _, linked_user = await resolve_chat_target(contact_id, current_user["user_id"])
    cutoff = message_history_cutoff(current_user)

    await db.messages.update_many(
        {
            "timestamp": {"$gte": cutoff},
            "sender_id": linked_user["user_id"],
            "receiver_id": current_user["user_id"],
            "$or": [
                {"read_status": False},
                {"read_status": {"$exists": False}},
                {"delivered_status": False},
                {"delivered_status": {"$exists": False}},
            ],
        },
        {
            "$set": {
                "read_status": True,
                "delivered_status": True,
                "read_at": dt_to_iso(now_utc()),
            }
        },
    )

    messages = (
        await db.messages.find(
            {
                "timestamp": {"$gte": cutoff},
                "$or": [
                    {"sender_id": current_user["user_id"], "receiver_id": linked_user["user_id"]},
                    {"sender_id": linked_user["user_id"], "receiver_id": current_user["user_id"]},
                ],
            },
            {"_id": 0},
        )
        .sort("timestamp", 1)
        .to_list(2000)
    )
    return [ChatMessageResponse(**serialize_message_doc(message)) for message in messages]


@api_router.post("/messages/contact/{contact_id}", response_model=ChatMessageResponse)
async def send_contact_message(contact_id: str, payload: MessageCreateRequest, current_user: dict = Depends(get_current_user)):
    _, linked_user = await resolve_chat_target(contact_id, current_user["user_id"])
    await enforce_message_rate_limit(current_user["user_id"])

    message_content = payload.content.strip()
    if not message_content:
        raise HTTPException(status_code=400, detail="Message content cannot be empty")

    message_doc = {
        "id": str(uuid.uuid4()),
        "sender_id": current_user["user_id"],
        "receiver_id": linked_user["user_id"],
        "message_content": message_content,
        "timestamp": dt_to_iso(now_utc()),
        "read_status": False,
        "delivered_status": False,
    }
    await db.messages.insert_one(message_doc)
    return ChatMessageResponse(**serialize_message_doc(message_doc))


@api_router.post("/messages/invite/{contact_id}", response_model=InviteActionResponse)
async def invite_contact(contact_id: str, payload: InviteActionRequest, current_user: dict = Depends(get_current_user)):
    contact_doc = await db.contacts.find_one({"id": contact_id, "user_id": current_user["user_id"]}, {"_id": 0})
    if not contact_doc:
        raise HTTPException(status_code=404, detail="Contact not found")

    linked_user = await get_contact_linked_user(contact_doc["contact_phone"], current_user["user_id"])
    if linked_user:
        raise HTTPException(status_code=400, detail="Contact is already on SafeRaho")

    channel = payload.channel.strip().lower()
    if channel not in {"whatsapp", "sms"}:
        raise HTTPException(status_code=400, detail="Channel must be whatsapp or sms")

    app_link = APP_PUBLIC_URL
    invite_text = (
        f"Hi {contact_doc['contact_name']}, join me on SafeRaho for daily safety check-ins and secure chat. "
        f"Install here: {app_link}"
    )
    encoded_text = quote(invite_text)
    digits = re.sub(r"\D", "", contact_doc["contact_phone"])
    invite_url = (
        f"https://wa.me/{digits}?text={encoded_text}"
        if channel == "whatsapp"
        else f"sms:{contact_doc['contact_phone']}?body={encoded_text}"
    )

    await db.invite_logs.insert_one(
        {
            "id": str(uuid.uuid4()),
            "user_id": current_user["user_id"],
            "contact_id": contact_doc["id"],
            "contact_phone": contact_doc["contact_phone"],
            "channel": channel,
            "message_content": invite_text,
            "status": "mock_sent" if TEST_MODE else "sent",
            "created_at": dt_to_iso(now_utc()),
        }
    )

    return InviteActionResponse(
        message="Invite prepared successfully",
        invite_url=invite_url,
        channel=channel,
    )


@api_router.post("/mood/today", response_model=MoodLogResponse)
async def save_today_mood(payload: MoodCreateRequest, current_user: dict = Depends(get_current_user)):
    mood_value = payload.mood.strip().lower()
    if mood_value not in VALID_MOODS:
        raise HTTPException(status_code=400, detail="Invalid mood value")

    today_key = ist_date_key()
    now_iso = dt_to_iso(now_utc())
    mood_id = str(uuid.uuid4())

    await db.mood_logs.update_one(
        {"user_id": current_user["user_id"], "date": today_key},
        {
            "$set": {
                "mood": mood_value,
                "updated_at": now_iso,
            },
            "$setOnInsert": {
                "id": mood_id,
                "user_id": current_user["user_id"],
                "date": today_key,
                "created_at": now_iso,
            },
        },
        upsert=True,
    )

    mood_doc = await db.mood_logs.find_one(
        {"user_id": current_user["user_id"], "date": today_key},
        {"_id": 0, "id": 1, "user_id": 1, "date": 1, "mood": 1, "created_at": 1},
    )
    return MoodLogResponse(**mood_doc)


@api_router.get("/mood/today", response_model=MoodTodayResponse)
async def get_today_mood(current_user: dict = Depends(get_current_user)):
    today_key = ist_date_key()
    mood_doc = await db.mood_logs.find_one(
        {"user_id": current_user["user_id"], "date": today_key},
        {"_id": 0, "mood": 1, "created_at": 1},
    )
    if not mood_doc:
        return MoodTodayResponse(date=today_key, mood=None, created_at=None)
    return MoodTodayResponse(date=today_key, mood=mood_doc.get("mood"), created_at=mood_doc.get("created_at"))


@api_router.get("/mood/history", response_model=list[MoodLogResponse])
async def get_mood_history(current_user: dict = Depends(get_current_user)):
    start_date = mood_history_cutoff(current_user)
    logs = (
        await db.mood_logs.find(
            {"user_id": current_user["user_id"], "created_at": {"$gte": start_date}},
            {"_id": 0, "id": 1, "user_id": 1, "date": 1, "mood": 1, "created_at": 1},
        )
        .sort("date", -1)
        .to_list(400)
    )
    return [MoodLogResponse(**log) for log in logs]


@api_router.post("/checkin", response_model=CheckinResponse)
async def checkin(request: Request, current_user: dict = Depends(get_current_user)):
    now = now_utc()
    last_checkin = parse_iso(current_user.get("last_checkin_date"))
    previous_streak = current_user.get("streak_count", 0)

    if last_checkin and now - last_checkin <= timedelta(hours=36):
        streak = previous_streak + 1
    else:
        streak = 1

    now_iso = dt_to_iso(now)
    await db.users.update_one(
        {"user_id": current_user["user_id"]},
        {
            "$set": {
                "last_checkin_date": now_iso,
                "consecutive_misses": 0,
                "alert_sent": False,
                "streak_count": streak,
                "updated_at": now_iso,
            }
        },
    )

    log_doc = {
        "log_id": str(uuid.uuid4()),
        "user_id": current_user["user_id"],
        "checkin_time": now_iso,
        "status": "safe",
        "ip_address": request.client.host if request.client else None,
        "created_at": now_iso,
    }
    await db.checkin_logs.insert_one(log_doc)

    return CheckinResponse(
        message=f"Recorded! See you tomorrow at {format_time_12h(current_user.get('checkin_time', '21:00'))}",
        streak_count=streak,
        last_checkin_date=now_iso,
        next_reminder=current_user.get("checkin_time", "21:00"),
    )


@api_router.get("/checkin/history", response_model=list[CheckinLogResponse])
async def checkin_history(current_user: dict = Depends(get_current_user)):
    days = 365 if current_user.get("is_premium") else 30
    start_date = dt_to_iso(now_utc() - timedelta(days=days))
    logs = (
        await db.checkin_logs.find(
            {"user_id": current_user["user_id"], "created_at": {"$gte": start_date}},
            {"_id": 0},
        )
        .sort("created_at", -1)
        .to_list(500)
    )
    return [CheckinLogResponse(**log) for log in logs]


@api_router.post("/subscription/create", response_model=SubscriptionCreateResponse)
async def create_subscription_order(payload: SubscriptionCreateRequest, current_user: dict = Depends(get_current_user)):
    plan_type = payload.plan_type.strip().lower()
    plan_info = SUBSCRIPTION_PLANS.get(plan_type)
    if not plan_info:
        raise HTTPException(status_code=400, detail="Invalid plan type. Use monthly or yearly")

    amount = plan_info["amount"]
    duration_days = plan_info["duration_days"]
    currency = "INR"

    if TEST_MODE:
        order_id = f"order_mock_{secrets.token_hex(6)}"
        provider = "mock"
    else:
        if not RAZORPAY_KEY_ID or not RAZORPAY_KEY_SECRET:
            raise HTTPException(status_code=500, detail="Razorpay credentials missing")

        receipt = f"sr_{current_user['user_id'][:8]}_{int(now_utc().timestamp())}"
        try:
            response = requests.post(
                "https://api.razorpay.com/v1/orders",
                auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET),
                json={
                    "amount": amount,
                    "currency": currency,
                    "receipt": receipt[:40],
                    "payment_capture": 1,
                },
                timeout=20,
            )
            response.raise_for_status()
            order_id = response.json().get("id")
            provider = "razorpay"
        except requests.RequestException as exc:
            raise HTTPException(status_code=502, detail=f"Failed to create Razorpay order: {exc}") from exc

    await db.subscription_orders.insert_one(
        {
            "id": str(uuid.uuid4()),
            "user_id": current_user["user_id"],
            "order_id": order_id,
            "plan_type": plan_type,
            "duration_days": duration_days,
            "amount": amount,
            "currency": currency,
            "status": "created",
            "provider": provider,
            "created_at": dt_to_iso(now_utc()),
            "updated_at": dt_to_iso(now_utc()),
        }
    )

    return SubscriptionCreateResponse(
        order_id=order_id,
        amount=amount,
        currency=currency,
        provider=provider,
        plan_type=plan_type,
        duration_days=duration_days,
        test_mode=TEST_MODE,
    )


@api_router.post("/subscription/verify", response_model=MessageResponse)
async def verify_subscription(payload: SubscriptionVerifyRequest, current_user: dict = Depends(get_current_user)):
    verified = False
    order_doc = await db.subscription_orders.find_one(
        {"order_id": payload.order_id, "user_id": current_user["user_id"]},
        {"_id": 0},
    )
    if not order_doc:
        raise HTTPException(status_code=404, detail="Subscription order not found")

    if TEST_MODE and payload.order_id.startswith("order_mock_"):
        verified = True
    else:
        if not payload.signature:
            raise HTTPException(status_code=400, detail="Missing payment signature")
        if not RAZORPAY_KEY_SECRET:
            raise HTTPException(status_code=500, detail="Razorpay secret missing")

        expected = hmac.new(
            RAZORPAY_KEY_SECRET.encode(),
            f"{payload.order_id}|{payload.payment_id}".encode(),
            hashlib.sha256,
        ).hexdigest()
        verified = hmac.compare_digest(expected, payload.signature)

    if not verified:
        raise HTTPException(status_code=400, detail="Payment verification failed")

    duration_days = int(order_doc.get("duration_days", 365))
    plan_type = order_doc.get("plan_type", "yearly")
    expiry = (now_utc() + timedelta(days=duration_days)).date().isoformat()
    await db.users.update_one(
        {"user_id": current_user["user_id"]},
        {
            "$set": {
                "is_premium": True,
                "subscription_plan": plan_type,
                "subscription_expiry": expiry,
                "updated_at": dt_to_iso(now_utc()),
            }
        },
    )
    await db.subscription_orders.update_one(
        {"order_id": payload.order_id, "user_id": current_user["user_id"]},
        {
            "$set": {
                "status": "paid",
                "payment_id": payload.payment_id,
                "updated_at": dt_to_iso(now_utc()),
            }
        },
    )
    return MessageResponse(message="Subscription activated successfully")


@api_router.get("/subscription/status")
async def subscription_status(current_user: dict = Depends(get_current_user)):
    return {
        "is_premium": current_user.get("is_premium", False),
        "subscription_plan": current_user.get("subscription_plan", "free"),
        "subscription_expiry": current_user.get("subscription_expiry"),
        "plan": current_user.get("subscription_plan", "premium" if current_user.get("is_premium") else "free"),
    }


@api_router.post("/notifications/register", response_model=MessageResponse)
async def register_notification(payload: NotificationRegisterRequest, current_user: dict = Depends(get_current_user)):
    await db.users.update_one(
        {"user_id": current_user["user_id"]},
        {
            "$set": {
                "onesignal_subscription_id": payload.subscription_id,
                "notifications_enabled": True,
                "updated_at": dt_to_iso(now_utc()),
            }
        },
    )
    return MessageResponse(message="Notification subscription registered")


@api_router.post("/notifications/send-reminder", response_model=MessageResponse)
async def send_manual_reminder(payload: PushSendRequest, current_user: dict = Depends(get_current_user)):
    status_text = await send_push_notification(current_user, payload.title, payload.body)
    if status_text != "sent":
        raise HTTPException(status_code=500, detail="Failed to send push reminder")
    return MessageResponse(message="Push reminder sent")


@api_router.post("/admin/simulate-miss", response_model=MessageResponse)
async def simulate_missed_checkin(payload: SimulateMissRequest, current_user: dict = Depends(get_current_user)):
    if payload.hours_ago < 1:
        raise HTTPException(status_code=400, detail="hours_ago must be >= 1")

    simulated = now_utc() - timedelta(hours=payload.hours_ago)
    await db.users.update_one(
        {"user_id": current_user["user_id"]},
        {
            "$set": {
                "last_checkin_date": dt_to_iso(simulated),
                "alert_sent": False,
                "consecutive_misses": compute_missed_days(simulated),
                "updated_at": dt_to_iso(now_utc()),
            }
        },
    )
    return MessageResponse(message="Missed check-in simulation updated")


app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("saferaho")


@app.on_event("startup")
async def startup_jobs():
    global hourly_task
    await ensure_indexes()
    if hourly_task is None:
        hourly_task = asyncio.create_task(hourly_worker())
        logger.info("Started SafeRaho hourly background worker")


@app.on_event("shutdown")
async def shutdown_db_client():
    global hourly_task
    if hourly_task:
        hourly_task.cancel()
    client.close()
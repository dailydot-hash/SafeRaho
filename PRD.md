# SafeRaho PRD (Updated)

## Original Problem Statement
Build **SafeRaho** as a full-stack safety check-in app with onboarding, emergency contacts, daily check-in, missed-check alerting, bilingual UX, premium subscription, and PWA support.

## Latest User-Requested Enhancements (Implemented)
1. In-app messaging between emergency contacts who are existing SafeRaho users.
2. Emergency numbers quick-dial section in Contacts.
3. Bottom nav updated to Home / Contacts / Messages / Profile.
4. Settings merged into Profile.
5. Contact limits updated: Free=1, Premium=20.
6. Message DB optimization: indexes, retention cleanup, and per-user send rate limiting.

## Architecture Decisions
- **Frontend:** React SPA, route-based flows, polling-based chat updates every 3s for v1.
- **Backend:** FastAPI + MongoDB (Motor), JWT auth, background hourly worker.
- **Messaging Scope:** Only contacts mapped to active SafeRaho users by phone number.
- **Retention:** Auto-delete messages older than 1 year.
- **Rate Limit:** Max 5 messages/second/user using `message_rate_limits` collection buckets.

## What’s Implemented
### Core Existing Features (Intact)
- OTP/email authentication, onboarding, contacts CRUD, daily check-in, missed-warning, alerts pipeline, premium mock flow, profile/history, PWA shell.

### New Messaging + UX Features
- Backend APIs:
  - `GET /api/messages/threads`
  - `GET /api/messages/contact/{contact_id}`
  - `POST /api/messages/contact/{contact_id}`
- Message model fields: `id`, `sender_id`, `receiver_id`, `content`, `timestamp`.
- Contact payload enriched with `message_enabled`, `linked_user_id`, `linked_user_name`.
- Chat restrictions:
  - only if emergency contact has matching SafeRaho user account
  - free users can view last 30 days
  - premium users can view last 1 year
- Spam protection:
  - 5 messages/sec cap per sender, returns 429 above limit
- Contacts UI:
  - Emergency numbers: Police 100, Ambulance 102, Women Helpline 1090, Fire 101 (`tel:` links)
- Navigation/UI:
  - Bottom nav: Home / Contacts / Messages / Profile
  - Profile now includes: language, notification preference, check-in time, subscription, logout
- Contact plan limits:
  - Free: 1
  - Premium: 20

### Database Optimization
- Indexes created on startup:
  - `messages(sender_id, timestamp)`
  - `messages(receiver_id, timestamp)`
  - `messages(timestamp)`
  - `messages(sender_id, receiver_id, timestamp)`
  - `message_rate_limits(bucket_key unique)`
- Hourly cleanup:
  - delete messages older than 1 year
  - prune old message rate-limit bucket docs

## Verification Status
- Backend pytest: **12/12 passed**.
- UI flows verified with Playwright screenshots for:
  - contacts emergency numbers
  - messaging thread and chat
  - profile settings merged view
  - updated premium contact counter behavior

## Prioritized Backlog
### P0
1. Replace polling chat with WebSocket for true real-time delivery.
2. Add unread count + read receipts.
3. Integrate real Twilio/OneSignal/Razorpay keys and go live paths.

### P1
1. Add invite flow for non-SafeRaho contacts.
2. Add media attachments in chat with upload constraints.
3. Add moderation/abuse reporting in chat.

### P2
1. Archive pipeline (cold storage) for old message exports before deletion.
2. Family acknowledgment actions inside chat context.


## Latest Bug Fix
- Fixed `SettingsPage is not defined` by adding a backward-compatible `SettingsPage` wrapper that renders Profile settings UI and wiring `/settings` route to it.
- Bumped service worker cache key to `saferaho-cache-v2` to reduce stale client bundle issues.


## Latest Update: Landing Page Redesign
- Rebuilt landing with top hero carousel (5 Unsplash images) and smooth auto-scroll every 2 seconds.
- Added prominent top-right language toggle and bilingual copy update:
  - EN: "SafeRaho - Your safety, with your family", "Are you alive?", and requested description/button.
  - HI: "SafeRaho - आपकी सुरक्षा, आपके परिवार के साथ", "क्या आप ज़िंदा हैं?", and requested description/button.
- Added subtle gradient/pattern background, icon-led feature highlights, and stronger green CTA emphasis.
- Preserved all existing app flows/features (check-in, alerts, messaging, emergency numbers, nav, profile settings).
- Premium contact limit remains 20 as per latest user confirmation.


## Latest Update: Mood Tracker Feature
- Added mood tracking flow after daily check-in using a modal prompt: **How is your mood today?**
- Mood options implemented: 😊 happy, 😐 neutral, 😔 sad, 😤 angry, 😴 tired.
- Added new `mood_logs` collection (id, user_id, date, mood, created_at) with indexes:
  - unique `(user_id, date)` to keep one mood per day per user
  - `(user_id, created_at)` for history retrieval
- New APIs:
  - `POST /api/mood/today` (upsert today's mood)
  - `GET /api/mood/today`
  - `GET /api/mood/history` (free: 30 days, premium: 1 year)
- Dashboard now shows today's mood below check-in button.
- Profile includes **Mood History** emoji grid card.
- Kept all existing features intact (check-in alerts, contacts, messaging, emergency numbers, premium logic).
- Premium mood sharing intentionally skipped as requested (option 2-c).


## Latest Update: Contacts + Messaging System Upgrade
- Contact limits updated per latest choice:
  - Free plan: up to **3** emergency contacts
  - Premium plan: **20** contacts (kept as current behavior)
- Messages tab now lists **all** emergency contacts.
  - SafeRaho contacts: avatar seed, last message preview, last message time, unread count.
  - Non-SafeRaho contacts: "Not on SafeRaho" badge + invite prompt.
- Added invite flow for non-app contacts:
  - New invite screen with buttons: **Invite via WhatsApp** and **Invite via SMS**
  - Backend logs invite actions in `invite_logs` and returns deep links (mock delivery in TEST_MODE)
- Chat enhancements:
  - Full-screen chat interface
  - Polling every 3 seconds
  - Message schema upgraded with `message_content`, `read_status`, `delivered_status`
  - Sent/Delivered status ticks in UI and unread count tracking
- Backend updates:
  - Added/updated indexes for messages and invite logs
  - Message APIs now return status-aware payloads and mark inbound messages read/delivered on fetch
  - Invite app link moved to env-based `APP_PUBLIC_URL`
- Stabilized UI issues:
  - Improved thread refresh on focus/visibility and route re-entry
  - Invite flow now auto-returns to Messages list after action for reliability


## Latest Update: Profile Redesign + New Subscription Plans
- Profile page redesigned with a cleaner professional layout:
  - User info card with avatar initial, editable profile fields
  - 3 quick stat cards (total check-ins, streak, moods recorded)
  - Grouped settings rows (notifications, check-in time, language, subscription status)
  - Mood history 7-column emoji calendar-style grid
  - Check-in history limited to latest 7 entries
  - Red logout button with confirmation dialog
- Subscription section upgraded inside Profile:
  - Monthly: ₹99/month
  - Yearly: ₹499/year with **Save 50%** badge and **Best Value** tag
  - Yearly plan is default selected
  - Subscribe action uses mock flow and passes selected plan to backend
- Backend subscription logic updated:
  - `/api/subscription/create` now accepts `plan_type` (`monthly`/`yearly`)
  - `/api/subscription/verify` sets expiry by selected plan (30 or 365 days)
  - `subscription_plan` stored/returned in user profile and status API
- Contact limits updated:
  - Free plan: 3 contacts
  - Premium plan: unlimited contacts (no hard cap)

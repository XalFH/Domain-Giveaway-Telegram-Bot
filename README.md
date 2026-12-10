# Free Domain Giveaway & Referral Telegram Bot

An asynchronous Python Telegram bot built with **Kurigram (Pyrogram)**, **Motor (MongoDB)**, and **Docker** for automated domain giveaway events, referral coin rewards, multi-channel Force Subscribe, and interactive admin order fulfillment.

## Core Features

### User Experience
- **Multi-Channel Force Subscribe (+3 Channels):** Enforces membership across all admin-configured channels before unlocking the welcome screen, referral links, or domain claims.
- **Anti-Fake Referral System:** Generates unique referral links (`t.me/<bot>?start=<user_id>`). Referral coins are credited **only after** the invited user starts the bot and joins every required FSub channel.
- **Live Event Discovery:** Displays active giveaway details including description, required coin cost, allowed domain extensions, and closing date.
- **Guided Domain Claim Flow:** Collects the user's domain provider account email/username, validates the requested domain format and extension, presents an order confirmation card, and forwards the order to the admin.
- **Order Tracking & Leaderboard:** Built-in wallet dashboard, order status tracker, and top-referrer leaderboard.

### Admin Control Center (`/admin`)
- **Event Creation Wizard:** 6-step interactive setup for Event Name, Description, Coin Cost, Allowed Extensions (e.g., `.cv`, `.me`), Provider Account Prompt, and Last Date.
- **FSub Channel Manager:** Add or remove Force Subscribe channels directly from inline buttons.
- **Interactive Order Fulfillment:**
  - **Approve & Sent:** Marks the order complete and notifies the user that the domain has been pushed to their provider account.
  - **Already Taken:** Notifies the user that the domain is unavailable and provides a one-tap retry button to submit a new domain without losing coins.
  - **Wrong Email:** Rejects the order and automatically refunds the spent coins back to the user's wallet.
- **User Manager & Broadcast:** Inspect user profiles, adjust coin balances manually, configure referral coin rates, and broadcast media/text announcements to all users.

## Project Structure

```text
├── main.py            # Bot entry point, user flows, inline UI, and health-check server
├── admin.py           # Admin panel handlers, event wizard, and order approval callbacks
├── db.py              # Async MongoDB operations (stored under the `domain` database)
├── requirements.txt   # Python dependencies
├── Dockerfile         # Container build instructions for Render
├── Procfile           # Process startup command
└── README.md          # Project documentation

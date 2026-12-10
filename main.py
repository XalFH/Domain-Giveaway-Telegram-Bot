import os
import re
import asyncio
import aiohttp
from aiohttp import web
from pyrogram import Client, filters
from pyrogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)
from pyrogram.enums import ParseMode, ChatMemberStatus
from pyrogram.errors import UserNotParticipant

from db import (
    get_user,
    create_user,
    verify_and_reward_referral,
    get_fsub_channels,
    get_active_event,
    update_user_coins,
    create_order,
    get_order,
    update_order,
    get_user_orders,
    get_top_referrers,
    get_ref_reward,
)
from admin import register_admin_handlers, handle_admin_input, order_action_keyboard

# ================= CONFIGURATION =================
API_ID = int(os.environ.get("API_ID", "26724473"))
API_HASH = os.environ.get("API_HASH", "7bc7d1f9b2f3d8e4a1c6b5e9d0f2a3b4")
BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
ADMIN_ID = int(os.environ.get("ADMIN", "8676822109"))
PORT = int(os.environ.get("PORT", "8080"))

if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN environment variable is missing! Set it in Render.")

app = Client(
    "DomainGiveawayBot",
    api_id=API_ID,
    api_hash=API_HASH,
    bot_token=BOT_TOKEN,
    in_memory=True,
)

register_admin_handlers(app, ADMIN_ID)

USER_STATE = {}
BOT_INFO = {"username": "starting...", "status": "initializing"}


# ================= HELPER FUNCTIONS =================
async def get_unjoined_channels(client: Client, user_id: int):
    channels = await get_fsub_channels()
    unjoined = []
    for ch in channels:
        try:
            member = await client.get_chat_member(ch["chat_id"], user_id)
            if member.status in (ChatMemberStatus.LEFT, ChatMemberStatus.BANNED):
                unjoined.append(ch)
        except UserNotParticipant:
            unjoined.append(ch)
        except Exception:
            continue
    return unjoined


def build_fsub_keyboard(unjoined_channels: list):
    buttons = []
    for ch in unjoined_channels:
        buttons.append(
            [InlineKeyboardButton(f"📢 Join {ch['title']}", url=ch["invite_link"])]
        )
    buttons.append(
        [InlineKeyboardButton("✅ Joined All — Verify Now", callback_data="verify_fsub")]
    )
    return InlineKeyboardMarkup(buttons)


def main_menu_keyboard():
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("🎁 Claim Free Domain", callback_data="menu_claim")],
            [
                InlineKeyboardButton("🔗 Refer & Earn", callback_data="menu_refer"),
                InlineKeyboardButton("💰 My Wallet", callback_data="menu_wallet"),
            ],
            [
                InlineKeyboardButton("📦 My Orders", callback_data="menu_orders"),
                InlineKeyboardButton("🏆 Leaderboard", callback_data="menu_leaderboard"),
            ],
        ]
    )


async def send_welcome_screen(
    client: Client, chat_id: int, user_doc: dict, edit_msg: Message = None
):
    reward = await get_ref_reward()
    active_ev = await get_active_event()
    event_banner = (
        f"🔥 **Live Event:** `{active_ev['name']}` (`{active_ev['coins']} Coins`)"
        if active_ev
        else "💤 **Active Event:** _No live drop right now_"
    )

    text = (
        f"👋 **Welcome, {user_doc['first_name']}!**\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "🌐 **FREE DOMAIN GIVEAWAY PORTAL**\n"
        "Invite friends, earn verified referral coins, and redeem real top-level domains straight to your registrar account!\n\n"
        f"{event_banner}\n\n"
        f"🪙 **Your Balance:** `{user_doc['coins']}` Coins\n"
        f"👥 **Verified Referrals:** `{user_doc['referrals_count']}`\n"
        f"🎁 **Referral Bonus:** `+{reward} Coin` / friend\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "👇 **Tap 'Claim Free Domain' to view & redeem:**"
    )
    if edit_msg:
        try:
            await edit_msg.edit_text(
                text, reply_markup=main_menu_keyboard(), parse_mode=ParseMode.MARKDOWN
            )
        except Exception:
            pass
    else:
        await client.send_message(
            chat_id,
            text,
            reply_markup=main_menu_keyboard(),
            parse_mode=ParseMode.MARKDOWN,
        )


async def process_verified_user(
    client: Client, user_id: int, first_name: str, edit_msg: Message = None
):
    ref_result = await verify_and_reward_referral(user_id)
    if ref_result:
        referrer_id, reward_amt = ref_result
        try:
            await client.send_message(
                chat_id=referrer_id,
                text=(
                    "🎉 **VERIFIED REFERRAL BONUS!**\n"
                    "━━━━━━━━━━━━━━━━━━━━\n"
                    f"👤 **{first_name}** joined via your link and verified all required channels!\n"
                    f"🪙 **+{reward_amt} Coin** has been credited to your wallet."
                ),
                parse_mode=ParseMode.MARKDOWN,
            )
        except Exception:
            pass

    user_doc = await get_user(user_id)
    await send_welcome_screen(client, user_id, user_doc, edit_msg=edit_msg)


# ================= /START & FSUB GATE =================
@app.on_message(filters.command("start") & filters.private)
async def start_cmd(client: Client, message: Message):
    user = message.from_user
    USER_STATE.pop(user.id, None)

    referred_by = None
    if len(message.command) > 1 and message.command[1].isdigit():
        referred_by = int(message.command[1])

    await create_user(user.id, user.first_name, user.username, referred_by=referred_by)

    unjoined = await get_unjoined_channels(client, user.id)
    if unjoined:
        await message.reply_text(
            "🔒 **VERIFICATION REQUIRED**\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"Hello **{user.first_name}**! Please join all **{len(unjoined)}** official channel(s) below to unlock the bot.\n\n"
            "ℹ️ *Referral rewards are only unlocked after completing all channel joins.*\n\n"
            "👇 Join all channels & tap **Verify Now**:",
            reply_markup=build_fsub_keyboard(unjoined),
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    await process_verified_user(client, user.id, user.first_name)


@app.on_callback_query(filters.regex("^verify_fsub$"))
async def verify_fsub_cb(client: Client, cb: CallbackQuery):
    user = cb.from_user
    unjoined = await get_unjoined_channels(client, user.id)
    if unjoined:
        await cb.answer(
            f"❌ {len(unjoined)} channel(s) still remaining! Join all first.",
            show_alert=True,
        )
        try:
            await cb.message.edit_reply_markup(reply_markup=build_fsub_keyboard(unjoined))
        except Exception:
            pass
        return

    await cb.answer("✅ All channels verified! Welcome!", show_alert=False)
    await process_verified_user(client, user.id, user.first_name, edit_msg=cb.message)


# ================= SMOOTH INLINE NAVIGATION =================
@app.on_callback_query(filters.regex("^menu_home$"))
async def menu_home_cb(client: Client, cb: CallbackQuery):
    USER_STATE.pop(cb.from_user.id, None)
    unjoined = await get_unjoined_channels(client, cb.from_user.id)
    if unjoined:
        return await cb.message.edit_text(
            "🔒 **Please join all required channels first:**",
            reply_markup=build_fsub_keyboard(unjoined),
            parse_mode=ParseMode.MARKDOWN,
        )
    user_doc = await get_user(cb.from_user.id)
    await send_welcome_screen(client, cb.from_user.id, user_doc, edit_msg=cb.message)


@app.on_callback_query(filters.regex("^menu_refer$"))
async def menu_refer_cb(client: Client, cb: CallbackQuery):
    user = cb.from_user
    unjoined = await get_unjoined_channels(client, user.id)
    if unjoined:
        return await cb.message.edit_text(
            "🔒 **Join all channels first to unlock your referral link:**",
            reply_markup=build_fsub_keyboard(unjoined),
            parse_mode=ParseMode.MARKDOWN,
        )

    me = await client.get_me()
    ref_link = f"https://t.me/{me.username}?start={user.id}"
    reward = await get_ref_reward()
    user_doc = await get_user(user.id)

    text = (
        "🔗 **REFER & EARN FREE COINS**\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"📎 **Your Invite Link:**\n`{ref_link}`\n\n"
        f"🪙 **Reward:** `+{reward} Coin` per verified friend\n"
        f"👥 **Verified Invites:** `{user_doc['referrals_count']}`\n"
        f"💰 **Current Balance:** `{user_doc['coins']}` Coins\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "⚠️ **Anti-Fake Rule:** Your friend must start the bot **AND** join all required channels before your coin is credited!"
    )
    share_url = (
        f"https://t.me/share/url?url={ref_link}&text=Claim%20Free%20Premium%20Domains%20Now!"
    )
    buttons = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("📤 Share Invite Link", url=share_url)],
            [InlineKeyboardButton("🔙 Back to Home", callback_data="menu_home")],
        ]
    )
    await cb.message.edit_text(text, reply_markup=buttons, parse_mode=ParseMode.MARKDOWN)


@app.on_callback_query(filters.regex("^menu_wallet$"))
async def menu_wallet_cb(client: Client, cb: CallbackQuery):
    user_doc = await get_user(cb.from_user.id)
    text = (
        "💰 **MY WALLET & ACCOUNT**\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"🆔 **User ID:** `{user_doc['user_id']}`\n"
        f"🪙 **Available Coins:** `{user_doc['coins']}`\n"
        f"👥 **Verified Referrals:** `{user_doc['referrals_count']}`\n"
        f"🌐 **Domains Claimed:** `{user_doc['domains_claimed']}`\n"
        "━━━━━━━━━━━━━━━━━━━━"
    )
    buttons = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("🎁 Claim Free Domain", callback_data="menu_claim")],
            [InlineKeyboardButton("🔙 Back to Home", callback_data="menu_home")],
        ]
    )
    await cb.message.edit_text(text, reply_markup=buttons, parse_mode=ParseMode.MARKDOWN)


@app.on_callback_query(filters.regex("^menu_leaderboard$"))
async def menu_leaderboard_cb(client: Client, cb: CallbackQuery):
    leaders = await get_top_referrers(10)
    text = "🏆 **TOP REFERRAL LEADERBOARD**\n━━━━━━━━━━━━━━━━━━━━\n"
    if not leaders:
        text += "_No verified referrals yet. Be the first on the board!_\n"
    else:
        medals = ["🥇", "🥈", "🥉"]
        for idx, u in enumerate(leaders, 1):
            badge = medals[idx - 1] if idx <= 3 else f"**{idx}.**"
            text += (
                f"{badge} **{u['first_name']}** — "
                f"`{u['referrals_count']}` Refs | `{u['domains_claimed']}` Domains\n"
            )
    buttons = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("🔗 Invite & Climb Board", callback_data="menu_refer")],
            [InlineKeyboardButton("🔙 Back to Home", callback_data="menu_home")],
        ]
    )
    await cb.message.edit_text(text, reply_markup=buttons, parse_mode=ParseMode.MARKDOWN)


@app.on_callback_query(filters.regex("^menu_orders$"))
async def menu_orders_cb(client: Client, cb: CallbackQuery):
    orders = await get_user_orders(cb.from_user.id)
    if not orders:
        return await cb.answer("📦 You have no domain orders yet!", show_alert=True)

    status_map = {
        "pending": "⏳ Pending Approval",
        "approved": "✅ Approved & Sent",
        "retry_domain": "⚠️ Already Taken (Action Needed)",
        "refunded": "❌ Wrong Email (Coins Refunded)",
    }
    text = "📦 **MY DOMAIN ORDERS**\n━━━━━━━━━━━━━━━━━━━━\n"
    buttons = []
    for o in orders[:8]:
        st = status_map.get(o["status"], o["status"])
        text += (
            f"🌐 **`{o['domain']}`** — {st}\n"
            f"   └ Acc: `{o['account_email']}` | ID: `{o['order_id']}`\n\n"
        )
        if o["status"] == "retry_domain":
            buttons.append(
                [
                    InlineKeyboardButton(
                        f"🔄 Send New Domain ({o['order_id']})",
                        callback_data=f"usr_retrydom_{o['order_id']}",
                    )
                ]
            )

    buttons.append([InlineKeyboardButton("🔙 Back to Home", callback_data="menu_home")])
    await cb.message.edit_text(
        text, reply_markup=InlineKeyboardMarkup(buttons), parse_mode=ParseMode.MARKDOWN
    )


# ================= CLAIM FREE DOMAIN FLOW =================
@app.on_callback_query(filters.regex("^menu_claim$"))
async def menu_claim_cb(client: Client, cb: CallbackQuery):
    user_id = cb.from_user.id
    unjoined = await get_unjoined_channels(client, user_id)
    if unjoined:
        return await cb.message.edit_text(
            "🔒 **Please join all required channels first:**",
            reply_markup=build_fsub_keyboard(unjoined),
            parse_mode=ParseMode.MARKDOWN,
        )

    event = await get_active_event()
    if not event:
        return await cb.answer(
            "🚫 No active domain event right now! Check back soon.",
            show_alert=True,
        )

    user_doc = await get_user(user_id)
    exts_str = " / ".join(event["extensions"])

    text = (
        f"🎉 **ACTIVE EVENT: {event['name']}**\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"📝 **Details:** {event['desc']}\n"
        f"🌐 **Allowed Extensions:** `{exts_str}`\n"
        f"🪙 **Required Coins:** `{event['coins']}` Coins\n"
        f"📅 **Last Date:** `{event['last_date']}`\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"💳 **Your Wallet:** `{user_doc['coins']}` Coins"
    )

    if user_doc["coins"] >= event["coins"]:
        buttons = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        f"✅ Redeem Domain ({event['coins']} Coins)",
                        callback_data="claim_start_redeem",
                    )
                ],
                [InlineKeyboardButton("🔙 Back to Home", callback_data="menu_home")],
            ]
        )
    else:
        needed = event["coins"] - user_doc["coins"]
        buttons = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        f"🔗 Need {needed} More Coin(s) — Refer Friends",
                        callback_data="menu_refer",
                    )
                ],
                [InlineKeyboardButton("🔙 Back to Home", callback_data="menu_home")],
            ]
        )

    await cb.message.edit_text(text, reply_markup=buttons, parse_mode=ParseMode.MARKDOWN)


@app.on_callback_query(filters.regex("^claim_start_redeem$"))
async def claim_start_redeem_cb(client: Client, cb: CallbackQuery):
    user_id = cb.from_user.id
    event = await get_active_event()
    if not event:
        return await cb.answer("This event has ended!", show_alert=True)

    user_doc = await get_user(user_id)
    if user_doc["coins"] < event["coins"]:
        return await cb.answer("Insufficient coins!", show_alert=True)

    USER_STATE[user_id] = {
        "step": "awaiting_account",
        "event": event,
    }
    await cb.message.edit_text(
        "📧 **STEP 1 / 2 — PROVIDER ACCOUNT**\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"👉 **{event['account_prompt']}**\n\n"
        "*(Double-check spelling so your domain arrives safely)*\n\n"
        "Send /cancel to abort.",
        parse_mode=ParseMode.MARKDOWN,
    )


@app.on_callback_query(filters.regex("^claim_confirm_submit$"))
async def claim_confirm_submit_cb(client: Client, cb: CallbackQuery):
    user_id = cb.from_user.id
    state = USER_STATE.get(user_id)
    if not state or state.get("step") != "confirm_order":
        return await cb.answer("Session expired. Please start again.", show_alert=True)

    event = state["event"]
    account_email = state["account_email"]
    domain = state["domain"]

    user_doc = await get_user(user_id)
    if user_doc["coins"] < event["coins"]:
        USER_STATE.pop(user_id, None)
        return await cb.answer("Insufficient coins!", show_alert=True)

    await update_user_coins(user_id, -event["coins"])
    order = await create_order(
        user_id=user_id,
        username=cb.from_user.username or "NoUsername",
        event=event,
        account_email=account_email,
        domain=domain,
    )
    USER_STATE.pop(user_id, None)

    await cb.answer("✅ Order Submitted!", show_alert=False)
    await cb.message.edit_text(
        "✅ **DOMAIN CLAIM CONFIRMED!**\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"🆔 **Order ID:** `{order['order_id']}`\n"
        f"🌐 **Domain:** `{domain}`\n"
        f"📧 **Provider Account:** `{account_email}`\n"
        f"🪙 **Coins Deducted:** `{event['coins']}`\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "⏳ Your request is now with the Admin. You will get an instant notification once approved!",
        reply_markup=main_menu_keyboard(),
        parse_mode=ParseMode.MARKDOWN,
    )

    await client.send_message(
        chat_id=ADMIN_ID,
        text=(
            "🆕 **NEW DOMAIN CLAIM ORDER**\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"🆔 **Order ID:** `{order['order_id']}`\n"
            f"👤 **User:** {cb.from_user.mention} (`{user_id}`)\n"
            f"🎉 **Event:** {event['name']}\n"
            f"🌐 **Domain:** `{domain}`\n"
            f"📧 **Provider Account:** `{account_email}`\n"
            f"🪙 **Coins Paid:** `{event['coins']}`"
        ),
        reply_markup=order_action_keyboard(order["order_id"]),
        parse_mode=ParseMode.MARKDOWN,
    )


@app.on_callback_query(filters.regex(r"^usr_retrydom_(ORD\d+)$"))
async def usr_retrydom_cb(client: Client, cb: CallbackQuery):
    order_id = cb.matches[0].group(1)
    order = await get_order(order_id)
    if not order or order["user_id"] != cb.from_user.id:
        return await cb.answer("Invalid order!", show_alert=True)
    if order["status"] != "retry_domain":
        return await cb.answer("This order is no longer awaiting a retry.", show_alert=True)

    event = await get_active_event()
    allowed_exts = event["extensions"] if event else [".cv", ".me", ".xyz", ".com", ".in"]

    USER_STATE[cb.from_user.id] = {
        "step": "awaiting_retry_domain",
        "order_id": order_id,
        "allowed_exts": allowed_exts,
    }
    await cb.message.edit_text(
        "🔄 **CHOOSE A NEW DOMAIN NAME**\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"📌 **Allowed Extensions:** `{' / '.join(allowed_exts)}`\n"
        "Send your **new full domain name** now (e.g. `freshbrand.cv`):\n\n"
        "Send /cancel to abort.",
        parse_mode=ParseMode.MARKDOWN,
    )


# ================= TEXT INPUT ROUTER =================
@app.on_message(filters.private & ~filters.command("start") & ~filters.command("admin"))
async def private_message_router(client: Client, message: Message):
    user_id = message.from_user.id

    if await handle_admin_input(client, message, ADMIN_ID):
        return

    if user_id not in USER_STATE:
        return

    if message.text and message.text.strip().lower() == "/cancel":
        USER_STATE.pop(user_id, None)
        await message.reply_text(
            "❌ Cancelled. Returned to main menu.", reply_markup=main_menu_keyboard()
        )
        return

    if not message.text:
        await message.reply_text("❌ Please send valid text.")
        return

    state = USER_STATE[user_id]
    step = state["step"]

    if step == "awaiting_account":
        account_input = message.text.strip()
        if len(account_input) < 3:
            await message.reply_text("❌ Please enter a valid provider email or username:")
            return

        state["account_email"] = account_input
        state["step"] = "awaiting_domain"
        exts_str = " / ".join(state["event"]["extensions"])

        await message.reply_text(
            "🌐 **STEP 2 / 2 — FULL DOMAIN NAME**\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"✅ **Account Saved:** `{account_input}`\n"
            f"📌 **Allowed Extensions:** `{exts_str}`\n\n"
            "Now send the **full domain name** you want (e.g. `myproject.cv`):\n\n"
            "Send /cancel to abort.",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    if step == "awaiting_domain":
        domain = (
            message.text.strip()
            .lower()
            .replace("https://", "")
            .replace("http://", "")
            .strip("/")
        )
        event = state["event"]
        allowed_exts = event["extensions"]

        if not re.match(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.[a-z]{2,}$", domain):
            await message.reply_text(
                "❌ Invalid domain format! Send a clean domain like `example.cv`:"
            )
            return

        if not any(domain.endswith(ext) for ext in allowed_exts):
            await message.reply_text(
                f"❌ Extension not allowed!\nPlease use: `{' / '.join(allowed_exts)}`",
                parse_mode=ParseMode.MARKDOWN,
            )
            return

        state["domain"] = domain
        state["step"] = "confirm_order"

        confirm_btns = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        f"✅ Confirm & Pay {event['coins']} Coins",
                        callback_data="claim_confirm_submit",
                    )
                ],
                [
                    InlineKeyboardButton("✏️ Edit Details", callback_data="claim_start_redeem"),
                    InlineKeyboardButton("❌ Cancel", callback_data="menu_home"),
                ],
            ]
        )

        await message.reply_text(
            "📋 **REVIEW & CONFIRM YOUR ORDER**\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"🎉 **Event:** {event['name']}\n"
            f"🌐 **Domain:** `{domain}`\n"
            f"📧 **Provider Account:** `{state['account_email']}`\n"
            f"🪙 **Total Cost:** `{event['coins']}` Coins\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "Tap **Confirm & Pay** below to submit your request:",
            reply_markup=confirm_btns,
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    if step == "awaiting_retry_domain":
        new_domain = (
            message.text.strip()
            .lower()
            .replace("https://", "")
            .replace("http://", "")
            .strip("/")
        )
        allowed_exts = state["allowed_exts"]
        order_id = state["order_id"]

        if not re.match(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.[a-z]{2,}$", new_domain):
            await message.reply_text("❌ Invalid format! Send a clean domain like `newname.cv`:")
            return

        if not any(new_domain.endswith(ext) for ext in allowed_exts):
            await message.reply_text(
                f"❌ Extension not allowed! Use: `{' / '.join(allowed_exts)}`",
                parse_mode=ParseMode.MARKDOWN,
            )
            return

        await update_order(order_id, {"domain": new_domain, "status": "pending"})
        order = await get_order(order_id)
        USER_STATE.pop(user_id, None)

        await message.reply_text(
            "✅ **NEW DOMAIN SUBMITTED!**\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"🆔 **Order ID:** `{order_id}`\n"
            f"🌐 **New Domain:** `{new_domain}`\n\n"
            "⏳ Sent back to Admin for approval!",
            reply_markup=main_menu_keyboard(),
            parse_mode=ParseMode.MARKDOWN,
        )

        await client.send_message(
            chat_id=ADMIN_ID,
            text=(
                "🔄 **UPDATED DOMAIN REQUEST (RETRY)**\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                f"🆔 **Order ID:** `{order_id}`\n"
                f"👤 **User:** {message.from_user.mention} (`{user_id}`)\n"
                f"🌐 **New Domain:** `{new_domain}`\n"
                f"📧 **Provider Account:** `{order['account_email']}`"
            ),
            reply_markup=order_action_keyboard(order_id),
            parse_mode=ParseMode.MARKDOWN,
        )


# ================= STARTUP & WEB HEALTH CHECK =================
async def clear_old_webhook():
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/deleteWebhook?drop_pending_updates=true"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url) as resp:
                data = await resp.json()
                print("Webhook cleanup:", data, flush=True)
    except Exception as e:
        print("Webhook cleanup error:", e, flush=True)


async def health_check(request):
    return web.json_response(BOT_INFO)


async def start_services():
    web_app = web.Application()
    web_app.router.add_get("/", health_check)
    runner = web.AppRunner(web_app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", PORT)
    await site.start()
    print(f"Health server running on port {PORT}", flush=True)

    await clear_old_webhook()

    try:
        await app.start()
        me = await app.get_me()
        BOT_INFO["username"] = f"@{me.username}"
        BOT_INFO["status"] = "running"
        print(f"Bot successfully connected as @{me.username}", flush=True)
    except Exception as e:
        BOT_INFO["status"] = f"error: {e}"
        print(f"BOT START FAILED: {e}", flush=True)
        raise

    await asyncio.Event().wait()


if __name__ == "__main__":
    asyncio.run(start_services())

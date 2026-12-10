import asyncio
from pyrogram import Client, filters
from pyrogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)
from pyrogram.enums import ParseMode
from db import (
    get_bot_stats,
    get_fsub_channels,
    add_fsub_channel,
    remove_fsub_channel,
    create_event,
    get_all_events,
    toggle_event_status,
    delete_event,
    get_order,
    get_pending_orders,
    update_order,
    update_user_coins,
    get_all_users,
    get_user,
    get_ref_reward,
    set_ref_reward,
    users_col,
)

ADMIN_STATE = {}


def is_admin(user_id: int, admin_id: int) -> bool:
    return user_id == admin_id


def admin_main_keyboard(pending_count: int = 0):
    pending_label = (
        f"⏳ Pending Orders ({pending_count})" if pending_count else "⏳ Pending Orders"
    )
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("🎉 Create Event", callback_data="adm_create_event"),
                InlineKeyboardButton("📋 Manage Events", callback_data="adm_manage_events"),
            ],
            [
                InlineKeyboardButton(pending_label, callback_data="adm_pending_orders"),
                InlineKeyboardButton("📢 FSub Channels", callback_data="adm_fsub_menu"),
            ],
            [
                InlineKeyboardButton("🪙 Ref Reward", callback_data="adm_set_reward"),
                InlineKeyboardButton("👤 User Manager", callback_data="adm_user_lookup"),
            ],
            [
                InlineKeyboardButton("📨 Broadcast", callback_data="adm_broadcast"),
                InlineKeyboardButton("🔄 Refresh", callback_data="adm_home"),
            ],
            [InlineKeyboardButton("❌ Close Panel", callback_data="adm_close")],
        ]
    )


def order_action_keyboard(order_id: str):
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "✅ Approve & Sent", callback_data=f"ord_approve_{order_id}"
                )
            ],
            [
                InlineKeyboardButton(
                    "⚠️ Already Taken", callback_data=f"ord_taken_{order_id}"
                ),
                InlineKeyboardButton(
                    "❌ Wrong Email (Refund)", callback_data=f"ord_bademail_{order_id}"
                ),
            ],
        ]
    )


async def build_admin_dashboard_text():
    stats = await get_bot_stats()
    fsubs = await get_fsub_channels()
    reward = await get_ref_reward()
    text = (
        "👑 **ADMIN CONTROL CENTER**\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"👥 **Total Users:** `{stats['total_users']}`\n"
        f"✅ **Verified Referrals:** `{stats['verified_refs']}`\n"
        f"⏳ **Pending Orders:** `{stats['pending_orders']}`\n"
        f"🏆 **Approved Domains:** `{stats['approved_orders']}`\n"
        f"📢 **Active FSub Channels:** `{len(fsubs)}`\n"
        f"🪙 **Coins / Referral:** `{reward}`\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "Select a module below:"
    )
    return text, stats["pending_orders"]


def register_admin_handlers(app: Client, ADMIN_ID: int):
    # ================= /admin COMMAND =================
    @app.on_message(filters.command("admin") & filters.private)
    async def admin_panel_cmd(client: Client, message: Message):
        if not is_admin(message.from_user.id, ADMIN_ID):
            return
        ADMIN_STATE.pop(message.from_user.id, None)
        text, pending = await build_admin_dashboard_text()
        await message.reply_text(
            text,
            reply_markup=admin_main_keyboard(pending),
            parse_mode=ParseMode.MARKDOWN,
        )

    @app.on_callback_query(filters.regex("^adm_home$"))
    async def adm_home_cb(client: Client, cb: CallbackQuery):
        if not is_admin(cb.from_user.id, ADMIN_ID):
            return await cb.answer("Unauthorized!", show_alert=True)
        ADMIN_STATE.pop(cb.from_user.id, None)
        text, pending = await build_admin_dashboard_text()
        try:
            await cb.message.edit_text(
                text,
                reply_markup=admin_main_keyboard(pending),
                parse_mode=ParseMode.MARKDOWN,
            )
        except Exception:
            await cb.answer("Dashboard is up to date!")

    @app.on_callback_query(filters.regex("^adm_close$"))
    async def adm_close_cb(client: Client, cb: CallbackQuery):
        if is_admin(cb.from_user.id, ADMIN_ID):
            ADMIN_STATE.pop(cb.from_user.id, None)
            await cb.message.delete()

    # ================= PENDING ORDERS QUEUE =================
    @app.on_callback_query(filters.regex("^adm_pending_orders$"))
    async def adm_pending_orders_cb(client: Client, cb: CallbackQuery):
        if not is_admin(cb.from_user.id, ADMIN_ID):
            return
        orders = await get_pending_orders()
        if not orders:
            return await cb.answer("🎉 No pending orders right now!", show_alert=True)

        await cb.answer(f"Loading {len(orders)} pending order(s)...")
        for o in orders[:10]:
            await client.send_message(
                chat_id=ADMIN_ID,
                text=(
                    "⏳ **PENDING DOMAIN ORDER**\n"
                    "━━━━━━━━━━━━━━━━━━━━\n"
                    f"🆔 **Order ID:** `{o['order_id']}`\n"
                    f"👤 **User ID:** `{o['user_id']}` (@{o.get('username') or 'N/A'})\n"
                    f"🎉 **Event:** {o['event_name']}\n"
                    f"🌐 **Domain:** `{o['domain']}`\n"
                    f"📧 **Provider Acc:** `{o['account_email']}`\n"
                    f"🪙 **Coins Paid:** `{o['coins_paid']}`"
                ),
                reply_markup=order_action_keyboard(o["order_id"]),
                parse_mode=ParseMode.MARKDOWN,
            )

    # ================= FSUB MANAGEMENT =================
    @app.on_callback_query(filters.regex("^adm_fsub_menu$"))
    async def adm_fsub_menu(client: Client, cb: CallbackQuery):
        if not is_admin(cb.from_user.id, ADMIN_ID):
            return
        channels = await get_fsub_channels()
        buttons = []
        text = "📢 **FORCE SUBSCRIBE CHANNELS (+3)**\n━━━━━━━━━━━━━━━━━━━━\n"
        if not channels:
            text += "_No FSub channels added yet. Add 3+ channels below._\n"
        else:
            for idx, ch in enumerate(channels, 1):
                text += f"**{idx}. {ch['title']}**\n   └ ID: `{ch['chat_id']}`\n"
                buttons.append(
                    [
                        InlineKeyboardButton(
                            f"🗑 Remove {ch['title']}",
                            callback_data=f"adm_delfsub_{ch['chat_id']}",
                        )
                    ]
                )

        buttons.append(
            [InlineKeyboardButton("➕ Add FSub Channel", callback_data="adm_addfsub")]
        )
        buttons.append([InlineKeyboardButton("🔙 Back to Admin", callback_data="adm_home")])
        await cb.message.edit_text(
            text, reply_markup=InlineKeyboardMarkup(buttons), parse_mode=ParseMode.MARKDOWN
        )

    @app.on_callback_query(filters.regex("^adm_addfsub$"))
    async def adm_addfsub_start(client: Client, cb: CallbackQuery):
        if not is_admin(cb.from_user.id, ADMIN_ID):
            return
        ADMIN_STATE[cb.from_user.id] = {"step": "fsub_id"}
        await cb.message.edit_text(
            "📢 **ADD FORCE SUBSCRIBE CHANNEL**\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "1️⃣ Make sure this bot is an **Admin** in the channel.\n"
            "2️⃣ Send the **Channel ID** (e.g. `-1001234567890`) or **@username**:\n\n"
            "Send /cancel to abort.",
            parse_mode=ParseMode.MARKDOWN,
        )

    @app.on_callback_query(filters.regex(r"^adm_delfsub_(-?\d+)$"))
    async def adm_delfsub_cb(client: Client, cb: CallbackQuery):
        if not is_admin(cb.from_user.id, ADMIN_ID):
            return
        chat_id = int(cb.matches[0].group(1))
        await remove_fsub_channel(chat_id)
        await cb.answer("Channel removed!", show_alert=True)
        await adm_fsub_menu(client, cb)

    # ================= EVENT CREATION WIZARD =================
    @app.on_callback_query(filters.regex("^adm_create_event$"))
    async def adm_create_event_start(client: Client, cb: CallbackQuery):
        if not is_admin(cb.from_user.id, ADMIN_ID):
            return
        ADMIN_STATE[cb.from_user.id] = {"step": "evt_name", "data": {}}
        await cb.message.edit_text(
            "🎉 **CREATE EVENT WIZARD — STEP 1 / 6**\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "Enter the **Event Name** (e.g. `Free .CV & .ME Giveaway`):\n\n"
            "Send /cancel to abort.",
            parse_mode=ParseMode.MARKDOWN,
        )

    @app.on_callback_query(filters.regex("^adm_manage_events$"))
    async def adm_manage_events_cb(client: Client, cb: CallbackQuery):
        if not is_admin(cb.from_user.id, ADMIN_ID):
            return
        events = await get_all_events()
        if not events:
            return await cb.answer("No events created yet!", show_alert=True)

        text = "📋 **MANAGE DOMAIN EVENTS**\n━━━━━━━━━━━━━━━━━━━━\n"
        buttons = []
        for ev in events:
            status = "🟢 ACTIVE" if ev.get("active") else "🔴 PAUSED"
            exts = ", ".join(ev["extensions"])
            text += (
                f"• **{ev['name']}** [{status}]\n"
                f"  🪙 `{ev['coins']}` Coins | 🌐 `{exts}` | 📅 `{ev['last_date']}`\n\n"
            )
            toggle_text = "⏸ Pause" if ev.get("active") else "▶️ Activate"
            toggle_val = "0" if ev.get("active") else "1"
            buttons.append(
                [
                    InlineKeyboardButton(
                        f"{toggle_text} ({ev['name'][:14]})",
                        callback_data=f"adm_toggleevt_{ev['event_id']}_{toggle_val}",
                    ),
                    InlineKeyboardButton(
                        "🗑 Delete", callback_data=f"adm_delevt_{ev['event_id']}"
                    ),
                ]
            )
        buttons.append([InlineKeyboardButton("🔙 Back to Admin", callback_data="adm_home")])
        await cb.message.edit_text(
            text, reply_markup=InlineKeyboardMarkup(buttons), parse_mode=ParseMode.MARKDOWN
        )

    @app.on_callback_query(filters.regex(r"^adm_toggleevt_(EVT_\d+)_(0|1)$"))
    async def adm_toggleevt_cb(client: Client, cb: CallbackQuery):
        if not is_admin(cb.from_user.id, ADMIN_ID):
            return
        evt_id = cb.matches[0].group(1)
        state = cb.matches[0].group(2) == "1"
        await toggle_event_status(evt_id, state)
        await cb.answer("Event status updated!")
        await adm_manage_events_cb(client, cb)

    @app.on_callback_query(filters.regex(r"^adm_delevt_(EVT_\d+)$"))
    async def adm_delevt_cb(client: Client, cb: CallbackQuery):
        if not is_admin(cb.from_user.id, ADMIN_ID):
            return
        evt_id = cb.matches[0].group(1)
        await delete_event(evt_id)
        await cb.answer("Event deleted!")
        await adm_manage_events_cb(client, cb)

    # ================= REWARD, USER LOOKUP & BROADCAST =================
    @app.on_callback_query(filters.regex("^adm_set_reward$"))
    async def adm_set_reward_cb(client: Client, cb: CallbackQuery):
        if not is_admin(cb.from_user.id, ADMIN_ID):
            return
        ADMIN_STATE[cb.from_user.id] = {"step": "set_reward"}
        await cb.message.edit_text(
            "🪙 **SET REFERRAL COIN REWARD**\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "Enter how many coins a referrer receives per verified join (e.g. `1` or `2`):\n\n"
            "Send /cancel to abort.",
            parse_mode=ParseMode.MARKDOWN,
        )

    @app.on_callback_query(filters.regex("^adm_user_lookup$"))
    async def adm_user_lookup_cb(client: Client, cb: CallbackQuery):
        if not is_admin(cb.from_user.id, ADMIN_ID):
            return
        ADMIN_STATE[cb.from_user.id] = {"step": "user_lookup"}
        await cb.message.edit_text(
            "👤 **USER MANAGER & COIN CONTROL**\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "Send a **User ID** to inspect their profile, OR send `USER_ID +5` / `USER_ID -2` to adjust coins:\n\n"
            "Send /cancel to abort.",
            parse_mode=ParseMode.MARKDOWN,
        )

    @app.on_callback_query(filters.regex("^adm_broadcast$"))
    async def adm_broadcast_cb(client: Client, cb: CallbackQuery):
        if not is_admin(cb.from_user.id, ADMIN_ID):
            return
        ADMIN_STATE[cb.from_user.id] = {"step": "broadcast"}
        await cb.message.edit_text(
            "📨 **GLOBAL BROADCAST**\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "Send any text, image, or post to broadcast to all bot users:\n\n"
            "Send /cancel to abort.",
            parse_mode=ParseMode.MARKDOWN,
        )

    # ================= ORDER APPROVAL ACTIONS =================
    @app.on_callback_query(filters.regex(r"^ord_approve_(ORD\d+)$"))
    async def ord_approve_cb(client: Client, cb: CallbackQuery):
        if not is_admin(cb.from_user.id, ADMIN_ID):
            return await cb.answer("Admin only!", show_alert=True)

        order_id = cb.matches[0].group(1)
        order = await get_order(order_id)
        if not order:
            return await cb.answer("Order not found!", show_alert=True)
        if order["status"] == "approved":
            return await cb.answer("Already approved!", show_alert=True)

        await update_order(order_id, {"status": "approved"})
        await users_col.update_one(
            {"user_id": order["user_id"]}, {"$inc": {"domains_claimed": 1}}
        )

        try:
            await client.send_message(
                chat_id=order["user_id"],
                text=(
                    "🎊 **CONGRATULATIONS! DOMAIN APPROVED** 🎊\n"
                    "━━━━━━━━━━━━━━━━━━━━\n"
                    f"🌐 **Domain:** `{order['domain']}`\n"
                    f"📧 **Provider Account:** `{order['account_email']}`\n"
                    f"🆔 **Order ID:** `{order_id}`\n"
                    "━━━━━━━━━━━━━━━━━━━━\n"
                    "✅ Your domain has been transferred/registered to your provider account! "
                    "Please check your registrar dashboard or email."
                ),
                parse_mode=ParseMode.MARKDOWN,
            )
        except Exception:
            pass

        await cb.message.edit_text(
            cb.message.text + "\n\n✅ **RESULT: APPROVED & TRANSFERRED**",
            parse_mode=ParseMode.MARKDOWN,
        )
        await cb.answer("Approved & user notified!", show_alert=True)

    @app.on_callback_query(filters.regex(r"^ord_taken_(ORD\d+)$"))
    async def ord_taken_cb(client: Client, cb: CallbackQuery):
        if not is_admin(cb.from_user.id, ADMIN_ID):
            return await cb.answer("Admin only!", show_alert=True)

        order_id = cb.matches[0].group(1)
        order = await get_order(order_id)
        if not order:
            return await cb.answer("Order not found!", show_alert=True)

        await update_order(order_id, {"status": "retry_domain"})

        retry_btn = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        "🔄 Send New Domain Name",
                        callback_data=f"usr_retrydom_{order_id}",
                    )
                ]
            ]
        )
        try:
            await client.send_message(
                chat_id=order["user_id"],
                text=(
                    "⚠️ **DOMAIN ALREADY TAKEN!**\n"
                    "━━━━━━━━━━━━━━━━━━━━\n"
                    f"❌ `{order['domain']}` is already registered/unavailable.\n"
                    "💡 Your coins are safe! Tap below and send a **new available domain name**:"
                ),
                reply_markup=retry_btn,
                parse_mode=ParseMode.MARKDOWN,
            )
        except Exception:
            pass

        await cb.message.edit_text(
            cb.message.text + "\n\n⚠️ **RESULT: ALREADY TAKEN (Retry Sent to User)**",
            parse_mode=ParseMode.MARKDOWN,
        )
        await cb.answer("User prompted to send a new domain!", show_alert=True)

    @app.on_callback_query(filters.regex(r"^ord_bademail_(ORD\d+)$"))
    async def ord_bademail_cb(client: Client, cb: CallbackQuery):
        if not is_admin(cb.from_user.id, ADMIN_ID):
            return await cb.answer("Admin only!", show_alert=True)

        order_id = cb.matches[0].group(1)
        order = await get_order(order_id)
        if not order:
            return await cb.answer("Order not found!", show_alert=True)
        if order["status"] == "refunded":
            return await cb.answer("Already refunded!", show_alert=True)

        await update_order(order_id, {"status": "refunded"})
        refund_amount = order["coins_paid"]
        await update_user_coins(order["user_id"], refund_amount)

        try:
            await client.send_message(
                chat_id=order["user_id"],
                text=(
                    "❌ **ORDER REJECTED — INVALID ACCOUNT / EMAIL**\n"
                    "━━━━━━━━━━━━━━━━━━━━\n"
                    f"📧 **Submitted Account:** `{order['account_email']}`\n"
                    f"🌐 **Domain:** `{order['domain']}`\n"
                    f"🪙 **Refunded:** `+{refund_amount} Coins`\n"
                    "━━━━━━━━━━━━━━━━━━━━\n"
                    "Your coins have been returned to your wallet. Please verify your provider account details and claim again."
                ),
                parse_mode=ParseMode.MARKDOWN,
            )
        except Exception:
            pass

        await cb.message.edit_text(
            cb.message.text + f"\n\n❌ **RESULT: INVALID EMAIL ({refund_amount} Coins Refunded)**",
            parse_mode=ParseMode.MARKDOWN,
        )
        await cb.answer("Rejected & coins refunded!", show_alert=True)


# ================= ADMIN TEXT INPUT HANDLER =================
async def handle_admin_input(client: Client, message: Message, ADMIN_ID: int) -> bool:
    user_id = message.from_user.id
    if user_id != ADMIN_ID or user_id not in ADMIN_STATE:
        return False

    if message.text and message.text.strip().lower() == "/cancel":
        ADMIN_STATE.pop(user_id, None)
        text, pending = await build_admin_dashboard_text()
        await message.reply_text(
            f"❌ Cancelled.\n\n{text}",
            reply_markup=admin_main_keyboard(pending),
            parse_mode=ParseMode.MARKDOWN,
        )
        return True

    state = ADMIN_STATE[user_id]
    step = state["step"]

    # --- Add FSub Channel ---
    if step == "fsub_id":
        raw_chat = message.text.strip()
        try:
            chat_identifier = int(raw_chat) if raw_chat.lstrip("-").isdigit() else raw_chat
            chat = await client.get_chat(chat_identifier)
            invite = chat.invite_link or await client.export_chat_invite_link(chat.id)
            await add_fsub_channel(chat.id, chat.title, invite)
            ADMIN_STATE.pop(user_id, None)
            _, pending = await build_admin_dashboard_text()
            await message.reply_text(
                f"✅ **FSub Channel Added!**\n\n"
                f"📌 **Title:** {chat.title}\n"
                f"🆔 **ID:** `{chat.id}`\n"
                f"🔗 **Link:** {invite}",
                reply_markup=admin_main_keyboard(pending),
                parse_mode=ParseMode.MARKDOWN,
            )
        except Exception as e:
            await message.reply_text(
                f"❌ Could not add channel! Ensure the bot is **Admin** with invite-link permission.\nError: `{e}`"
            )
        return True

    # --- Event Creation Wizard (Steps 1 to 6) ---
    if step == "evt_name":
        state["data"]["name"] = message.text.strip()
        state["step"] = "evt_desc"
        await message.reply_text(
            "📝 **STEP 2 / 6 — EVENT DESCRIPTION**\n"
            "Enter the rules, registrar info, or perks for this event:"
        )
        return True

    if step == "evt_desc":
        state["data"]["desc"] = message.text.strip()
        state["step"] = "evt_coins"
        await message.reply_text(
            "🪙 **STEP 3 / 6 — REQUIRED COINS**\n"
            "Enter total coins needed to claim a domain (number only, e.g. `5`):"
        )
        return True

    if step == "evt_coins":
        if not message.text.strip().isdigit():
            await message.reply_text("❌ Enter a valid number (e.g. `5`):")
            return True
        state["data"]["coins"] = int(message.text.strip())
        state["step"] = "evt_exts"
        await message.reply_text(
            "🌐 **STEP 4 / 6 — ALLOWED EXTENSIONS**\n"
            "Enter extensions separated by commas (e.g. `.cv, .me, .xyz`):"
        )
        return True

    if step == "evt_exts":
        raw_exts = [e.strip().lower() for e in message.text.split(",") if e.strip()]
        formatted_exts = [e if e.startswith(".") else f".{e}" for e in raw_exts]
        if not formatted_exts:
            await message.reply_text("❌ Enter at least one valid extension (e.g. `.cv, .me`):")
            return True
        state["data"]["extensions"] = formatted_exts
        state["step"] = "evt_acc_prompt"
        await message.reply_text(
            "📧 **STEP 5 / 6 — PROVIDER ACCOUNT PROMPT**\n"
            "What should the bot ask the user for their domain provider account?\n"
            "*(e.g. `Enter your Namecheap / Spaceship Account Email`)*:"
        )
        return True

    if step == "evt_acc_prompt":
        state["data"]["account_prompt"] = message.text.strip()
        state["step"] = "evt_last_date"
        await message.reply_text(
            "📅 **STEP 6 / 6 — EVENT LAST DATE**\n"
            "Enter the closing date for this event (e.g. `31 Dec 2026`):"
        )
        return True

    if step == "evt_last_date":
        state["data"]["last_date"] = message.text.strip()
        event = await create_event(state["data"])
        ADMIN_STATE.pop(user_id, None)
        _, pending = await build_admin_dashboard_text()
        exts_str = ", ".join(event["extensions"])
        await message.reply_text(
            "🎉 **NEW EVENT LIVE NOW!**\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"🏷 **Name:** {event['name']}\n"
            f"📝 **Desc:** {event['desc']}\n"
            f"🪙 **Cost:** `{event['coins']}` Coins\n"
            f"🌐 **Extensions:** `{exts_str}`\n"
            f"📧 **Prompt:** `{event['account_prompt']}`\n"
            f"📅 **Last Date:** `{event['last_date']}`",
            reply_markup=admin_main_keyboard(pending),
            parse_mode=ParseMode.MARKDOWN,
        )
        return True

    # --- Set Referral Reward ---
    if step == "set_reward":
        if not message.text.strip().isdigit():
            await message.reply_text("❌ Enter a valid positive number:")
            return True
        amt = int(message.text.strip())
        await set_ref_reward(amt)
        ADMIN_STATE.pop(user_id, None)
        _, pending = await build_admin_dashboard_text()
        await message.reply_text(
            f"✅ Referral reward set to **`+{amt}` Coins** per verified join!",
            reply_markup=admin_main_keyboard(pending),
            parse_mode=ParseMode.MARKDOWN,
        )
        return True

    # --- User Lookup & Coin Edit ---
    if step == "user_lookup":
        parts = message.text.strip().split()
        if len(parts) == 1 and parts[0].isdigit():
            target = await get_user(int(parts[0]))
            if not target:
                await message.reply_text("❌ User not found. Send another ID or /cancel:")
                return True
            ADMIN_STATE.pop(user_id, None)
            _, pending = await build_admin_dashboard_text()
            await message.reply_text(
                "👤 **USER PROFILE DETAILS**\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                f"🆔 **ID:** `{target['user_id']}`\n"
                f"📛 **Name:** {target['first_name']} (@{target.get('username') or 'N/A'})\n"
                f"🪙 **Coins:** `{target['coins']}`\n"
                f"👥 **Referrals:** `{target['referrals_count']}`\n"
                f"🌐 **Domains Claimed:** `{target['domains_claimed']}`",
                reply_markup=admin_main_keyboard(pending),
                parse_mode=ParseMode.MARKDOWN,
            )
            return True

        if len(parts) == 2 and parts[0].isdigit() and parts[1].lstrip("+-").isdigit():
            target_id, delta = int(parts[0]), int(parts[1])
            await update_user_coins(target_id, delta)
            ADMIN_STATE.pop(user_id, None)
            _, pending = await build_admin_dashboard_text()
            await message.reply_text(
                f"✅ Adjusted user `{target_id}` balance by **`{delta:+d}` Coins**.",
                reply_markup=admin_main_keyboard(pending),
                parse_mode=ParseMode.MARKDOWN,
            )
            return True

        await message.reply_text("❌ Send `USER_ID` or `USER_ID +5` / `USER_ID -2`:")
        return True

    # --- Broadcast ---
    if step == "broadcast":
        ADMIN_STATE.pop(user_id, None)
        users = await get_all_users()
        status_msg = await message.reply_text(f"📨 Broadcasting to `{len(users)}` users...")
        sent, failed = 0, 0
        for u in users:
            try:
                await message.copy(chat_id=u["user_id"])
                sent += 1
                await asyncio.sleep(0.05)
            except Exception:
                failed += 1
        _, pending = await build_admin_dashboard_text()
        await status_msg.edit_text(
            f"✅ **Broadcast Finished!**\n\n📤 Sent: `{sent}` | ⚠️ Failed: `{failed}`",
            reply_markup=admin_main_keyboard(pending),
            parse_mode=ParseMode.MARKDOWN,
        )
        return True

    return False

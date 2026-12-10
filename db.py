import os
import time
from motor.motor_asyncio import AsyncIOMotorClient

MONGO_URL = os.environ.get(
    "MONGO_DB",
    "mongodb+srv://asvm:incorrectasvm@cluster0.v2z8vnw.mongodb.net/?appName=Cluster0",
)

client = AsyncIOMotorClient(MONGO_URL)
# Database name in MongoDB Cluster0 set to `domain`
db = client["domain"]

users_col = db["users"]
fsub_col = db["fsub_channels"]
events_col = db["events"]
orders_col = db["orders"]
settings_col = db["settings"]


# ================= USER MANAGEMENT =================
async def get_user(user_id: int):
    return await users_col.find_one({"user_id": user_id})


async def create_user(user_id: int, first_name: str, username: str, referred_by: int = None):
    existing = await get_user(user_id)
    if existing:
        await users_col.update_one(
            {"user_id": user_id},
            {"$set": {"first_name": first_name, "username": username or ""}},
        )
        return existing, False

    user_doc = {
        "user_id": user_id,
        "first_name": first_name,
        "username": username or "",
        "coins": 0,
        "referred_by": referred_by if (referred_by and referred_by != user_id) else None,
        "ref_verified": False,
        "referrals_count": 0,
        "domains_claimed": 0,
        "joined_at": int(time.time()),
    }
    await users_col.insert_one(user_doc)
    return user_doc, True


async def verify_and_reward_referral(user_id: int):
    """Credits referral coins ONLY after the referred user joins all required FSub channels."""
    user = await get_user(user_id)
    if not user or user.get("ref_verified") or not user.get("referred_by"):
        return None

    referrer_id = user["referred_by"]
    await users_col.update_one({"user_id": user_id}, {"$set": {"ref_verified": True}})

    reward_per_ref = await get_ref_reward()
    await users_col.update_one(
        {"user_id": referrer_id},
        {"$inc": {"coins": reward_per_ref, "referrals_count": 1}},
    )
    return referrer_id, reward_per_ref


async def update_user_coins(user_id: int, amount: int):
    await users_col.update_one({"user_id": user_id}, {"$inc": {"coins": amount}})


async def get_top_referrers(limit: int = 10):
    return (
        await users_col.find({"referrals_count": {"$gt": 0}})
        .sort([("referrals_count", -1), ("domains_claimed", -1)])
        .to_list(length=limit)
    )


async def get_all_users():
    return await users_col.find({}).to_list(length=None)


async def get_bot_stats():
    total_users = await users_col.count_documents({})
    verified_refs = await users_col.count_documents({"ref_verified": True})
    total_orders = await orders_col.count_documents({})
    pending_orders = await orders_col.count_documents({"status": "pending"})
    approved_orders = await orders_col.count_documents({"status": "approved"})
    return {
        "total_users": total_users,
        "verified_refs": verified_refs,
        "total_orders": total_orders,
        "pending_orders": pending_orders,
        "approved_orders": approved_orders,
    }


# ================= SETTINGS =================
async def get_ref_reward() -> int:
    doc = await settings_col.find_one({"_id": "config"})
    return doc.get("ref_reward", 1) if doc else 1


async def set_ref_reward(amount: int):
    await settings_col.update_one(
        {"_id": "config"}, {"$set": {"ref_reward": amount}}, upsert=True
    )


# ================= FORCE SUBSCRIBE =================
async def add_fsub_channel(chat_id: int, title: str, invite_link: str):
    await fsub_col.update_one(
        {"chat_id": chat_id},
        {"$set": {"chat_id": chat_id, "title": title, "invite_link": invite_link}},
        upsert=True,
    )


async def remove_fsub_channel(chat_id: int):
    await fsub_col.delete_one({"chat_id": chat_id})


async def get_fsub_channels():
    return await fsub_col.find({}).to_list(length=50)


# ================= EVENTS MANAGEMENT =================
async def create_event(data: dict):
    await events_col.update_many({"active": True}, {"$set": {"active": False}})
    event_id = f"EVT_{int(time.time())}"
    doc = {
        "event_id": event_id,
        "name": data["name"],
        "desc": data["desc"],
        "coins": int(data["coins"]),
        "extensions": data["extensions"],
        "account_prompt": data["account_prompt"],
        "last_date": data["last_date"],
        "active": True,
        "created_at": int(time.time()),
    }
    await events_col.insert_one(doc)
    return doc


async def get_active_event():
    return await events_col.find_one({"active": True})


async def get_all_events():
    return await events_col.find({}).sort("created_at", -1).to_list(length=50)


async def toggle_event_status(event_id: str, active: bool):
    if active:
        await events_col.update_many({"active": True}, {"$set": {"active": False}})
    await events_col.update_one({"event_id": event_id}, {"$set": {"active": active}})


async def delete_event(event_id: str):
    await events_col.delete_one({"event_id": event_id})


# ================= ORDERS MANAGEMENT =================
async def create_order(user_id: int, username: str, event: dict, account_email: str, domain: str):
    order_id = f"ORD{int(time.time())}{str(user_id)[-3:]}"
    doc = {
        "order_id": order_id,
        "user_id": user_id,
        "username": username,
        "event_id": event["event_id"],
        "event_name": event["name"],
        "coins_paid": event["coins"],
        "account_email": account_email,
        "domain": domain,
        "status": "pending",  # pending | approved | retry_domain | refunded
        "created_at": int(time.time()),
    }
    await orders_col.insert_one(doc)
    return doc


async def get_order(order_id: str):
    return await orders_col.find_one({"order_id": order_id})


async def get_pending_orders():
    return await orders_col.find({"status": "pending"}).sort("created_at", 1).to_list(length=30)


async def update_order(order_id: str, updates: dict):
    await orders_col.update_one({"order_id": order_id}, {"$set": updates})


async def get_user_orders(user_id: int):
    return await orders_col.find({"user_id": user_id}).sort("created_at", -1).to_list(length=20)

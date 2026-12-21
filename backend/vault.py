"""Encrypted per-workspace credential vault (Fernet). Secrets never leave the backend; responses only carry masked values."""
import json
import os

from cryptography.fernet import Fernet

from engine import now, uid

db = None  # set by ecosystem.init


def _f() -> Fernet:
    return Fernet(os.environ["TEAMLO_VAULT_KEY"].encode())


def mask(v: str) -> str:
    v = str(v or "")
    return "••••" + v[-4:] if len(v) > 8 else "••••"


async def audit(ws_id: str, key: str, action: str, detail: str = ""):
    await db.vault_audit.insert_one({"id": uid(), "workspace_id": ws_id, "key": key, "action": action, "detail": detail[:300], "created_at": now()})


async def put(ws_id: str, key: str, fields: dict, secret_fields: list[str]):
    enc = _f().encrypt(json.dumps(fields).encode()).decode()
    masked = {k: (mask(v) if k in secret_fields else str(v)) for k, v in fields.items()}
    existing = await db.credentials.find_one({"workspace_id": ws_id, "key": key})
    doc = {"enc": enc, "masked": masked, "updated_at": now()}
    if existing:
        doc["rotated_at"] = now()
        await db.credentials.update_one({"_id": existing["_id"]}, {"$set": doc})
        await audit(ws_id, key, "rotated")
    else:
        await db.credentials.insert_one({"id": uid(), "workspace_id": ws_id, "key": key, "status": "untested", "created_at": now(), **doc})
        await audit(ws_id, key, "stored")


async def get(ws_id: str, key: str) -> dict | None:
    d = await db.credentials.find_one({"workspace_id": ws_id, "key": key}, {"_id": 0, "enc": 1})
    if not d:
        return None
    try:
        return json.loads(_f().decrypt(d["enc"].encode()))
    except Exception:  # noqa: BLE001
        return None


async def set_status(ws_id: str, key: str, status: str, account: str | None = None, error: str | None = None):
    await db.credentials.update_one({"workspace_id": ws_id, "key": key},
                                    {"$set": {"status": status, "account": account, "last_error": error, "last_test_at": now()}})


async def remove(ws_id: str, key: str):
    await db.credentials.delete_one({"workspace_id": ws_id, "key": key})
    await audit(ws_id, key, "deleted")


async def listing(ws_id: str) -> dict:
    return {c["key"]: c for c in await db.credentials.find({"workspace_id": ws_id}, {"_id": 0, "enc": 0}).to_list(100)}

"""TEAMLO AI ecosystem routes: agent hub, engagement, agent workspaces, orchestrator, documents, browser,
connector marketplace, model gateway settings, admin analytics, demand-based evolution and privacy controls."""
import asyncio
import hashlib
import hmac
import json
import os
import re
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

import browser
import docgen
import engine
import gateway
import integrations_hub as ih
import vault
from engine import activity, emit, notify, now, parse_json, uid
from hub_catalog import CATS, HUB_AGENTS, HUB_CATEGORIES, build_agent, slug, trademark_flag
from storage import APP_NAME, get_object, put_object

router = APIRouter()
db = None
_bg: set = set()
LIST_FIELDS = {"_id": 0, "id": 1, "name": 1, "role": 1, "category": 1, "focus": 1, "icon": 1, "color_hue": 1, "monogram": 1, "tagline": 1,
               "likes": 1, "ratings_count": 1, "rating_sum": 1, "uses": 1, "source": 1, "active": 1, "created_at": 1, "web_search": 1}
OWNER_PERMS = {"gmail": ["read_emails", "draft_emails", "send_emails"], "googlecalendar": ["access_calendar"], "notion": ["external_actions"]}


def bg(coro):
    t = asyncio.create_task(coro)
    _bg.add(t)
    t.add_done_callback(_bg.discard)


async def W(authorization: str = Header(None)):
    import server
    return await server.ws_dep(authorization)


async def ADMIN(w=Depends(W)):
    if not w.get("is_owner"):
        raise HTTPException(403, "Admin access required. Unlock it in Settings with the owner key.")
    return w


_rl: dict = defaultdict(deque)


async def limit(w, kind="engage", n=40):
    q, t = _rl[(w["id"], kind)], time.time()
    while q and t - q[0] > 60:
        q.popleft()
    if len(q) >= n:
        await db.engagement_flags.insert_one({"id": uid(), "workspace_id": w["id"], "reason": f"rate limit hit ({kind})", "created_at": now()})
        raise HTTPException(429, "Too many actions. Please slow down.")
    q.append(t)


async def init(database):
    global db
    db = database
    vault.db = gateway.db = browser.db = database
    engine.TOOL_HOOK = tool_hook
    engine.ORCH = orchestrate
    for coll, keys, uniq in [("hub_agents", [("id", 1)], True), ("hub_likes", [("workspace_id", 1), ("agent_id", 1)], True),
                             ("hub_favorites", [("workspace_id", 1), ("agent_id", 1)], True), ("hub_ratings", [("workspace_id", 1), ("agent_id", 1)], True),
                             ("hub_events", [("agent_id", 1), ("created_at", -1)], False), ("hub_usage", [("workspace_id", 1), ("created_at", -1)], False),
                             ("usage_events", [("workspace_id", 1), ("created_at", -1)], False), ("documents", [("workspace_id", 1), ("created_at", -1)], False),
                             ("credentials", [("workspace_id", 1), ("key", 1)], True), ("browser_sessions", [("workspace_id", 1), ("created_at", -1)], False)]:
        try:
            await db[coll].create_index(keys, unique=uniq)
        except Exception:  # noqa: BLE001
            pass
    seeded = now()
    for a in HUB_AGENTS:
        await db.hub_agents.update_one({"id": a["id"]}, {"$setOnInsert": {**a, "likes": 0, "ratings_count": 0, "rating_sum": 0, "dist": {str(i): 0 for i in range(1, 6)},
                                                                         "uses": 0, "tasks_completed": 0, "created_at": seeded}}, upsert=True)


# ------------------------------------------------------------------ helpers
def avg(a):
    return round(a["rating_sum"] / a["ratings_count"], 2) if a.get("ratings_count") else None


def card(a):
    from os_modules import showcase
    return {**{k: a.get(k) for k in LIST_FIELDS if k != "_id"}, "avg_rating": avg(a), "showcase": showcase(a["id"])}


SYN = {"money": "finance", "doctor": "health", "gym": "fitness", "diet": "nutrition", "code": "coding", "program": "coding", "job": "career",
       "trip": "travel", "holiday": "travel", "startup": "business", "ads": "marketing", "law": "legal", "lawyer": "legal", "study": "education",
       "exam": "exam", "cook": "recipe", "food": "recipe", "kid": "parenting", "child": "parenting", "farm": "farming", "translate": "translator",
       "insta": "instagram", "post": "social", "invoice": "invoice", "excel": "spreadsheet", "slides": "presentation", "ppt": "presentation"}
STOPW = {"i", "need", "an", "a", "the", "for", "to", "me", "my", "want", "ai", "agent", "help", "with", "can", "you", "and", "of", "in", "on", "who", "please", "find"}


def tokens(q: str):
    out = []
    for t in re.findall(r"[a-z0-9]+", q.lower()):
        if t in STOPW or len(t) < 2:
            continue
        out.append(SYN.get(t, t))
        out.append(t)
    return list(dict.fromkeys(out))


def score(a, toks):
    hay = {"name": a["name"].lower(), "role": a["role"].lower(), "focus": a.get("focus", "").lower(), "cat": a["category"].lower()}
    s = 0.0
    for t in toks:
        stem = t[:5] if len(t) > 5 else t
        if t == hay["name"]:
            s += 10
        if stem in hay["role"]:
            s += 4
        if stem in hay["focus"]:
            s += 2.5
        if stem in hay["cat"]:
            s += 1.5
    rw = tokens(a["role"])
    if rw:
        hit = sum(1 for r in rw if any((t[:5] if len(t) > 5 else t) in r for t in toks))
        s += 3 * hit / len(rw)
        if " ".join(re.findall(r"[a-z0-9]+", a["role"].lower())) in " ".join(re.findall(r"[a-z0-9]+", " ".join(toks))):
            s += 6
    return s + min(a.get("uses", 0), 50) * 0.02 + (avg(a) or 0) * 0.1


async def search_agents(q: str, n=20, record_ws=None):
    toks = tokens(q)
    if not toks:
        return []
    agents = await db.hub_agents.find({"active": True}, LIST_FIELDS).to_list(2000)
    ranked = sorted(((score(a, toks), a) for a in agents), key=lambda x: -x[0])
    res = [{**card(a), "match": round(s, 2)} for s, a in ranked[:n] if s >= 2]
    if record_ws and (not res or res[0]["match"] < 4):
        await db.demand_events.insert_one({"id": uid(), "workspace_id": record_ws, "query": q[:200], "best": res[0]["name"] if res else None,
                                           "best_score": res[0]["match"] if res else 0, "created_at": now()})
    return res


async def hub_agent(aid):
    a = await db.hub_agents.find_one({"id": aid}, {"_id": 0})
    if not a:
        raise HTTPException(404, "Agent not found")
    return a


async def agent_settings(w, aid):
    s = await db.hub_agent_settings.find_one({"workspace_id": w["id"], "agent_id": aid}, {"_id": 0}) or {}
    return {"tone": "balanced", "length": "medium", "permission_level": "approve", "model": None, "web_search": None, **s}


def to_engine_agent(h, st):
    tools = list(h.get("integrations", [])) + (["browser"] if h.get("web_search") else [])
    perms = [p for i in tools for p in OWNER_PERMS.get(i, [])] + ["modify_tasks"]
    return {"id": h["id"], "name": h["name"], "role": h["role"], "instructions": h["instructions"], "goals": [], "skills": h.get("capabilities", []),
            "tools": tools, "permissions": perms, "memory_enabled": True, "max_steps": 6, "approval_required": [], "knowledge_file_ids": [],
            "permission_level": st.get("permission_level", "approve")}


async def track_use(w, aid, kind="chat"):
    await db.hub_agents.update_one({"id": aid}, {"$inc": {"uses": 1, **({"tasks_completed": 1} if kind == "task" else {})}})
    await db.hub_usage.insert_one({"id": uid(), "workspace_id": w["id"], "agent_id": aid, "kind": kind, "created_at": now()})
    await db.hub_events.insert_one({"id": uid(), "agent_id": aid, "type": "use", "workspace_id": w["id"], "created_at": now()})


def since(days):
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()


# ------------------------------------------------------------------ discovery
@router.get("/hub/categories")
async def categories():
    counts = {c["_id"]: c["n"] for c in await db.hub_agents.aggregate([{"$match": {"active": True}}, {"$group": {"_id": "$category", "n": {"$sum": 1}}}]).to_list(100)}
    return [{**c, "count": counts.get(c["name"], 0)} for c in HUB_CATEGORIES]


@router.get("/hub/agents")
async def list_agents(category: str = "", q: str = "", sort: Literal["default", "liked", "rated", "used", "new", "name"] = "default",
                      limit_: int = 40, offset: int = 0, w=Depends(W)):
    if q.strip():
        res = await search_agents(q, 60, w["id"])
        return {"items": [r for r in res if not category or r["category"] == category][offset:offset + limit_], "total": len(res)}
    match = {"active": True, **({"category": category} if category else {})}
    order = {"default": [("order", 1)], "liked": [("likes", -1)], "used": [("uses", -1)], "new": [("created_at", -1), ("order", -1)], "name": [("name", 1)],
             "rated": [("ratings_count", -1)]}[sort]
    total = await db.hub_agents.count_documents(match)
    items = await db.hub_agents.find(match, LIST_FIELDS).sort(order).skip(offset).limit(min(limit_, 100)).to_list(100)
    if sort == "rated":
        items.sort(key=lambda a: -(avg(a) or 0))
    return {"items": [card(a) for a in items], "total": total}


@router.get("/hub/search")
async def hub_search(q: str, w=Depends(W)):
    res = await search_agents(q, 12, w["id"])
    return {"query": q, "best": res[0] if res else None, "results": res}


async def trending(days=7, n=10):
    rows = await db.hub_events.aggregate([{"$match": {"created_at": {"$gte": since(days)}}},
                                          {"$group": {"_id": "$agent_id", "score": {"$sum": {"$cond": [{"$eq": ["$type", "like"]}, 3, {"$cond": [{"$eq": ["$type", "rate"]}, 2, 1]}]}}}},
                                          {"$sort": {"score": -1}}, {"$limit": n}]).to_list(n)
    ids = [r["_id"] for r in rows]
    agents = {a["id"]: a for a in await db.hub_agents.find({"id": {"$in": ids}}, LIST_FIELDS).to_list(n)}
    return [{**card(agents[r["_id"]]), "score": r["score"]} for r in rows if r["_id"] in agents]


@router.get("/hub/rankings")
async def rankings(w=Depends(W)):
    f = lambda q, s: db.hub_agents.find({**q, "active": True}, LIST_FIELDS).sort(s).limit(10).to_list(10)  # noqa: E731
    rated = await f({"ratings_count": {"$gt": 0}}, [("ratings_count", -1)])
    rated.sort(key=lambda a: -(avg(a) or 0))
    prev = {r["_id"]: r["n"] for r in await db.hub_events.aggregate([{"$match": {"created_at": {"$gte": since(14), "$lt": since(7)}}},
                                                                     {"$group": {"_id": "$agent_id", "n": {"$sum": 1}}}]).to_list(2000)}
    cur = await trending(7, 40)
    rising = sorted([dict(a, growth=a["score"] - prev.get(a["id"], 0)) for a in cur], key=lambda a: -a["growth"])[:10]
    return {"most_liked": [card(a) for a in await f({"likes": {"$gt": 0}}, [("likes", -1)])], "top_rated": [card(a) for a in rated],
            "most_used": [card(a) for a in await f({"uses": {"$gt": 0}}, [("uses", -1)])], "trending": cur[:10],
            "rising": [a for a in rising if a["growth"] > 0], "recently_popular": await trending(2, 10),
            "recently_added": [card(a) for a in await f({"source": {"$ne": "catalog"}}, [("created_at", -1)])]}


@router.get("/hub/me")
async def hub_me(w=Depends(W)):
    favs = [f["agent_id"] for f in await db.hub_favorites.find({"workspace_id": w["id"]}, {"_id": 0}).sort("created_at", -1).to_list(200)]
    recent = []
    for u in await db.hub_usage.aggregate([{"$match": {"workspace_id": w["id"]}}, {"$sort": {"created_at": -1}},
                                           {"$group": {"_id": "$agent_id", "last": {"$first": "$created_at"}}}, {"$sort": {"last": -1}}, {"$limit": 12}]).to_list(12):
        recent.append(u["_id"])
    agents = {a["id"]: a for a in await db.hub_agents.find({"id": {"$in": favs + recent}}, LIST_FIELDS).to_list(300)}
    return {"favorites": [card(agents[i]) for i in favs if i in agents], "recent": [card(agents[i]) for i in recent if i in agents]}


@router.get("/hub/recommended")
async def recommended(q: str = "", w=Depends(W)):
    if q.strip():
        return {"reason": "Matches your task", "items": (await search_agents(q, 6, w["id"]))}
    cats = [c["_id"] for c in await db.hub_usage.aggregate([{"$match": {"workspace_id": w["id"]}}, {"$lookup": {"from": "hub_agents", "localField": "agent_id", "foreignField": "id", "as": "a"}},
                                                             {"$unwind": "$a"}, {"$group": {"_id": "$a.category", "n": {"$sum": 1}}}, {"$sort": {"n": -1}}, {"$limit": 3}]).to_list(3)]
    used = set(await db.hub_usage.distinct("agent_id", {"workspace_id": w["id"]}))
    if cats:
        items = await db.hub_agents.find({"category": {"$in": cats}, "id": {"$nin": list(used)}, "active": True}, LIST_FIELDS).sort([("uses", -1), ("likes", -1), ("order", 1)]).limit(10).to_list(10)
        return {"reason": "Based on the categories you use", "items": [card(a) for a in items]}
    items = await db.hub_agents.find({"active": True}, LIST_FIELDS).sort([("uses", -1), ("likes", -1), ("order", 1)]).limit(200).to_list(200)
    seen, out = set(), []
    for a in items:
        if a["category"] not in seen:
            seen.add(a["category"])
            out.append(card(a))
    return {"reason": "Top agent in each category (no usage history yet)", "items": out[:12]}


@router.get("/hub/agents/{aid}")
async def agent_profile(aid: str, w=Depends(W)):
    a = await hub_agent(aid)
    users = len(await db.hub_usage.distinct("workspace_id", {"agent_id": aid}))
    fb = await db.hub_feedback.aggregate([{"$match": {"agent_id": aid}}, {"$group": {"_id": None, "n": {"$sum": 1}, "yes": {"$sum": {"$cond": ["$helpful", 1, 0]}}}}]).to_list(1)
    me = {"liked": bool(await db.hub_likes.find_one({"workspace_id": w["id"], "agent_id": aid})),
          "favorite": bool(await db.hub_favorites.find_one({"workspace_id": w["id"], "agent_id": aid})),
          "rating": (await db.hub_ratings.find_one({"workspace_id": w["id"], "agent_id": aid}, {"_id": 0, "stars": 1}) or {}).get("stars")}
    avail = await engine.available_integrations(w)
    similar = [r for r in await search_agents(f"{a['role']} {a['focus']}", 7) if r["id"] != aid][:5]
    from os_modules import showcase
    return {**a, "avg_rating": avg(a), "showcase": showcase(aid), "stats": {"likes": a["likes"], "ratings": a["ratings_count"], "avg_rating": avg(a), "distribution": a.get("dist", {}),
                                                  "users": users, "uses": a["uses"], "tasks_completed": a.get("tasks_completed", 0),
                                                  "feedback": fb[0]["n"] if fb else 0, "satisfaction": round(100 * fb[0]["yes"] / fb[0]["n"]) if fb else None},
            "me": me, "settings_mine": await agent_settings(w, aid), "similar": similar,
            "integration_status": [{"key": k, "name": ih.BY_KEY.get(k, {}).get("name", k), "connected": k in avail} for k in a.get("integrations", [])],
            "tools": engine.agent_tools(to_engine_agent(a, {}), avail)}


@router.post("/hub/agents/{aid}/like")
async def like(aid: str, w=Depends(W)):
    await limit(w)
    await hub_agent(aid)
    if await db.hub_likes.find_one_and_delete({"workspace_id": w["id"], "agent_id": aid}):
        await db.hub_agents.update_one({"id": aid}, {"$inc": {"likes": -1}})
        liked = False
    else:
        try:
            await db.hub_likes.insert_one({"workspace_id": w["id"], "agent_id": aid, "created_at": now()})
        except Exception:  # noqa: BLE001  duplicate prevented by unique index
            raise HTTPException(409, "Already liked")
        await db.hub_agents.update_one({"id": aid}, {"$inc": {"likes": 1}})
        await db.hub_events.insert_one({"id": uid(), "agent_id": aid, "type": "like", "workspace_id": w["id"], "created_at": now()})
        liked = True
        ws_age = await db.workspaces.find_one({"id": w["id"]}, {"_id": 0, "created_at": 1})
        recent = await db.hub_likes.count_documents({"workspace_id": w["id"], "created_at": {"$gte": since(1 / 24)}})
        if recent > 25 or (ws_age and ws_age["created_at"] > since(1 / 144) and recent > 10):
            await db.engagement_flags.insert_one({"id": uid(), "workspace_id": w["id"], "reason": f"{recent} likes within an hour", "created_at": now()})
    return {"liked": liked, "likes": (await hub_agent(aid))["likes"]}


@router.post("/hub/agents/{aid}/favorite")
async def favorite(aid: str, w=Depends(W)):
    await limit(w)
    await hub_agent(aid)
    if await db.hub_favorites.find_one_and_delete({"workspace_id": w["id"], "agent_id": aid}):
        return {"favorite": False}
    await db.hub_favorites.insert_one({"workspace_id": w["id"], "agent_id": aid, "created_at": now()})
    return {"favorite": True}


class RateIn(BaseModel):
    stars: int = Field(..., ge=1, le=5)


@router.post("/hub/agents/{aid}/rate")
async def rate(aid: str, body: RateIn, w=Depends(W)):
    await limit(w)
    await hub_agent(aid)
    old = await db.hub_ratings.find_one({"workspace_id": w["id"], "agent_id": aid})
    if old:
        await db.hub_ratings.update_one({"_id": old["_id"]}, {"$set": {"stars": body.stars, "updated_at": now()}})
        await db.hub_agents.update_one({"id": aid}, {"$inc": {"rating_sum": body.stars - old["stars"], f"dist.{old['stars']}": -1, f"dist.{body.stars}": 1}})
    else:
        await db.hub_ratings.insert_one({"workspace_id": w["id"], "agent_id": aid, "stars": body.stars, "created_at": now()})
        await db.hub_agents.update_one({"id": aid}, {"$inc": {"rating_sum": body.stars, "ratings_count": 1, f"dist.{body.stars}": 1}})
    await db.hub_events.insert_one({"id": uid(), "agent_id": aid, "type": "rate", "stars": body.stars, "workspace_id": w["id"], "created_at": now()})
    a = await hub_agent(aid)
    return {"rating": body.stars, "avg_rating": avg(a), "ratings": a["ratings_count"], "distribution": a["dist"]}


class FeedbackIn(BaseModel):
    helpful: bool
    liked: str = Field("", max_length=1000)
    improve: str = Field("", max_length=1000)
    ref: Optional[str] = None


@router.post("/hub/agents/{aid}/feedback")
async def feedback(aid: str, body: FeedbackIn, w=Depends(W)):
    await limit(w)
    await hub_agent(aid)
    fb = {"id": uid(), "workspace_id": w["id"], "agent_id": aid, **body.model_dump(), "reported": False, "created_at": now()}
    await db.hub_feedback.insert_one(fb.copy())
    fb.pop("workspace_id")
    return fb


class ReportIn(BaseModel):
    reason: str = Field(..., min_length=3, max_length=500)


@router.post("/hub/feedback/{fid}/report")
async def report_feedback(fid: str, body: ReportIn, w=Depends(W)):
    r = await db.hub_feedback.update_one({"id": fid}, {"$set": {"reported": True}, "$push": {"reports": {"by": w["id"], "reason": body.reason, "at": now()}}})
    if not r.matched_count:
        raise HTTPException(404, "Feedback not found")
    return {"ok": True}


class AgentSettingsIn(BaseModel):
    tone: Literal["friendly", "balanced", "formal"] = "balanced"
    length: Literal["short", "medium", "detailed"] = "medium"
    permission_level: Literal["read_only", "draft_only", "approve", "autonomous"] = "approve"
    model: Optional[str] = None
    web_search: Optional[bool] = None


@router.put("/hub/agents/{aid}/settings")
async def put_agent_settings(aid: str, body: AgentSettingsIn, w=Depends(W)):
    await hub_agent(aid)
    await db.hub_agent_settings.update_one({"workspace_id": w["id"], "agent_id": aid}, {"$set": body.model_dump()}, upsert=True)
    await activity(w["id"], "agent", f"Settings updated for agent {aid}", aid)
    return body.model_dump()


# ------------------------------------------------------------------ agent workspace chat
@router.get("/hub/agents/{aid}/conversations")
async def agent_convs(aid: str, w=Depends(W)):
    return await db.conversations.find({"workspace_id": w["id"], "agent_id": aid}, {"_id": 0}).sort("updated_at", -1).to_list(100)


@router.post("/hub/agents/{aid}/conversations")
async def new_agent_conv(aid: str, w=Depends(W)):
    a = await hub_agent(aid)
    c = {"id": uid(), "workspace_id": w["id"], "agent_id": aid, "agent_name": a["name"], "title": "New conversation", "created_at": now(), "updated_at": now()}
    await db.conversations.insert_one(c.copy())
    return c


class HubMsgIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=8000)
    file_ids: List[str] = []


async def file_text(ws_id, file_ids):
    parts = []
    for f in await db.files.find({"workspace_id": ws_id, "id": {"$in": file_ids}, "is_deleted": False}, {"_id": 0}).to_list(5):
        try:
            data, _ = await run_in_threadpool(get_object, f["storage_path"])
            t = docgen.extract_text(data, f.get("content_type", ""), f["original_filename"])
        except Exception as e:  # noqa: BLE001
            t = f"(could not read: {e})"
        parts.append(f"--- {f['original_filename']} ---\n{(t or '(binary file: no readable text)')[:6000]}")
    return "\n".join(parts)


@router.post("/hub/conversations/{cid}/messages")
async def agent_message(cid: str, body: HubMsgIn, w=Depends(W)):
    conv = await db.conversations.find_one({"id": cid, "workspace_id": w["id"]}, {"_id": 0})
    if not conv or not conv.get("agent_id"):
        raise HTTPException(404, "Conversation not found")
    a = await hub_agent(conv["agent_id"])
    st = await agent_settings(w, a["id"])
    hist = [{"role": m["role"], "content": m["content"]} for m in await db.messages.find({"conversation_id": cid}, {"_id": 0}).sort("created_at", -1).to_list(30)][::-1]
    imgs = []
    for f in await db.files.find({"workspace_id": w["id"], "id": {"$in": body.file_ids}, "is_deleted": False, "content_type": {"$regex": "^image/"}}, {"_id": 0}).to_list(4):
        import base64 as _b64
        data, _ = await run_in_threadpool(get_object, f["storage_path"])
        imgs.append(_b64.b64encode(data).decode())
    img_ids = [f["id"] for f in await db.files.find({"workspace_id": w["id"], "id": {"$in": body.file_ids}, "content_type": {"$regex": "^image/"}}, {"_id": 0, "id": 1}).to_list(4)]
    attach = await file_text(w["id"], [i for i in body.file_ids if i not in img_ids]) if body.file_ids else ""
    user_text = body.text + (f"\n\n[Attached files]\n{attach}" if attach else "")
    names = [f["original_filename"] for f in await db.files.find({"workspace_id": w["id"], "id": {"$in": body.file_ids}}, {"_id": 0, "original_filename": 1}).to_list(5)]
    await db.messages.insert_one({"id": uid(), "workspace_id": w["id"], "conversation_id": cid, "role": "user", "content": user_text, "display": body.text,
                                  "attachments": names, "created_at": now()})
    if conv["title"] == "New conversation":
        await db.conversations.update_one({"id": cid}, {"$set": {"title": body.text[:50]}})
    share = (w.get("settings") or {}).get("share_memory_between_agents", False)
    mq = {"workspace_id": w["id"], **({} if share else {"$or": [{"agent_id": None}, {"agent_id": a["id"]}]})}
    mems = "\n".join(f"- {m['content']}" for m in await db.memory.find(mq, {"_id": 0}).sort("updated_at", -1).to_list(10)) if (w.get("settings") or {}).get("memory_enabled", True) else ""
    web = a.get("web_search") if st.get("web_search") is None else st["web_search"]
    system = (f"{a['instructions']}\nTone: {st['tone']}. Answer length: {st['length']}. Supported languages: {', '.join(a['languages'])}; reply in the user's language.\n"
              f"Capabilities: {'; '.join(a['capabilities'])}.\n{'You can search the web: cite sources as markdown links.' if web else 'You have no live web access in this chat; say so if current data is needed.'}\n"
              f"Known about the user (memory):\n{mems or '-'}\nFor multi-step tasks with tools or documents, suggest the user taps 'Run as task'. Use concise markdown.")

    async def events():
        reply, meta = [], {}
        try:
            async for kind, val in gateway.stream(w, system, user_text, hist, web=bool(web) and not imgs, agent_id=a["id"], model="emergent:gemini:gemini-3.5-flash" if imgs else st.get("model"), images=imgs):
                if kind == "delta":
                    reply.append(val)
                    yield f"data: {json.dumps({'delta': val})}\n\n"
                else:
                    meta = val
        except Exception as e:  # noqa: BLE001
            yield f"data: {json.dumps({'error': str(e)[:300]})}\n\n"
        if reply:
            mid = uid()
            await db.messages.insert_one({"id": mid, "workspace_id": w["id"], "conversation_id": cid, "role": "assistant", "content": "".join(reply),
                                          "model": meta.get("model"), "created_at": now()})
            await db.conversations.update_one({"id": cid}, {"$set": {"updated_at": now()}})
            await track_use(w, a["id"])
            yield f"data: {json.dumps({'meta': {**meta, 'message_id': mid}})}\n\n"
        yield f"data: {json.dumps({'done': True})}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


class AgentTaskIn(BaseModel):
    input: str = Field(..., min_length=1, max_length=8000)


@router.post("/hub/agents/{aid}/run")
async def run_hub_agent(aid: str, body: AgentTaskIn, w=Depends(W)):
    """Run a single specialist as a task with its tools (uses the orchestrator with that agent pinned)."""
    a = await hub_agent(aid)
    return await start_orchestration(w, body.input, "none", pinned=a["id"])


# ------------------------------------------------------------------ orchestrator
class OrchIn(BaseModel):
    command: str = Field(..., min_length=3, max_length=8000)
    output_format: Literal["auto", "none", "pdf", "docx", "xlsx", "pptx", "md", "csv"] = "auto"


async def start_orchestration(w, command, fmt, pinned=None):
    run = {"id": uid(), "workspace_id": w["id"], "kind": "orchestrated", "title": command.strip().split("\n")[0][:120], "input": command,
           "output_format": fmt, "pinned_agent": pinned, "agent_id": None, "team_id": None, "task_id": None, "workflow_id": None,
           "executor": "Chief Orchestrator", "status": "planning", "control": None, "step": 0, "max_steps": 0, "plan": [],
           "progress": {"done": 0, "total": 1}, "tool_usage": {}, "output": None, "error": None, "document_id": None,
           "created_at": now(), "updated_at": now(), "started_at": None, "completed_at": None}
    import os_modules
    run["task_id"] = await os_modules.register_task(w["id"], run["title"], "Multi-agent" if not pinned else "Agent workspace", "Chief Orchestrator" if not pinned else pinned, run["id"], "in_progress", command)
    await db.runs.insert_one(run.copy())
    await db.workspaces.update_one({"id": w["id"]}, {"$inc": {"usage.runs": 1}})
    await activity(w["id"], "run", f"Orchestration started: {run['title']}", run["id"])
    engine.start(run["id"])
    run.pop("_id", None)
    return run


@router.post("/orchestrate")
async def post_orchestrate(body: OrchIn, w=Depends(W)):
    await limit(w, "run", 10)
    return await start_orchestration(w, body.command, body.output_format)


async def set_sub(run_id, sid, **kv):
    await db.runs.update_one({"id": run_id, "plan.id": sid}, {"$set": {f"plan.$.{k}": v for k, v in kv.items()}})


async def orchestrate(ws, run) -> str:
    rid = run["id"]
    if run.get("pinned_agent"):
        h = await hub_agent(run["pinned_agent"])
        plan = {"understanding": run["input"][:200], "subtasks": [{"id": "s1", "title": run["title"], "agent_id": h["id"], "instruction": run["input"], "depends_on": []}],
                "deliverable": run.get("output_format", "none")}
        short = [card(h)]
    else:
        short = await search_agents(run["input"], 15, ws["id"])
        if len(short) < 5:
            short += [card(a) for a in await db.hub_agents.find({"id": {"$in": ["ag-quorix", "ag-verification-analyst", "ag-report-synthesizer"]}}, LIST_FIELDS).to_list(5)]
        roster = "\n".join(f"- {a['id']}: {a['name']} ({a['role']}; {a['focus']})" for a in short[:18])
        await emit(rid, "info", f"Chief Orchestrator shortlisted {len(short)} specialists", "Chief Orchestrator")
        raw = await engine.llm(ws["id"], "You are the TEAMLO AI Chief Orchestrator. Break the request into 2-6 subtasks and assign each to the best specialist from the ROSTER (use ids exactly). "
                               'Reply ONLY JSON: {"understanding":"...","subtasks":[{"id":"s1","title":"...","agent_id":"ag-...","instruction":"precise instruction","depends_on":[]}],'
                               '"deliverable":"none|pdf|docx|xlsx|pptx|md|csv","missing_specialist":"short description or null"}. Choose a deliverable file only if the user wants a report/document/sheet/deck.',
                               f"ROSTER:\n{roster}\n\nREQUEST:\n{run['input']}")
        plan = parse_json(raw) or {}
        if not plan.get("subtasks"):
            plan = {"understanding": run["input"][:200], "subtasks": [{"id": "s1", "title": run["title"], "agent_id": short[0]["id"] if short else "ag-quorix", "instruction": run["input"], "depends_on": []}],
                    "deliverable": "none"}
        if plan.get("missing_specialist"):
            await db.demand_events.insert_one({"id": uid(), "workspace_id": ws["id"], "query": str(plan["missing_specialist"])[:200], "best": None, "best_score": 0, "source": "orchestrator", "created_at": now()})
    valid = {a["id"] for a in short}
    subs = []
    for i, s in enumerate(plan["subtasks"][:6]):
        aid = s.get("agent_id") if s.get("agent_id") in valid else (short[0]["id"] if short else "ag-quorix")
        h = await db.hub_agents.find_one({"id": aid}, {"_id": 0, "name": 1})
        subs.append({"id": str(s.get("id") or f"s{i + 1}"), "title": str(s.get("title", f"Step {i + 1}"))[:120], "agent_id": aid, "agent_name": (h or {}).get("name", aid),
                     "instruction": str(s.get("instruction") or run["input"]), "depends_on": [str(d) for d in s.get("depends_on", [])], "status": "pending", "output": None})
    fmt = run.get("output_format") or "auto"
    deliverable = plan.get("deliverable") if fmt == "auto" else fmt
    total = len(subs) + (2 if len(subs) > 1 else 0) + (1 if deliverable not in (None, "none") else 0)
    await db.runs.update_one({"id": rid}, {"$set": {"plan": subs, "understanding": plan.get("understanding"), "deliverable": deliverable, "progress": {"done": 0, "total": total}}})
    await emit(rid, "plan", f"Plan: {len(subs)} subtask(s) — " + "; ".join(f"{s['agent_name']}: {s['title']}" for s in subs), "Chief Orchestrator")
    outputs, done = {}, 0
    for s in engine.order_members([{**s, "agent_id": s["id"]} for s in subs]):
        s = next(x for x in subs if x["id"] == s["id"])
        await engine.checkpoint(run)
        h = await hub_agent(s["agent_id"])
        st = await agent_settings(ws, h["id"])
        await set_sub(rid, s["id"], status="running", started_at=now())
        await emit(rid, "team_step", f"{h['name']} started: {s['title']}", h["name"])
        ctx = "\n\n".join(f"Output from {outputs[d]['name']} ({d}):\n{outputs[d]['output'][:3000]}" for d in s["depends_on"] if d in outputs)
        try:
            out = await engine.run_agent(ws, run, to_engine_agent(h, st), s["instruction"], f"\nOverall request: {run['input']}\n{ctx}")
            outputs[s["id"]] = {"name": h["name"], "output": out}
            await set_sub(rid, s["id"], status="completed", output=out[:6000], completed_at=now())
            await track_use(ws, h["id"], "task")
            await emit(rid, "output", out, h["name"])
        except engine.Stopped:
            await set_sub(rid, s["id"], status="stopped")
            raise
        except Exception as e:  # noqa: BLE001
            await set_sub(rid, s["id"], status="failed", output=str(e)[:500])
            await emit(rid, "error", f"{h['name']} failed: {e}", h["name"])
        done += 1
        await db.runs.update_one({"id": rid}, {"$set": {"progress": {"done": done, "total": total}, f"member_outputs.{s['id']}": outputs.get(s["id"])}})
    if not outputs:
        raise RuntimeError("Every subtask failed; see the agent activity for details")
    combined = "\n\n".join(f"## {v['name']}\n{v['output']}" for v in outputs.values())
    final = combined
    if len(outputs) > 1:
        await engine.checkpoint(run)
        await emit(rid, "team_step", "Verifying outputs for contradictions and unsupported claims", "Verification")
        notes = await engine.llm(ws["id"], "You are a strict verifier. List contradictions, unsupported numbers or claims without sources across these outputs. Be brief; reply 'No issues found' if none.", combined[:14000])
        await emit(rid, "output", notes, "Verification")
        done += 1
        await engine.checkpoint(run)
        await emit(rid, "team_step", "Combining results into one response", "Chief Orchestrator")
        final = await engine.llm(ws["id"], "You are the TEAMLO AI Chief Orchestrator. Merge the specialists' REAL outputs into one consolidated, well-structured markdown answer. "
                                 "Resolve conflicts using the verifier notes; keep source links; never add work that was not done.",
                                 f"REQUEST:\n{run['input']}\n\nOUTPUTS:\n{combined[:14000]}\n\nVERIFIER NOTES:\n{notes[:2000]}")
        done += 1
        await db.runs.update_one({"id": rid}, {"$set": {"progress": {"done": done, "total": total}, "verification": notes[:3000]}})
    if deliverable and deliverable not in ("none", "auto") and deliverable in docgen.FORMATS:
        await emit(rid, "team_step", f"Generating {deliverable.upper()} document", "Document Generator")
        try:
            d = await create_document(ws, run["title"], final, deliverable, [s["agent_id"] for s in subs], run_id=rid)
            await db.runs.update_one({"id": rid}, {"$set": {"document_id": d["id"], "progress": {"done": total, "total": total}}})
            await emit(rid, "info", f"Document ready: {d['title']}.{deliverable}", "Document Generator", {"document_id": d["id"]})
        except Exception as e:  # noqa: BLE001
            await emit(rid, "error", f"Document generation failed: {e}", "Document Generator")
    return final


# ------------------------------------------------------------------ tools hook
async def tool_hook(ws, agent, run, name, args):
    if name == "web.search":
        out = await gateway.complete(ws, "Search the web for the query. Reply with 5-8 factual bullet points, each ending with its source as a markdown link. No speculation.",
                                     str(args.get("query", ""))[:500], web=True, model="emergent:anthropic:claude-sonnet-5-5")
        return {"results": out[:6000]}
    if name == "browser.run":
        sid = uid()
        await db.browser_sessions.insert_one({"id": sid, "workspace_id": ws["id"], "url": str(args.get("url")), "goal": str(args.get("goal", "Extract the key information")),
                                              "status": "queued", "steps": [], "control": None, "run_id": run["id"], "created_at": now(), "updated_at": now()})
        return {"browser_session_id": sid, "result": (await browser.execute(ws, sid))[:5000]}
    if name == "docs.create":
        fmt = args.get("format", "pdf") if args.get("format") in docgen.FORMATS else "pdf"
        d = await create_document(ws, str(args.get("title", "Document"))[:120], str(args.get("content_markdown", "")), fmt, [agent["id"]], run_id=run["id"])
        await db.runs.update_one({"id": run["id"]}, {"$set": {"document_id": d["id"]}})
        return {"document_id": d["id"], "title": d["title"], "format": fmt, "status": "created and validated"}
    if name.startswith("google."):
        import os_modules
        return await os_modules.run_gtool(ws["id"], name, args)
    return await ih.run_tool(ws["id"], name, args)


# ------------------------------------------------------------------ documents
async def store_bytes(ws_id, data, fmt, filename):
    path = f"{APP_NAME}/documents/{ws_id}/{uuid.uuid4()}.{fmt}"
    res = await run_in_threadpool(put_object, path, data, docgen.FORMATS[fmt])
    rec = {"id": uid(), "workspace_id": ws_id, "storage_path": res["path"], "original_filename": filename, "content_type": docgen.FORMATS[fmt],
           "size": len(data), "folder_id": None, "project_id": None, "is_deleted": False, "kind": "document", "created_at": now()}
    await db.files.insert_one(rec.copy())
    return rec


def fname(title, fmt):
    return (re.sub(r"[^A-Za-z0-9 _-]+", "", title).strip().replace(" ", "_")[:60] or "document") + "." + fmt


async def create_document(ws, title, md, fmt, agent_ids, run_id=None, doc_id=None, note="Generated"):
    data = await run_in_threadpool(docgen.render, title, md, fmt)
    f = await store_bytes(ws["id"], data, fmt, fname(title, fmt))
    if doc_id:
        d = await db.documents.find_one({"id": doc_id}, {"_id": 0})
        v = {"version": len(d.get("versions", [])) + 1, "file_id": f["id"], "format": fmt, "size": len(data), "note": note, "created_at": now()}
        await db.documents.update_one({"id": doc_id}, {"$push": {"versions": v}, "$set": {"current_file_id": f["id"], "format": fmt, "content_md": md, "status": "ready", "error": None, "updated_at": now()}})
        return await db.documents.find_one({"id": doc_id}, {"_id": 0})
    d = {"id": uid(), "workspace_id": ws["id"], "title": title, "format": fmt, "folder": "Generated", "status": "ready", "source": "generated", "content_md": md,
         "agent_ids": agent_ids, "run_id": run_id, "current_file_id": f["id"], "is_deleted": False,
         "versions": [{"version": 1, "file_id": f["id"], "format": fmt, "size": len(data), "note": note, "created_at": now()}], "created_at": now(), "updated_at": now()}
    await db.documents.insert_one(d.copy())
    await activity(ws["id"], "document", f"Document created: {title}.{fmt}", d["id"])
    return d


class DocGenIn(BaseModel):
    prompt: str = Field(..., min_length=3, max_length=6000)
    format: Literal["pdf", "docx", "xlsx", "pptx", "csv", "txt", "md", "png", "jpg", "zip"] = "pdf"
    title: Optional[str] = Field(None, max_length=120)
    agent_id: Optional[str] = None


async def write_markdown(ws, prompt, fmt, agent_id, prior=""):
    h = await db.hub_agents.find_one({"id": agent_id or "ag-report-synthesizer"}, {"_id": 0}) or await db.hub_agents.find_one({"id": "ag-quorix"}, {"_id": 0})
    hint = {"xlsx": "Put all data in markdown tables with numeric columns (no units inside numbers).", "csv": "Provide one main markdown table.",
            "pptx": "Use ## headings per slide with 3-6 short bullets each.", "png": "Keep it to a one-page summary.", "jpg": "Keep it to a one-page summary."}.get(fmt, "Use headings, paragraphs, bullets and tables where useful.")
    sys = f"{h['instructions']}\nWrite the complete document content in markdown. {hint} Do not include a top-level title line. Never leave placeholders like [Insert]."
    md = await gateway.complete(ws, sys, f"{prompt}\n{('Previous version:' + chr(10) + prior[:6000]) if prior else ''}", web=bool(h.get("web_search")), agent_id=h["id"])
    return md, h


async def doc_job(ws, doc_id, prompt, fmt, agent_id, regenerate=False):
    try:
        d = await db.documents.find_one({"id": doc_id}, {"_id": 0})
        md, h = await write_markdown(ws, prompt, fmt, agent_id, d.get("content_md", "") if regenerate else "")
        await create_document(ws, d["title"], md, fmt, [h["id"]], doc_id=doc_id, note="Regenerated: " + prompt[:80] if regenerate else "Generated")
        await db.documents.update_one({"id": doc_id}, {"$addToSet": {"agent_ids": h["id"]}})
        await track_use(ws, h["id"], "task")
        await notify(ws["id"], "completed", "Document ready", d["title"], doc_id)
    except Exception as e:  # noqa: BLE001
        await db.documents.update_one({"id": doc_id}, {"$set": {"status": "failed" if not regenerate else "ready", "error": str(e)[:400]}})
        await notify(ws["id"], "failed", "Document generation failed", str(e)[:140], doc_id)


@router.post("/documents/generate")
async def gen_doc(body: DocGenIn, w=Depends(W)):
    await limit(w, "run", 10)
    title = body.title or (await engine.llm(w["id"], "Reply with only a short document title (max 8 words).", body.prompt)).strip().strip('"#* ')[:120]
    d = {"id": uid(), "workspace_id": w["id"], "title": title, "format": body.format, "folder": "Generated", "status": "generating", "source": "generated",
         "content_md": "", "agent_ids": [], "run_id": None, "current_file_id": None, "is_deleted": False, "versions": [], "prompt": body.prompt, "created_at": now(), "updated_at": now()}
    await db.documents.insert_one(d.copy())
    d.pop("_id", None)
    bg(doc_job(w, d["id"], body.prompt, body.format, body.agent_id))
    return d


@router.get("/documents")
async def list_docs(folder: str = "", w=Depends(W)):
    q = {"workspace_id": w["id"], "is_deleted": False, **({"folder": folder} if folder else {})}
    docs = await db.documents.find(q, {"_id": 0, "content_md": 0}).sort("updated_at", -1).to_list(300)
    folders = sorted(set(await db.documents.distinct("folder", {"workspace_id": w["id"], "is_deleted": False})))
    return {"items": docs, "folders": folders}


async def my_doc(w, did):
    d = await db.documents.find_one({"id": did, "workspace_id": w["id"], "is_deleted": False}, {"_id": 0})
    if not d:
        raise HTTPException(404, "Document not found")
    return d


@router.get("/documents/{did}")
async def get_doc(did: str, w=Depends(W)):
    d = await my_doc(w, did)
    d["preview"] = (d.get("content_md") or "")[:12000]
    return d


class DocMetaIn(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=120)
    folder: Optional[str] = Field(None, min_length=1, max_length=60)


@router.put("/documents/{did}")
async def put_doc(did: str, body: DocMetaIn, w=Depends(W)):
    await my_doc(w, did)
    upd = {k: v for k, v in body.model_dump().items() if v}
    await db.documents.update_one({"id": did}, {"$set": {**upd, "updated_at": now()}})
    return await my_doc(w, did)


@router.delete("/documents/{did}")
async def delete_doc(did: str, w=Depends(W)):
    d = await my_doc(w, did)
    await db.documents.update_one({"id": did}, {"$set": {"is_deleted": True, "deleted_at": now()}})
    await activity(w["id"], "document", f"Document deleted: {d['title']}", did)
    return {"ok": True}


class RegenIn(BaseModel):
    instructions: str = Field("Improve and update this document", max_length=3000)


@router.post("/documents/{did}/regenerate")
async def regen_doc(did: str, body: RegenIn, w=Depends(W)):
    d = await my_doc(w, did)
    if d["status"] == "generating":
        raise HTTPException(409, "Already generating")
    await db.documents.update_one({"id": did}, {"$set": {"status": "generating"}})
    bg(doc_job(w, did, body.instructions, d["format"], (d.get("agent_ids") or [None])[0], regenerate=True))
    return {"ok": True}


class ConvertIn(BaseModel):
    format: Literal["pdf", "docx", "xlsx", "pptx", "csv", "txt", "md", "png", "jpg", "zip"]


@router.post("/documents/{did}/convert")
async def convert_doc(did: str, body: ConvertIn, w=Depends(W)):
    d = await my_doc(w, did)
    if not d.get("content_md"):
        raise HTTPException(400, "This document has no text content to convert")
    try:
        return await create_document(w, d["title"], d["content_md"], body.format, d.get("agent_ids", []), doc_id=did, note=f"Converted to {body.format.upper()}")
    except ValueError as e:
        raise HTTPException(400, str(e))


def _sig(fid, exp):
    return hmac.new(os.environ["VELIX_SIGNING_SECRET"].encode(), f"{fid}:{exp}".encode(), hashlib.sha256).hexdigest()


@router.get("/documents/{did}/link")
async def doc_link(did: str, version: int = 0, share: bool = False, w=Depends(W)):
    d = await my_doc(w, did)
    if not d.get("current_file_id"):
        raise HTTPException(409, "The document is not ready yet")
    fid = next((v["file_id"] for v in d["versions"] if v["version"] == version), d["current_file_id"])
    exp = int(time.time()) + (7 * 86400 if share else 300)
    if share:
        await activity(w["id"], "document", f"Share link created for {d['title']} (7 days)", did)
    return {"path": f"/api/files/{fid}/download?exp={exp}&sig={_sig(fid, exp)}", "expires_in": exp - int(time.time())}


class ImportIn(BaseModel):
    file_id: str
    analyze: bool = True
    instruction: str = Field("Summarise this document: key points, numbers, risks and action items.", max_length=2000)


@router.post("/documents/import")
async def import_doc(body: ImportIn, w=Depends(W)):
    f = await db.files.find_one({"id": body.file_id, "workspace_id": w["id"], "is_deleted": False}, {"_id": 0})
    if not f:
        raise HTTPException(404, "File not found")
    ext = f["original_filename"].rsplit(".", 1)[-1].lower() if "." in f["original_filename"] else "txt"
    text = await file_text(w["id"], [f["id"]])
    summary = None
    if body.analyze:
        summary = await engine.llm(w["id"], "You analyse documents precisely. Use markdown.", f"{body.instruction}\n\n{text[:14000]}")
    d = {"id": uid(), "workspace_id": w["id"], "title": f["original_filename"].rsplit(".", 1)[0][:120], "format": ext if ext in docgen.FORMATS else "txt",
         "folder": "Uploaded", "status": "ready", "source": "uploaded", "content_md": summary or text[:20000], "analysis": summary, "agent_ids": [], "run_id": None,
         "current_file_id": f["id"], "is_deleted": False, "versions": [{"version": 1, "file_id": f["id"], "format": ext, "size": f["size"], "note": "Uploaded", "created_at": now()}],
         "created_at": now(), "updated_at": now()}
    await db.documents.insert_one(d.copy())
    d.pop("_id", None)
    return d


# ------------------------------------------------------------------ browser sessions
class BrowserIn(BaseModel):
    url: str = Field(..., min_length=8, max_length=2000, pattern=r"^https?://")
    goal: str = Field(..., min_length=3, max_length=2000)


@router.post("/browser/sessions")
async def new_browser(body: BrowserIn, w=Depends(W)):
    if not ih.browser_path():
        raise HTTPException(503, "Browser automation is unavailable on this server (Chromium not installed)")
    await limit(w, "run", 10)
    s = {"id": uid(), "workspace_id": w["id"], "url": body.url, "goal": body.goal, "status": "queued", "steps": [], "control": None, "result": None,
         "created_at": now(), "updated_at": now()}
    await db.browser_sessions.insert_one(s.copy())
    s.pop("_id", None)

    async def job():
        try:
            await browser.execute(w, s["id"])
        except Exception:  # noqa: BLE001
            pass
    bg(job())
    return s


@router.get("/browser/sessions")
async def list_browser(w=Depends(W)):
    return await db.browser_sessions.find({"workspace_id": w["id"]}, {"_id": 0, "steps": 0}).sort("created_at", -1).to_list(100)


@router.get("/browser/sessions/{sid}")
async def get_browser(sid: str, w=Depends(W)):
    s = await db.browser_sessions.find_one({"id": sid, "workspace_id": w["id"]}, {"_id": 0})
    if not s:
        raise HTTPException(404, "Session not found")
    return s


@router.post("/browser/sessions/{sid}/stop")
async def stop_browser(sid: str, w=Depends(W)):
    r = await db.browser_sessions.update_one({"id": sid, "workspace_id": w["id"], "status": {"$in": ["queued", "running", "waiting_approval"]}}, {"$set": {"control": "stop"}})
    if not r.matched_count:
        raise HTTPException(409, "Session is not running")
    return {"ok": True}


# ------------------------------------------------------------------ connectors
@router.get("/connectors")
async def list_connectors(w=Depends(W)):
    owner = await engine.available_integrations(w)
    items = await ih.status_list(w, owner)
    usage = {r["_id"]: r["n"] for r in await db.integration_logs.aggregate([{"$match": {"workspace_id": w["id"]}}, {"$group": {"_id": "$integration", "n": {"$sum": 1}}}]).to_list(100)}
    for i in items:
        i["usage_count"] = usage.get(i["key"], 0)
    return items


class ConnectIn(BaseModel):
    fields: dict


async def run_test(w, key):
    f = await vault.get(w["id"], key)
    if not f:
        raise HTTPException(404, "No credentials saved")
    try:
        acct = await ih.test(key, f)
        await vault.set_status(w["id"], key, "connected", acct)
        await activity(w["id"], "integration", f"{ih.BY_KEY[key]['name']} connected ({acct})")
        return {"status": "connected", "account": acct}
    except Exception as e:  # noqa: BLE001
        msg = str(e)[:300]
        await vault.set_status(w["id"], key, "error", None, msg)
        return {"status": "error", "error": msg}


@router.post("/connectors/{key}/connect")
async def connect(key: str, body: ConnectIn, w=Depends(W)):
    c = ih.BY_KEY.get(key)
    if not c or c["auth"] not in ("api_key", "partner"):
        raise HTTPException(400, "This connector does not use credentials entered in the app")
    vals = {f["name"]: str(body.fields.get(f["name"], "")).strip() for f in c["fields"]}
    missing = [f["label"] for f in c["fields"] if not vals[f["name"]]]
    if missing:
        raise HTTPException(422, "Missing: " + ", ".join(missing))
    await vault.put(w["id"], key, vals, [f["name"] for f in c["fields"] if f["secret"]])
    return await run_test(w, key)


@router.post("/connectors/{key}/test")
async def test_connector(key: str, w=Depends(W)):
    if key not in ih.BY_KEY:
        raise HTTPException(404, "Unknown connector")
    return await run_test(w, key)


@router.delete("/connectors/{key}")
async def disconnect(key: str, w=Depends(W)):
    await vault.remove(w["id"], key)
    await activity(w["id"], "integration", f"{ih.BY_KEY.get(key, {}).get('name', key)} disconnected")
    return {"ok": True}


@router.get("/connectors/{key}/logs")
async def connector_logs(key: str, w=Depends(W)):
    return {"calls": await db.integration_logs.find({"workspace_id": w["id"], "integration": key}, {"_id": 0}).sort("created_at", -1).to_list(50),
            "audit": await db.vault_audit.find({"workspace_id": w["id"], "key": key}, {"_id": 0}).sort("created_at", -1).to_list(50)}


# ------------------------------------------------------------------ AI models
@router.get("/ai/models")
async def ai_models(w=Depends(W)):
    return {"models": gateway.model_catalog(await vault.listing(w["id"])), "settings": (w.get("settings") or {}).get("ai") or {"primary": gateway.DEFAULT, "fallbacks": [], "fallback_enabled": True}}


class AiIn(BaseModel):
    primary: str
    fallbacks: List[str] = []
    fallback_enabled: bool = True


@router.put("/ai/settings")
async def ai_settings(body: AiIn, w=Depends(W)):
    ids = {m["id"]: m for m in gateway.model_catalog(await vault.listing(w["id"]))}
    for m in [body.primary, *body.fallbacks]:
        if m not in ids:
            raise HTTPException(400, f"Unknown model {m}")
        if not ids[m]["available"]:
            raise HTTPException(400, f"{ids[m]['label']} is not available: {ids[m].get('needs') or 'not configured'}")
    await db.workspaces.update_one({"id": w["id"]}, {"$set": {"settings.ai": body.model_dump()}})
    return body.model_dump()


@router.get("/ai/usage")
async def ai_usage(days: int = 30, w=Depends(W)):
    m = {"workspace_id": w["id"], "created_at": {"$gte": since(days)}}
    by = await db.usage_events.aggregate([{"$match": m}, {"$group": {"_id": "$model_id", "calls": {"$sum": 1}, "errors": {"$sum": {"$cond": ["$ok", 0, 1]}},
                                                                    "prompt": {"$sum": "$prompt_tokens"}, "completion": {"$sum": "$completion_tokens"},
                                                                    "cost": {"$sum": {"$ifNull": ["$cost_usd_est", 0]}}, "est": {"$max": "$estimated"}}}, {"$sort": {"calls": -1}}]).to_list(50)
    daily = await db.usage_events.aggregate([{"$match": {**m, "created_at": {"$gte": since(14)}}}, {"$group": {"_id": {"$substr": ["$created_at", 0, 10]}, "calls": {"$sum": 1},
                                                                                                         "tokens": {"$sum": {"$add": ["$prompt_tokens", "$completion_tokens"]}}}}, {"$sort": {"_id": 1}}]).to_list(14)
    return {"by_model": by, "daily": daily, "totals": {"calls": sum(b["calls"] for b in by), "errors": sum(b["errors"] for b in by),
                                                       "tokens": sum(b["prompt"] + b["completion"] for b in by), "cost_usd_est": round(sum(b["cost"] for b in by), 4)},
            "note": "Tokens not reported by the provider are estimated (characters ÷ 4); costs are estimates from public list prices."}


# ------------------------------------------------------------------ agent builder helpers
class GenAgentIn(BaseModel):
    description: str = Field(..., min_length=5, max_length=3000)


@router.post("/agents/generate")
async def gen_agent(body: GenAgentIn, w=Depends(W)):
    raw = await engine.llm(w["id"], "Turn the description into an AI agent configuration. Reply ONLY JSON with keys: name (original brand-style single word), "
                           "description (<=200 chars), role, category (one of: " + ", ".join(CATS) + "), instructions (detailed system prompt, 80-200 words), "
                           "goals (list), skills (list), tools (subset of: gmail, googlecalendar, notion, browser, github, slack, telegram, tavily, google_maps, amadeus), "
                           "permission_level (read_only|draft_only|approve|autonomous), icon (a Feather icon name).", body.description)
    d = parse_json(raw)
    if not d:
        raise HTTPException(502, "Could not generate a configuration, try rephrasing")
    d["trademark_flag"] = trademark_flag(str(d.get("name", "")))
    if await db.hub_agents.find_one({"name": {"$regex": f"^{re.escape(str(d.get('name', '')))}$", "$options": "i"}}):
        d["duplicate_warning"] = "A catalog agent already uses this name"
    return d


@router.post("/agents/{item_id}/share")
async def share_agent(item_id: str, w=Depends(W)):
    a = await db.agents.find_one({"id": item_id, "workspace_id": w["id"]}, {"_id": 0})
    if not a:
        raise HTTPException(404, "Agent not found")
    p = {"id": uid(), "source": "user_shared", "workspace_id": w["id"], "name": a["name"], "role": a.get("role") or a["name"], "focus": a.get("description") or a.get("role", ""),
         "category": a.get("category") if a.get("category") in CATS else "Professional Services", "status": "pending", "overlap": await overlap(a["name"], a.get("role", "")), "created_at": now()}
    await db.agent_proposals.insert_one(p.copy())
    return {"ok": True, "status": "pending admin review"}


async def overlap(name, role):
    toks = set(tokens(role))
    out = []
    for a in await db.hub_agents.find({}, {"_id": 0, "id": 1, "name": 1, "role": 1}).to_list(3000):
        rt = set(tokens(a["role"]))
        j = len(toks & rt) / max(len(toks | rt), 1)
        if a["name"].lower() == name.lower() or j >= 0.5:
            out.append({"id": a["id"], "name": a["name"], "role": a["role"], "similarity": round(j, 2)})
    return out[:5]


# ------------------------------------------------------------------ admin & evolution
@router.get("/admin/overview")
async def admin_overview(w=Depends(ADMIN)):
    f = lambda q, s, n=8: db.hub_agents.find(q, LIST_FIELDS).sort(s).limit(n).to_list(n)  # noqa: E731
    rated = await f({"ratings_count": {"$gt": 0}}, [("ratings_count", -1)], 50)
    rated.sort(key=lambda a: -(avg(a) or 0))
    runs = lambda st: db.runs.count_documents({"status": st})  # noqa: E731
    weeks = await db.hub_events.aggregate([{"$match": {"created_at": {"$gte": since(56)}}},
                                           {"$group": {"_id": {"w": {"$substr": ["$created_at", 0, 10]}, "t": "$type"}, "n": {"$sum": 1}}}]).to_list(500)
    wk = defaultdict(lambda: defaultdict(int))
    for r in weeks:
        d = datetime.fromisoformat(r["_id"]["w"])
        wk[(d - timedelta(days=d.weekday())).date().isoformat()][r["_id"]["t"]] += r["n"]
    usage = await db.usage_events.aggregate([{"$group": {"_id": "$model_id", "calls": {"$sum": 1}, "tokens": {"$sum": {"$add": ["$prompt_tokens", "$completion_tokens"]}},
                                                         "cost": {"$sum": {"$ifNull": ["$cost_usd_est", 0]}}, "errors": {"$sum": {"$cond": ["$ok", 0, 1]}}}}, {"$sort": {"calls": -1}}]).to_list(30)
    cats = await db.hub_usage.aggregate([{"$lookup": {"from": "hub_agents", "localField": "agent_id", "foreignField": "id", "as": "a"}}, {"$unwind": "$a"},
                                         {"$group": {"_id": "$a.category", "n": {"$sum": 1}}}, {"$sort": {"n": -1}}]).to_list(40)
    integ = await db.credentials.aggregate([{"$group": {"_id": {"k": "$key", "s": "$status"}, "n": {"$sum": 1}}}]).to_list(200)
    completed, failed = await runs("completed"), await runs("failed")
    return {
        "devices": await db.workspaces.count_documents({}), "active_7d": len(await db.activity.distinct("workspace_id", {"created_at": {"$gte": since(7)}})),
        "agents": {"catalog": await db.hub_agents.count_documents({"source": "catalog"}), "evolved": await db.hub_agents.count_documents({"source": {"$ne": "catalog"}}),
                   "active": await db.hub_agents.count_documents({"active": True}), "custom": await db.agents.count_documents({}),
                   "flagged_names": await db.hub_agents.count_documents({"trademark_flag": {"$ne": None}})},
        "most_liked": [card(a) for a in await f({"likes": {"$gt": 0}}, [("likes", -1)])],
        "least_liked": [card(a) for a in await f({"uses": {"$gt": 0}}, [("likes", 1), ("uses", -1)])],
        "highest_rated": [card(a) for a in rated[:8]], "most_used": [card(a) for a in await f({"uses": {"$gt": 0}}, [("uses", -1)])],
        "categories": [{"category": c["_id"], "uses": c["n"]} for c in cats],
        "tasks": {"completed": completed, "failed": failed, "completion_rate": round(100 * completed / (completed + failed)) if completed + failed else None},
        "model_usage": usage, "integration_health": [{"key": i["_id"]["k"], "status": i["_id"]["s"], "count": i["n"]} for i in integ],
        "weekly_engagement": [{"week": k, **v} for k, v in sorted(wk.items())],
        "feedback": await db.hub_feedback.find({}, {"_id": 0, "workspace_id": 0}).sort("created_at", -1).to_list(30),
        "flags": await db.engagement_flags.find({}, {"_id": 0}).sort("created_at", -1).to_list(20),
        "proposals_pending": await db.agent_proposals.count_documents({"status": "pending"}),
    }


@router.get("/admin/demand")
async def admin_demand(w=Depends(ADMIN)):
    rows = await db.demand_events.aggregate([{"$group": {"_id": {"$toLower": "$query"}, "n": {"$sum": 1}, "best": {"$last": "$best"}, "last": {"$max": "$created_at"}}},
                                             {"$sort": {"n": -1}}, {"$limit": 40}]).to_list(40)
    fails = await db.runs.aggregate([{"$match": {"kind": "orchestrated"}}, {"$unwind": "$plan"}, {"$group": {"_id": "$plan.agent_name", "total": {"$sum": 1},
                                                                                                             "failed": {"$sum": {"$cond": [{"$eq": ["$plan.status", "failed"]}, 1, 0]}}}},
                                     {"$sort": {"total": -1}}, {"$limit": 20}]).to_list(20)
    return {"unmet_requests": [{"query": r["_id"], "count": r["n"], "closest_agent": r["best"], "last": r["last"]} for r in rows], "agent_failure_rates": fails}


class ProposalIn(BaseModel):
    topic: str = Field(..., min_length=3, max_length=300)
    category: Optional[str] = None


@router.post("/admin/proposals/generate")
async def gen_proposal(body: ProposalIn, w=Depends(ADMIN)):
    raw = await engine.llm(w["id"], "Design ONE new specialist AI agent for the topic. Reply ONLY JSON: {\"name\": \"original single-word brand-style name\", \"role\": \"Title Case role\", "
                           "\"focus\": \"short speciality phrase\", \"category\": one of [" + ", ".join(CATS) + "]}", f"Topic: {body.topic}\nPreferred category: {body.category or 'any'}")
    d = parse_json(raw) or {}
    if not d.get("name") or not d.get("role"):
        raise HTTPException(502, "Generation failed, try again")
    d["category"] = d.get("category") if d.get("category") in CATS else (body.category if body.category in CATS else "Professional Services")
    p = {"id": uid(), "source": "demand", "topic": body.topic, "name": str(d["name"])[:30], "role": str(d["role"])[:80], "focus": str(d.get("focus", body.topic))[:120],
         "category": d["category"], "status": "pending", "overlap": await overlap(str(d["name"]), str(d["role"])), "trademark_flag": trademark_flag(str(d["name"])), "created_at": now()}
    await db.agent_proposals.insert_one(p.copy())
    p.pop("_id", None)
    return p


@router.get("/admin/proposals")
async def proposals(w=Depends(ADMIN)):
    return await db.agent_proposals.find({}, {"_id": 0}).sort("created_at", -1).to_list(100)


class DecisionIn(BaseModel):
    decision: Literal["approved", "rejected"]
    name: Optional[str] = Field(None, min_length=2, max_length=30)


@router.post("/admin/proposals/{pid}/decide")
async def decide_proposal(pid: str, body: DecisionIn, w=Depends(ADMIN)):
    p = await db.agent_proposals.find_one({"id": pid, "status": "pending"}, {"_id": 0})
    if not p:
        raise HTTPException(409, "Proposal is not pending")
    agent_id = None
    if body.decision == "approved":
        name = body.name or p["name"]
        if await db.hub_agents.find_one({"$or": [{"id": slug(name)}, {"name": {"$regex": f"^{re.escape(name)}$", "$options": "i"}}]}):
            raise HTTPException(409, f"An agent named {name} already exists; approve with a different name")
        a = build_agent(name, p["role"], p["focus"], p["category"], 10000 + await db.hub_agents.count_documents({}), source="evolved")
        await db.hub_agents.insert_one({**a, "likes": 0, "ratings_count": 0, "rating_sum": 0, "dist": {str(i): 0 for i in range(1, 6)}, "uses": 0, "tasks_completed": 0, "created_at": now()})
        agent_id = a["id"]
    await db.agent_proposals.update_one({"id": pid}, {"$set": {"status": body.decision, "agent_id": agent_id, "decided_at": now()}})
    return {"status": body.decision, "agent_id": agent_id}


class RenameIn(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=30)
    tagline: Optional[str] = Field(None, max_length=160)
    active: Optional[bool] = None


@router.put("/admin/agents/{aid}")
async def admin_rename(aid: str, body: RenameIn, w=Depends(ADMIN)):
    await hub_agent(aid)
    upd = {k: v for k, v in body.model_dump().items() if v is not None}
    if "name" in upd:
        if await db.hub_agents.find_one({"id": {"$ne": aid}, "name": {"$regex": f"^{re.escape(upd['name'])}$", "$options": "i"}}):
            raise HTTPException(409, "Another agent already uses this name")
        upd.update(trademark_flag=trademark_flag(upd["name"]), monogram=upd["name"][:2].upper())
    await db.hub_agents.update_one({"id": aid}, {"$set": upd})
    return await hub_agent(aid)


# ------------------------------------------------------------------ workflows extras
TEMPLATES = [
    {"id": "tpl_support_inbox", "name": "Support inbox autopilot", "description": "Gmail → classify → draft replies → your approval → send",
     "trigger": {"type": "interval", "every_minutes": 30}, "steps": [
        {"type": "agent", "agent_id": None, "instruction": "Search Gmail for unread customer emails from the last day, classify each (question, complaint, sales, spam) and create Gmail drafts replying to the questions and complaints.", "condition": "always"},
        {"type": "approval", "instruction": "Review the drafted replies in Gmail before they are sent", "condition": "always"},
        {"type": "agent", "agent_id": None, "instruction": "Send the drafted replies you created in the previous step (each send needs approval).", "condition": "if_previous_succeeded"}]},
    {"id": "tpl_daily_brief", "name": "Daily research briefing", "description": "Every day: web research on your topics → PDF report",
     "trigger": {"type": "interval", "every_minutes": 1440}, "steps": [
        {"type": "tool", "tool": "web.search", "args": {"query": "latest news in artificial intelligence this week"}, "instruction": "Search", "condition": "always"},
        {"type": "tool", "tool": "docs.create", "args": {"title": "Daily briefing", "format": "pdf", "content_markdown": "{{previous}}"}, "instruction": "Create PDF", "condition": "if_previous_succeeded"}]},
    {"id": "tpl_invoice_reminders", "name": "Invoice reminders", "description": "Weekly: find unpaid invoice emails → draft reminders → approval",
     "trigger": {"type": "interval", "every_minutes": 10080}, "steps": [
        {"type": "agent", "agent_id": None, "instruction": "Find invoice emails with upcoming or past due dates and draft polite payment reminders as Gmail drafts.", "condition": "always"},
        {"type": "approval", "instruction": "Approve the reminder drafts", "condition": "always"}]},
    {"id": "tpl_github_triage", "name": "GitHub issue triage", "description": "List open issues → summarise priorities → Slack post (approval)",
     "trigger": {"type": "manual", "every_minutes": 60}, "steps": [
        {"type": "agent", "agent_id": None, "instruction": "Use github.repos and github.issues to list open issues in my most recently updated repository and rank them by priority.", "condition": "always"},
        {"type": "delay", "minutes": 1, "instruction": "Short pause", "condition": "always"},
        {"type": "agent", "agent_id": None, "instruction": "Post a short priority summary of the previous output to the Slack channel #general.", "condition": "if_previous_succeeded"}]},
]


@router.get("/workflow-templates")
async def wf_templates():
    return TEMPLATES


@router.post("/workflows/from-template/{tid}")
async def wf_from_template(tid: str, w=Depends(W)):
    t = next((x for x in TEMPLATES if x["id"] == tid), None)
    if not t:
        raise HTTPException(404, "Template not found")
    d = {"id": uid(), "workspace_id": w["id"], "name": t["name"], "description": t["description"], "trigger": t["trigger"], "steps": t["steps"], "enabled": False,
         "next_run_at": None, "created_at": now(), "updated_at": now()}
    await db.workflows.insert_one(d.copy())
    d.pop("_id", None)
    return d


@router.post("/workflows/{wid}/duplicate")
async def wf_duplicate(wid: str, w=Depends(W)):
    d = await db.workflows.find_one({"id": wid, "workspace_id": w["id"]}, {"_id": 0})
    if not d:
        raise HTTPException(404, "Workflow not found")
    d.update(id=uid(), name=(d["name"] + " (copy)")[:80], enabled=False, next_run_at=None, created_at=now(), updated_at=now())
    await db.workflows.insert_one(d.copy())
    return d


@router.get("/workflows/{wid}/history")
async def wf_history(wid: str, w=Depends(W)):
    return await db.runs.find({"workspace_id": w["id"], "workflow_id": wid}, {"_id": 0, "input": 0, "member_outputs": 0}).sort("created_at", -1).to_list(50)


# ------------------------------------------------------------------ history & privacy
@router.get("/history")
async def history(kind: str = "", q: str = "", status: str = "", w=Depends(W)):
    rq = {"workspace_id": w["id"], **({"status": status} if status else {}), **({"title": {"$regex": re.escape(q), "$options": "i"}} if q else {})}
    runs = [] if kind and kind not in ("runs", "workflows", "failed") else await db.runs.find(
        {**rq, **({"workflow_id": {"$ne": None}} if kind == "workflows" else {}), **({"status": "failed"} if kind == "failed" else {})},
        {"_id": 0, "input": 0, "member_outputs": 0, "plan": 0}).sort("created_at", -1).to_list(100)
    docs = [] if kind and kind != "documents" else await db.documents.find({"workspace_id": w["id"], **({"title": {"$regex": re.escape(q), "$options": "i"}} if q else {})},
                                                                           {"_id": 0, "content_md": 0}).sort("created_at", -1).to_list(100)
    appr = [] if kind and kind != "approvals" else await db.approvals.find({"workspace_id": w["id"]}, {"_id": 0}).sort("created_at", -1).to_list(100)
    integ = [] if kind and kind != "integrations" else await db.integration_logs.find({"workspace_id": w["id"]}, {"_id": 0}).sort("created_at", -1).to_list(100)
    br = [] if kind and kind != "browser" else await db.browser_sessions.find({"workspace_id": w["id"]}, {"_id": 0, "steps": 0}).sort("created_at", -1).to_list(50)
    return {"runs": runs, "documents": docs, "approvals": appr, "integrations": integ, "browser": br}


WS_COLLS = ["agents", "teams", "tasks", "projects", "workflows", "memory", "folders", "runs", "approvals", "notifications", "activity", "conversations", "messages",
            "files", "integration_logs", "documents", "browser_sessions", "hub_usage", "hub_feedback", "hub_agent_settings", "usage_events", "demand_events", "vault_audit"]


@router.get("/privacy/export")
async def export_data(w=Depends(W)):
    out = {"workspace": {k: v for k, v in w.items()}, "exported_at": now()}
    for c in WS_COLLS:
        out[c] = await db[c].find({"workspace_id": w["id"]}, {"_id": 0}).to_list(5000)
    out["likes"] = await db.hub_likes.find({"workspace_id": w["id"]}, {"_id": 0}).to_list(5000)
    out["ratings"] = await db.hub_ratings.find({"workspace_id": w["id"]}, {"_id": 0}).to_list(5000)
    out["favorites"] = await db.hub_favorites.find({"workspace_id": w["id"]}, {"_id": 0}).to_list(5000)
    out["credentials"] = await db.credentials.find({"workspace_id": w["id"]}, {"_id": 0, "enc": 0}).to_list(100)
    return out


class DeleteAllIn(BaseModel):
    confirm: Literal["DELETE"]


@router.post("/privacy/delete-all")
async def delete_all(body: DeleteAllIn, w=Depends(W)):
    """Explicit, user-confirmed erasure of everything this device's workspace owns (right to deletion)."""
    for l in await db.hub_likes.find({"workspace_id": w["id"]}).to_list(5000):
        await db.hub_agents.update_one({"id": l["agent_id"]}, {"$inc": {"likes": -1}})
    for r in await db.hub_ratings.find({"workspace_id": w["id"]}).to_list(5000):
        await db.hub_agents.update_one({"id": r["agent_id"]}, {"$inc": {"rating_sum": -r["stars"], "ratings_count": -1, f"dist.{r['stars']}": -1}})
    for c in WS_COLLS + ["hub_likes", "hub_ratings", "hub_favorites", "credentials"]:
        await db[c].delete_many({"workspace_id": w["id"]})
    await db.workspaces.delete_one({"id": w["id"]})
    return {"ok": True}

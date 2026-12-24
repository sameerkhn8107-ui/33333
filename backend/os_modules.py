"""TEAMLO AI OS modules: accounts (email/password + Google sign-in), per-user Google Workspace OAuth and tools,
My Tasks analytics, Finance Manager, Habit Tracker, Goals, AI Company, product analytics events, showcase metrics."""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from datetime import date, datetime, timedelta, timezone
from email.mime.text import MIMEText
from typing import List, Literal, Optional
from urllib.parse import urlencode

import bcrypt
import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

import engine
import vault
from engine import activity, now, parse_json, uid

router = APIRouter()
db = None
GOOGLE_SCOPES = ["openid", "email", "profile", "https://www.googleapis.com/auth/gmail.modify", "https://www.googleapis.com/auth/spreadsheets",
                 "https://www.googleapis.com/auth/documents", "https://www.googleapis.com/auth/drive.file",
                 "https://www.googleapis.com/auth/drive.metadata.readonly", "https://www.googleapis.com/auth/calendar.events",
                 "https://www.googleapis.com/auth/youtube.readonly", "https://www.googleapis.com/auth/classroom.courses.readonly",
                 "https://www.googleapis.com/auth/classroom.coursework.me.readonly"]


async def W(request: Request):
    import server
    return await server.ws_dep(request.headers.get("authorization"))


def init(database):
    global db
    db = database


def showcase(aid: str) -> dict:
    h = int(hashlib.md5(aid.encode()).hexdigest(), 16)
    return {"likes": 1000 + h % 8800, "rating": round(4.8 + (h >> 8) % 21 / 100, 2), "label": "Showcase metrics (demo, not user reviews)"}


# ------------------------------------------------------------------ accounts
def _sign(payload: dict) -> str:
    raw = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode()
    sig = hmac.new(os.environ["VELIX_SIGNING_SECRET"].encode(), raw.encode(), hashlib.sha256).hexdigest()[:32]
    return f"{raw}.{sig}"


def _unsign(s: str) -> dict:
    raw, _, sig = (s or "").rpartition(".")
    if not raw or not hmac.compare_digest(sig, hmac.new(os.environ["VELIX_SIGNING_SECRET"].encode(), raw.encode(), hashlib.sha256).hexdigest()[:32]):
        raise HTTPException(400, "Invalid state")
    p = json.loads(base64.urlsafe_b64decode(raw))
    if p.get("exp", 0) < time.time():
        raise HTTPException(400, "Sign-in link expired, try again")
    return p


def _device(request) -> str:
    ua = (request.headers.get("user-agent") or "") if request else ""
    for k, v in (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android phone"), ("okhttp", "Android app"), ("Darwin", "iPhone app"),
                 ("Windows", "Windows browser"), ("Macintosh", "Mac browser"), ("Linux", "Linux browser")):
        if k in ua:
            return v
    return "TEAMLO AI app"


async def _issue(user, current_ws=None, request=None) -> dict:
    """Return a fresh workspace token for the user's workspace (attaching the device workspace on first sign-up)."""
    import server
    token = secrets.token_urlsafe(32)
    wid = user.get("workspace_id")
    if not wid:
        if current_ws and not current_ws.get("user_id"):
            wid = current_ws["id"]
        else:
            wid = uid()
            await db.workspaces.insert_one({"id": wid, "token_hash": server._hash(secrets.token_urlsafe(32)), "device_name": "account", "is_owner": False,
                                            "disabled_integrations": [], "settings": {"memory_enabled": True, "default_max_steps": 8, "approve_drafts": False},
                                            "usage": {"llm_calls": 0, "runs": 0}, "created_at": now()})
        await db.users.update_one({"id": user["id"]}, {"$set": {"workspace_id": wid}})
        await db.workspaces.update_one({"id": wid}, {"$set": {"user_id": user["id"]}})
    import os2
    await db.sessions.insert_one({"id": uid(), "user_id": user["id"], "workspace_id": wid, "token_hash": server._hash(token), "device": _device(request),
                                  "created_at": now(), "last_used_at": now(), "expires_at": os2.session_expiry()})
    return {"token": token, "user": {"id": user["id"], "email": user["email"], "name": user.get("name"), "picture": user.get("picture")}}


async def optional_ws(request: Request):
    try:
        return await W(request)
    except HTTPException:
        return None


class RegisterIn(BaseModel):
    email: str = Field(..., pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=200)
    password: str = Field(..., min_length=8, max_length=128)
    name: str = Field("", max_length=80)


@router.post("/auth/register")
async def register(body: RegisterIn, request: Request):
    email = body.email.lower().strip()
    if await db.users.find_one({"email": email}):
        raise HTTPException(409, "An account with this email already exists")
    u = {"id": uid(), "email": email, "name": body.name or email.split("@")[0], "password_hash": bcrypt.hashpw(body.password.encode(), bcrypt.gensalt()).decode(),
         "google_sub": None, "email_verified": False, "created_at": now()}
    await db.users.insert_one(u.copy())
    return await _issue(u, await optional_ws(request), request)


class LoginIn(BaseModel):
    email: str
    password: str


_fails: dict = {}


@router.post("/auth/login")
async def login(body: LoginIn, request: Request):
    email = body.email.lower().strip()
    f = [t for t in _fails.get(email, []) if time.time() - t < 900]
    if len(f) >= 8:
        raise HTTPException(429, "Too many failed attempts. Try again in 15 minutes.")
    u = await db.users.find_one({"email": email})
    if not u or not u.get("password_hash") or not bcrypt.checkpw(body.password.encode(), u["password_hash"].encode()):
        _fails[email] = f + [time.time()]
        await db.security_events.insert_one({"id": uid(), "type": "failed_login", "email": email, "created_at": now()})
        raise HTTPException(401, "Wrong email or password")
    _fails.pop(email, None)
    return await _issue(u, None, request)


@router.get("/auth/me")
async def me(w=Depends(W)):
    u = await db.users.find_one({"workspace_id": w["id"]}, {"_id": 0, "password_hash": 0})
    return {"user": u, "signed_in": bool(u)}


@router.post("/auth/logout")
async def logout(request: Request, w=Depends(W)):
    import server
    tok = (request.headers.get("authorization") or "")[7:]
    await db.sessions.delete_one({"token_hash": server._hash(tok)})
    return {"ok": True}


def _redirect_ok(r: str) -> bool:
    return r.startswith(("exp://", "teamlo://", "velix://", "exp+")) or r.startswith(os.environ.get("APP_PUBLIC_URL", "https://")) or ".preview.emergentagent.com" in r or "localhost" in r


def _callback_url(request: Request, path: str) -> str:
    base = os.environ.get("APP_PUBLIC_URL") or f"https://{request.headers.get('x-forwarded-host') or request.url.hostname}"
    return f"{base.rstrip('/')}/api/{path}"


def _google_cfg():
    cid, sec = os.environ.get("GOOGLE_CLIENT_ID"), os.environ.get("GOOGLE_CLIENT_SECRET")
    if not cid or not sec:
        raise HTTPException(503, "Google sign-in is not configured yet: the app owner must add the Google OAuth client ID and secret")
    return cid, sec


@router.get("/auth/google/start")
async def google_start(request: Request, redirect: str, mode: Literal["signin", "connect"] = "signin", ws_token: str = ""):
    cid, _ = _google_cfg()
    if not _redirect_ok(redirect):
        raise HTTPException(400, "Redirect not allowed")
    st = {"r": redirect, "m": mode, "exp": time.time() + 600}
    if mode == "connect":
        import server
        w = await server.ws_dep(f"Bearer {ws_token}")
        st["w"] = w["id"]
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
        "client_id": cid, "redirect_uri": _callback_url(request, "auth/google/callback"), "response_type": "code",
        "scope": " ".join(GOOGLE_SCOPES if mode == "connect" else GOOGLE_SCOPES[:3]), "access_type": "offline" if mode == "connect" else "online",
        "prompt": "consent" if mode == "connect" else "select_account", "include_granted_scopes": "true", "state": _sign(st)})
    return {"url": url}


@router.get("/auth/google/callback")
async def google_callback(request: Request, state: str, code: str = "", error: str = ""):
    st = _unsign(state)
    sep = "&" if "?" in st["r"] else "?"
    if error or not code:
        return RedirectResponse(f"{st['r']}{sep}error={error or 'cancelled'}")
    cid, sec = _google_cfg()
    async with httpx.AsyncClient(timeout=20) as c:
        tr = await c.post("https://oauth2.googleapis.com/token", data={"code": code, "client_id": cid, "client_secret": sec, "grant_type": "authorization_code",
                                                                      "redirect_uri": _callback_url(request, "auth/google/callback")})
        if tr.status_code >= 400:
            return RedirectResponse(f"{st['r']}{sep}error=token_exchange_failed")
        tok = tr.json()
        info = (await c.get("https://openidconnect.googleapis.com/v1/userinfo", headers={"Authorization": f"Bearer {tok['access_token']}"})).json()
    if st["m"] == "connect":
        old = await vault.get(st["w"], "google") or {}
        await vault.put(st["w"], "google", {"access_token": tok["access_token"], "refresh_token": tok.get("refresh_token") or old.get("refresh_token", ""),
                                            "expires_at": str(time.time() + tok.get("expires_in", 3600) - 60), "scope": tok.get("scope", ""), "email": info.get("email", "")},
                        ["access_token", "refresh_token"])
        await vault.set_status(st["w"], "google", "connected", info.get("email"))
        await db.credentials.update_one({"workspace_id": st["w"], "key": "google"}, {"$set": {"scopes": tok.get("scope", "").split(), "token_expiry": tok.get("expires_in")}})
        await activity(st["w"], "integration", f"Google account connected ({info.get('email')})")
        return RedirectResponse(f"{st['r']}{sep}connected=google")
    email = (info.get("email") or "").lower()
    if not email or not info.get("email_verified"):
        return RedirectResponse(f"{st['r']}{sep}error=email_not_verified")
    u = await db.users.find_one({"$or": [{"google_sub": info["sub"]}, {"email": email}]})
    if not u:
        u = {"id": uid(), "email": email, "name": info.get("name") or email, "password_hash": None, "google_sub": info["sub"], "email_verified": True, "created_at": now()}
        await db.users.insert_one(u.copy())
    elif not u.get("google_sub"):
        await db.users.update_one({"id": u["id"]}, {"$set": {"google_sub": info["sub"], "email_verified": True}})
    res = await _issue(u, None, request)
    return RedirectResponse(f"{st['r']}{sep}token={res['token']}")


class DeleteAccountIn(BaseModel):
    confirm: str


@router.delete("/auth/account")
async def delete_account(body: DeleteAccountIn, w=Depends(W)):
    """Explicit, user-confirmed permanent deletion of the signed-in account and all of its personal data."""
    import ecosystem
    if body.confirm != "DELETE":
        raise HTTPException(400, "Type DELETE to confirm")
    user_id = w.get("user_id")
    acct = await db.users.find_one({"id": user_id}, {"email": 1}) if user_id else None
    try:  # revoke this user's Google grant before erasing the encrypted tokens
        f = await vault.get(w["id"], "google")
        if f and f.get("refresh_token"):
            async with httpx.AsyncClient(timeout=10) as c:
                await c.post("https://oauth2.googleapis.com/revoke", params={"token": f["refresh_token"]})
    except Exception:  # noqa: BLE001
        pass
    await ecosystem.delete_all(ecosystem.DeleteAllIn(confirm="DELETE"), w)
    for c in ["users", "sessions", "finance", "budgets", "savings_goals", "loans", "habits", "habit_checkins", "goals", "companies", "app_events",
              "cloud_files", "cloud_runs", "built_apps", "kg_nodes", "kg_edges", "push_log", "security_events"]:
        await db[c].delete_many({"workspace_id": w["id"]})
    if user_id:
        if acct:
            await db.security_events.delete_many({"email": acct["email"]})
        await db.sessions.delete_many({"user_id": user_id})
        await db.users.delete_one({"id": user_id})
    return {"ok": True, "deleted": True}



# ------------------------------------------------------------------ Google Workspace (per user)
async def gtoken(ws_id) -> str:
    f = await vault.get(ws_id, "google")
    if not f:
        raise RuntimeError("Connect your Google account in Integrations first")
    if float(f.get("expires_at") or 0) > time.time():
        return f["access_token"]
    if not f.get("refresh_token"):
        await vault.set_status(ws_id, "google", "error", f.get("email"), "Token expired; reconnect Google")
        raise RuntimeError("Google access expired. Reconnect your Google account.")
    cid, sec = _google_cfg()
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.post("https://oauth2.googleapis.com/token", data={"client_id": cid, "client_secret": sec, "refresh_token": f["refresh_token"], "grant_type": "refresh_token"})
    if r.status_code >= 400:
        await vault.set_status(ws_id, "google", "error", f.get("email"), "Refresh failed; access may have been revoked")
        await db.security_events.insert_one({"id": uid(), "workspace_id": ws_id, "type": "token_refresh_failed", "provider": "google", "created_at": now()})
        raise RuntimeError("Google access was revoked or expired. Reconnect your Google account.")
    j = r.json()
    f.update(access_token=j["access_token"], expires_at=str(time.time() + j.get("expires_in", 3600) - 60))
    await vault.put(ws_id, "google", f, ["access_token", "refresh_token"])
    await vault.set_status(ws_id, "google", "connected", f.get("email"))
    return f["access_token"]


async def g(ws_id, method, url, **kw):
    t = await gtoken(ws_id)
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.request(method, url, headers={"Authorization": f"Bearer {t}"}, **kw)
    if r.status_code >= 400:
        raise RuntimeError(f"Google API {r.status_code}: {r.text[:250]}")
    return r.json() if r.content else {}


from gtools_spec import GTOOLS  # noqa: E402,F401


async def run_gtool(ws_id, name, a):
    G = "https://www.googleapis.com"
    if name == "google.gmail_search":
        d = await g(ws_id, "GET", f"{G}/gmail/v1/users/me/messages", params={"q": a.get("query", ""), "maxResults": min(int(a.get("max", 10)), 25)})
        out = []
        for m in d.get("messages", [])[:10]:
            md = await g(ws_id, "GET", f"{G}/gmail/v1/users/me/messages/{m['id']}", params={"format": "metadata", "metadataHeaders": ["From", "Subject", "Date"]})
            hd = {h["name"]: h["value"] for h in md.get("payload", {}).get("headers", [])}
            out.append({"id": m["id"], "from": hd.get("From"), "subject": hd.get("Subject"), "date": hd.get("Date"), "snippet": md.get("snippet"),
                        "url": f"https://mail.google.com/mail/u/0/#all/{m['threadId']}"})
        return out
    if name == "google.gmail_read":
        md = await g(ws_id, "GET", f"{G}/gmail/v1/users/me/messages/{a['id']}", params={"format": "full"})

        def walk(p):
            if p.get("mimeType") == "text/plain" and p.get("body", {}).get("data"):
                return base64.urlsafe_b64decode(p["body"]["data"] + "==").decode("utf-8", "ignore")
            for q in p.get("parts", []) or []:
                t = walk(q)
                if t:
                    return t
            return ""
        return {"snippet": md.get("snippet"), "body": walk(md.get("payload", {}))[:6000], "url": f"https://mail.google.com/mail/u/0/#all/{md.get('threadId')}"}
    if name in ("google.gmail_draft", "google.gmail_send"):
        msg = MIMEText(a.get("body", ""))
        msg["to"], msg["subject"] = a["to"], a.get("subject", "")
        raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
        if name == "google.gmail_draft":
            d = await g(ws_id, "POST", f"{G}/gmail/v1/users/me/drafts", json={"message": {"raw": raw}})
            return {"draft_id": d["id"], "status": "draft created", "url": "https://mail.google.com/mail/u/0/#drafts"}
        d = await g(ws_id, "POST", f"{G}/gmail/v1/users/me/messages/send", json={"raw": raw})
        return {"message_id": d["id"], "status": "sent", "url": f"https://mail.google.com/mail/u/0/#sent/{d.get('threadId')}"}
    if name == "google.sheets_create":
        d = await g(ws_id, "POST", "https://sheets.googleapis.com/v4/spreadsheets", json={"properties": {"title": a["title"]}})
        if a.get("rows"):
            await g(ws_id, "POST", f"https://sheets.googleapis.com/v4/spreadsheets/{d['spreadsheetId']}/values/A1:append", params={"valueInputOption": "USER_ENTERED"}, json={"values": a["rows"]})
        return {"spreadsheet_id": d["spreadsheetId"], "url": d["spreadsheetUrl"]}
    if name == "google.sheets_read":
        meta = await g(ws_id, "GET", f"https://sheets.googleapis.com/v4/spreadsheets/{a['spreadsheet_id']}", params={"fields": "spreadsheetUrl,sheets.properties.title"})
        rng = a.get("range") or meta["sheets"][0]["properties"]["title"]
        d = await g(ws_id, "GET", f"https://sheets.googleapis.com/v4/spreadsheets/{a['spreadsheet_id']}/values/{rng}")
        return {"sheets": [s["properties"]["title"] for s in meta["sheets"]], "range": d.get("range"), "values": d.get("values", [])[:200], "url": meta["spreadsheetUrl"]}
    if name == "google.sheets_append":
        d = await g(ws_id, "POST", f"https://sheets.googleapis.com/v4/spreadsheets/{a['spreadsheet_id']}/values/{a.get('range', 'Sheet1')}:append",
                    params={"valueInputOption": "USER_ENTERED", "includeValuesInResponse": "true"}, json={"values": a["rows"]})
        meta = await g(ws_id, "GET", f"https://sheets.googleapis.com/v4/spreadsheets/{a['spreadsheet_id']}", params={"fields": "spreadsheetUrl"})
        return {"updated_range": d.get("updates", {}).get("updatedRange"), "written": d.get("updates", {}).get("updatedData", {}).get("values"), "url": meta["spreadsheetUrl"]}
    if name == "google.docs_create":
        d = await g(ws_id, "POST", "https://docs.googleapis.com/v1/documents", json={"title": a["title"]})
        if a.get("text"):
            await g(ws_id, "POST", f"https://docs.googleapis.com/v1/documents/{d['documentId']}:batchUpdate", json={"requests": [{"insertText": {"location": {"index": 1}, "text": a["text"]}}]})
        f = await g(ws_id, "GET", f"{G}/drive/v3/files/{d['documentId']}", params={"fields": "webViewLink"})
        return {"document_id": d["documentId"], "url": f.get("webViewLink")}
    if name == "google.docs_read":
        d = await g(ws_id, "GET", f"https://docs.googleapis.com/v1/documents/{a['document_id']}")
        text = "".join(e.get("textRun", {}).get("content", "") for b in d.get("body", {}).get("content", []) for e in b.get("paragraph", {}).get("elements", []))
        return {"title": d.get("title"), "text": text[:7000]}
    if name == "google.drive_search":
        q = str(a.get("query", "")).replace("'", "\\'")
        d = await g(ws_id, "GET", f"{G}/drive/v3/files", params={"q": f"name contains '{q}' and trashed=false", "fields": "files(id,name,mimeType,webViewLink,modifiedTime)", "pageSize": 20})
        return d.get("files", [])
    if name == "google.drive_create_folder":
        d = await g(ws_id, "POST", f"{G}/drive/v3/files", params={"fields": "id,name,webViewLink"}, json={"name": a["name"], "mimeType": "application/vnd.google-apps.folder"})
        return {"id": d["id"], "url": d.get("webViewLink")}
    if name == "google.calendar_list":
        t0 = datetime.now(timezone.utc)
        d = await g(ws_id, "GET", f"{G}/calendar/v3/calendars/primary/events", params={"timeMin": t0.isoformat(), "timeMax": (t0 + timedelta(days=int(a.get("days", 7)))).isoformat(),
                                                                                       "singleEvents": "true", "orderBy": "startTime", "maxResults": 25})
        return [{"summary": e.get("summary"), "start": e.get("start"), "url": e.get("htmlLink")} for e in d.get("items", [])]
    if name == "google.calendar_create":
        d = await g(ws_id, "POST", f"{G}/calendar/v3/calendars/primary/events", json={"summary": a["summary"], "description": a.get("description", ""),
                                                                                      "start": {"dateTime": a["start"]}, "end": {"dateTime": a["end"]}})
        return {"id": d["id"], "url": d.get("htmlLink")}
    if name == "google.youtube_search":
        d = await g(ws_id, "GET", f"{G}/youtube/v3/search", params={"part": "snippet", "q": a.get("query", ""), "type": "video", "maxResults": min(int(a.get("max", 8)), 20)})
        return [{"title": i["snippet"]["title"], "channel": i["snippet"]["channelTitle"], "published": i["snippet"]["publishedAt"],
                 "url": f"https://www.youtube.com/watch?v={i['id']['videoId']}"} for i in d.get("items", []) if i.get("id", {}).get("videoId")]
    if name == "google.classroom_courses":
        d = await g(ws_id, "GET", "https://classroom.googleapis.com/v1/courses", params={"courseStates": "ACTIVE", "pageSize": 30})
        return [{"id": c["id"], "name": c.get("name"), "section": c.get("section"), "url": c.get("alternateLink")} for c in d.get("courses", [])]
    if name == "google.classroom_coursework":
        d = await g(ws_id, "GET", f"https://classroom.googleapis.com/v1/courses/{a['course_id']}/courseWork", params={"pageSize": 30})
        return [{"title": c.get("title"), "due": c.get("dueDate"), "state": c.get("state"), "url": c.get("alternateLink")} for c in d.get("courseWork", [])]
    raise RuntimeError("Unknown Google tool")


# ------------------------------------------------------------------ My Tasks analytics
@router.get("/tasks-analytics")
async def tasks_analytics(days: int = 30, w=Depends(W)):
    tasks = await db.tasks.find({"workspace_id": w["id"]}, {"_id": 0}).to_list(5000)
    today = date.today().isoformat()
    def overdue(t):
        return t.get("deadline") and t["deadline"][:10] < today and t["status"] not in ("completed", "cancelled")
    cnt = lambda st: sum(1 for t in tasks if t["status"] in st)  # noqa: E731
    done, failed = cnt(("completed",)), cnt(("failed",))
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    daily: dict = {}
    for t in tasks:
        if t["status"] == "completed" and (t.get("completed_at") or t.get("updated_at", "")) >= since:
            k = (t.get("completed_at") or t["updated_at"])[:10]
            daily[k] = daily.get(k, 0) + 1
    by = lambda key: sorted([(k, sum(1 for t in tasks if (t.get(key) or "Manual") == k)) for k in {t.get(key) or "Manual" for t in tasks}], key=lambda x: -x[1])  # noqa: E731
    return {"total": len(tasks), "pending": cnt(("pending", "planning")), "in_progress": cnt(("in_progress", "waiting_approval")), "completed": done, "failed": failed,
            "overdue": sum(1 for t in tasks if overdue(t)), "today_completed": sum(1 for t in tasks if t["status"] == "completed" and (t.get("updated_at") or "")[:10] == today),
            "completion_rate": round(100 * done / (done + failed)) if done + failed else None,
            "daily": sorted(daily.items()), "by_agent": by("agent_name")[:10], "by_source": by("source")[:10], "by_priority": by("priority")}


async def register_task(ws_id, title, source, agent_name=None, run_id=None, status="in_progress", description=""):
    key = hashlib.sha1(f"{ws_id}:{source}:{run_id or title}".encode()).hexdigest()
    if await db.tasks.find_one({"workspace_id": ws_id, "dedupe_key": key}):
        return None
    t = {"id": uid(), "workspace_id": ws_id, "title": title[:120], "description": description[:4000], "priority": "medium", "deadline": None, "status": status,
         "agent_id": None, "agent_name": agent_name, "team_id": None, "project_id": None, "subtasks": [], "depends_on": [], "source": source, "run_id": run_id,
         "dedupe_key": key, "created_at": now(), "updated_at": now()}
    await db.tasks.insert_one(t.copy())
    return t["id"]


# ------------------------------------------------------------------ Finance
CATS = ["Food", "Shopping", "Travel", "Education", "Bills", "Entertainment", "Health", "Business", "Salary", "Other"]


class TxIn(BaseModel):
    type: Literal["income", "expense"]
    amount: float = Field(..., gt=0, le=1e10)
    category: str = Field("Other", max_length=40)
    date: str = Field(default_factory=lambda: date.today().isoformat(), pattern=r"^\d{4}-\d{2}-\d{2}$")
    note: str = Field("", max_length=500)
    recurring: bool = False


async def own(coll, oid, w):
    d = await db[coll].find_one({"id": oid, "workspace_id": w["id"]}, {"_id": 0})
    if not d:
        raise HTTPException(404, "Not found")
    return d


@router.get("/finance/transactions")
async def list_tx(month: str = "", q: str = "", w=Depends(W)):
    f = {"workspace_id": w["id"], **({"date": {"$regex": f"^{re.escape(month)}"}} if month else {}), **({"note": {"$regex": re.escape(q), "$options": "i"}} if q else {})}
    return await db.finance.find(f, {"_id": 0}).sort("date", -1).to_list(1000)


@router.post("/finance/transactions")
async def add_tx(body: TxIn, w=Depends(W)):
    t = {"id": uid(), "workspace_id": w["id"], **body.model_dump(), "created_at": now()}
    await db.finance.insert_one(t.copy())
    t.pop("_id", None)
    await budget_alert(w, t)
    return t


@router.put("/finance/transactions/{tid}")
async def edit_tx(tid: str, body: TxIn, w=Depends(W)):
    await own("finance", tid, w)
    await db.finance.update_one({"id": tid}, {"$set": body.model_dump()})
    return await own("finance", tid, w)


@router.delete("/finance/transactions/{tid}")
async def del_tx(tid: str, w=Depends(W)):
    await own("finance", tid, w)
    await db.finance.delete_one({"id": tid, "workspace_id": w["id"]})
    return {"ok": True}


class BudgetIn(BaseModel):
    month: str = Field(..., pattern=r"^\d{4}-\d{2}$")
    category: Optional[str] = None
    amount: float = Field(..., gt=0)


@router.put("/finance/budgets")
async def set_budget(body: BudgetIn, w=Depends(W)):
    await db.budgets.update_one({"workspace_id": w["id"], "month": body.month, "category": body.category}, {"$set": {"amount": body.amount, "id": uid()}}, upsert=True)
    return body.model_dump()


class GoalIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    target: float = Field(..., gt=0)
    saved: float = Field(0, ge=0)
    deadline: Optional[str] = None


@router.post("/finance/savings")
async def add_saving(body: GoalIn, w=Depends(W)):
    d = {"id": uid(), "workspace_id": w["id"], **body.model_dump(), "created_at": now()}
    await db.savings_goals.insert_one(d.copy())
    d.pop("_id", None)
    return d


@router.put("/finance/savings/{gid}")
async def edit_saving(gid: str, body: GoalIn, w=Depends(W)):
    await own("savings_goals", gid, w)
    await db.savings_goals.update_one({"id": gid}, {"$set": body.model_dump()})
    return await own("savings_goals", gid, w)


@router.delete("/finance/savings/{gid}")
async def del_saving(gid: str, w=Depends(W)):
    await db.savings_goals.delete_one({"id": gid, "workspace_id": w["id"]})
    return {"ok": True}


class LoanIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    principal: float = Field(..., gt=0)
    outstanding: float = Field(..., ge=0)
    emi: float = Field(..., ge=0)
    due_day: int = Field(5, ge=1, le=28)


@router.post("/finance/loans")
async def add_loan(body: LoanIn, w=Depends(W)):
    d = {"id": uid(), "workspace_id": w["id"], **body.model_dump(), "created_at": now()}
    await db.loans.insert_one(d.copy())
    d.pop("_id", None)
    return d


@router.delete("/finance/loans/{lid}")
async def del_loan(lid: str, w=Depends(W)):
    await db.loans.delete_one({"id": lid, "workspace_id": w["id"]})
    return {"ok": True}


async def budget_alert(w, t):
    if t["type"] != "expense":
        return
    m = t["date"][:7]
    for b in await db.budgets.find({"workspace_id": w["id"], "month": m, "category": {"$in": [None, t["category"]]}}).to_list(5):
        spent = sum(x["amount"] for x in await db.finance.find({"workspace_id": w["id"], "type": "expense", "date": {"$regex": f"^{m}"},
                                                                 **({"category": b["category"]} if b["category"] else {})}).to_list(5000))
        if spent > b["amount"]:
            await engine.notify(w["id"], "failed", "Budget exceeded", f"{b['category'] or 'Total'} budget for {m}: spent {spent:.0f} of {b['amount']:.0f}", None)


@router.get("/finance/summary")
async def fin_summary(month: str = "", w=Depends(W)):
    month = month or date.today().isoformat()[:7]
    tx = await db.finance.find({"workspace_id": w["id"]}, {"_id": 0}).to_list(20000)
    cur = [t for t in tx if t["date"].startswith(month)]
    inc = sum(t["amount"] for t in cur if t["type"] == "income")
    exp = sum(t["amount"] for t in cur if t["type"] == "expense")
    by_cat: dict = {}
    for t in cur:
        if t["type"] == "expense":
            by_cat[t["category"]] = by_cat.get(t["category"], 0) + t["amount"]
    months: dict = {}
    for t in tx:
        k = t["date"][:7]
        months.setdefault(k, {"income": 0, "expense": 0})[t["type"]] += t["amount"]
    budgets = await db.budgets.find({"workspace_id": w["id"], "month": month}, {"_id": 0}).to_list(50)
    for b in budgets:
        b["spent"] = by_cat.get(b["category"], 0) if b["category"] else exp
        b["remaining"] = b["amount"] - b["spent"]
    loans = await db.loans.find({"workspace_id": w["id"]}, {"_id": 0}).to_list(50)
    return {"month": month, "income": inc, "expense": exp, "net": inc - exp, "by_category": sorted(by_cat.items(), key=lambda x: -x[1]),
            "top_category": max(by_cat, key=by_cat.get) if by_cat else None, "trend": sorted(months.items())[-6:], "budgets": budgets,
            "savings": await db.savings_goals.find({"workspace_id": w["id"]}, {"_id": 0}).to_list(50), "loans": loans,
            "recurring": [t for t in tx if t.get("recurring")][:20], "categories": CATS}


class CmdIn(BaseModel):
    text: str = Field(..., min_length=2, max_length=500)


@router.post("/finance/command")
async def fin_command(body: CmdIn, w=Depends(W)):
    raw = await engine.llm(w["id"], f"Convert the finance request to JSON only. Today is {date.today().isoformat()}. Categories: {', '.join(CATS)}. "
                           'Schemas: {"action":"add","type":"income|expense","amount":n,"category":"...","date":"YYYY-MM-DD","note":"..."} | {"action":"summary","month":"YYYY-MM"} | '
                           '{"action":"savings_goal","name":"...","target":n} | {"action":"top_category","month":"YYYY-MM"} | {"action":"unknown"}', body.text)
    a = parse_json(raw) or {"action": "unknown"}
    if a.get("action") == "add":
        t = await add_tx(TxIn(type=a.get("type", "expense"), amount=float(a["amount"]), category=a.get("category") if a.get("category") in CATS else "Other",
                              date=a.get("date") or date.today().isoformat(), note=a.get("note", body.text)[:500]), w)
        return {"message": f"Added {t['type']} of {t['amount']:.2f} in {t['category']} on {t['date']}.", "result": t}
    if a.get("action") in ("summary", "top_category"):
        s = await fin_summary(a.get("month") or "", w)
        if a["action"] == "top_category":
            return {"message": f"Highest spending in {s['month']}: {s['top_category'] or 'no expenses yet'}" + (f" ({dict(s['by_category'])[s['top_category']]:.2f})" if s["top_category"] else ""), "result": s}
        return {"message": f"{s['month']}: income {s['income']:.2f}, expenses {s['expense']:.2f}, saved {s['net']:.2f}.", "result": s}
    if a.get("action") == "savings_goal":
        g_ = await add_saving(GoalIn(name=a.get("name", "Savings"), target=float(a["target"])), w)
        return {"message": f"Created savings goal '{g_['name']}' for {g_['target']:.2f}.", "result": g_}
    return {"message": "I couldn't map that to a finance action. Try 'Add ₹500 food expense today' or 'Show my monthly expenses'.", "result": None}


# ------------------------------------------------------------------ Habits
class HabitIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    schedule: Literal["daily", "weekly", "monthly"] = "daily"
    routine: Literal["none", "morning", "evening"] = "none"
    reminder_time: Optional[str] = Field(None, pattern=r"^\d{2}:\d{2}$")
    notes: str = Field("", max_length=300)


def period_key(sched, d: date):
    return d.isoformat() if sched == "daily" else (f"{d.isocalendar()[0]}-W{d.isocalendar()[1]:02d}" if sched == "weekly" else d.isoformat()[:7])


async def habit_stats(h):
    cks = await db.habit_checkins.find({"habit_id": h["id"]}, {"_id": 0}).to_list(5000)
    done = {c["period"] for c in cks if c["status"] == "done"}
    today = date.today()
    step = {"daily": timedelta(days=1), "weekly": timedelta(weeks=1), "monthly": timedelta(days=31)}[h["schedule"]]
    cur, d = 0, today
    if period_key(h["schedule"], d) not in done:
        d -= step
    while period_key(h["schedule"], d) in done:
        cur += 1
        d -= step
    longest, run = 0, 0
    keys = sorted({period_key(h["schedule"], today - timedelta(days=i)) for i in range(400)})
    for k in keys:
        run = run + 1 if k in done else 0
        longest = max(longest, run)
    last30 = {period_key(h["schedule"], today - timedelta(days=i)) for i in range(30)}
    return {"current_streak": cur, "longest_streak": longest, "done_today": period_key(h["schedule"], today) in done,
            "completion_30d": round(100 * len(done & last30) / len(last30)), "skipped_30d": sum(1 for c in cks if c["status"] == "skipped" and c["period"] in last30),
            "calendar": sorted(p for p in done if p in last30)}


@router.get("/habits")
async def list_habits(w=Depends(W)):
    hs = await db.habits.find({"workspace_id": w["id"], "archived": {"$ne": True}}, {"_id": 0}).sort("created_at", 1).to_list(200)
    return [{**h, "stats": await habit_stats(h)} for h in hs]


@router.post("/habits")
async def add_habit(body: HabitIn, w=Depends(W)):
    h = {"id": uid(), "workspace_id": w["id"], **body.model_dump(), "archived": False, "created_at": now()}
    await db.habits.insert_one(h.copy())
    h.pop("_id", None)
    return h


@router.put("/habits/{hid}")
async def edit_habit(hid: str, body: HabitIn, w=Depends(W)):
    await own("habits", hid, w)
    await db.habits.update_one({"id": hid}, {"$set": body.model_dump()})
    return await own("habits", hid, w)


@router.delete("/habits/{hid}")
async def del_habit(hid: str, w=Depends(W)):
    await own("habits", hid, w)
    await db.habits.update_one({"id": hid}, {"$set": {"archived": True}})
    return {"ok": True}


class CheckIn(BaseModel):
    status: Literal["done", "skipped", "undo"] = "done"
    reason: str = Field("", max_length=200)
    day: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")


@router.post("/habits/{hid}/checkin")
async def checkin(hid: str, body: CheckIn, w=Depends(W)):
    h = await own("habits", hid, w)
    p = period_key(h["schedule"], date.fromisoformat(body.day) if body.day else date.today())
    if body.status == "undo":
        await db.habit_checkins.delete_one({"habit_id": hid, "period": p})
    else:
        await db.habit_checkins.update_one({"habit_id": hid, "period": p}, {"$set": {"workspace_id": w["id"], "status": body.status, "reason": body.reason, "at": now()}}, upsert=True)
    return {"period": p, "stats": await habit_stats(h)}


@router.post("/habits/command")
async def habit_command(body: CmdIn, w=Depends(W)):
    hs = await db.habits.find({"workspace_id": w["id"], "archived": {"$ne": True}}, {"_id": 0, "id": 1, "name": 1}).to_list(200)
    raw = await engine.llm(w["id"], 'Map the habit request to JSON only: {"action":"create","name":"...","schedule":"daily|weekly|monthly","routine":"none|morning|evening"} | '
                           '{"action":"complete","habit_id":"..."} | {"action":"report"} | {"action":"unknown"}. Existing habits: ' + json.dumps(hs), body.text)
    a = parse_json(raw) or {"action": "unknown"}
    if a.get("action") == "create":
        h = await add_habit(HabitIn(name=a.get("name", body.text)[:80], schedule=a.get("schedule", "daily"), routine=a.get("routine", "none")), w)
        return {"message": f"Created {h['schedule']} habit '{h['name']}'."}
    if a.get("action") == "complete" and any(x["id"] == a.get("habit_id") for x in hs):
        r = await checkin(a["habit_id"], CheckIn(status="done"), w)
        return {"message": f"Marked done. Current streak: {r['stats']['current_streak']}."}
    if a.get("action") == "report":
        rows = await list_habits(w)
        return {"message": "\n".join(f"{h['name']}: {h['stats']['completion_30d']}% in 30 days, streak {h['stats']['current_streak']} (best {h['stats']['longest_streak']})" for h in rows) or "No habits yet."}
    return {"message": "Try 'Add a daily 2-hour study habit' or 'Mark my workout completed'."}


# ------------------------------------------------------------------ Goals & AI Company
class GoalPlanIn(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    deadline: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    context: str = Field("", max_length=2000)


@router.post("/goals")
async def create_goal(body: GoalPlanIn, w=Depends(W)):
    import ecosystem
    raw = await engine.llm(w["id"], f"Today is {date.today().isoformat()}. Break the goal into 3-6 milestones with 2-4 concrete tasks each. Reply ONLY JSON: "
                           '{"milestones":[{"title":"...","due":"YYYY-MM-DD","tasks":["..."],"specialist":"role keyword"}]}', f"Goal: {body.title}\nDeadline: {body.deadline or 'none'}\n{body.context}")
    plan = parse_json(raw) or {}
    if not plan.get("milestones"):
        raise HTTPException(502, "Could not plan this goal, try rephrasing")
    gid, ms = uid(), []
    for m in plan["milestones"][:6]:
        best = (await ecosystem.search_agents(str(m.get("specialist", m.get("title", ""))), 1) or [{}])[0]
        tids = []
        for tt in m.get("tasks", [])[:4]:
            tid = await register_task(w["id"], str(tt), "Goal Engine", best.get("name"), run_id=f"{gid}:{tt}", status="pending", description=f"Goal: {body.title} · Milestone: {m.get('title')}")
            if tid:
                await db.tasks.update_one({"id": tid}, {"$set": {"deadline": m.get("due"), "goal_id": gid}})
                tids.append(tid)
        ms.append({"title": str(m.get("title"))[:120], "due": m.get("due"), "agent_id": best.get("id"), "agent_name": best.get("name"), "task_ids": tids})
    d = {"id": gid, "workspace_id": w["id"], "title": body.title, "deadline": body.deadline, "milestones": ms, "status": "active", "created_at": now()}
    await db.goals.insert_one(d.copy())
    d.pop("_id", None)
    return d


@router.get("/goals")
async def list_goals(w=Depends(W)):
    gs = await db.goals.find({"workspace_id": w["id"]}, {"_id": 0}).sort("created_at", -1).to_list(100)
    today = date.today().isoformat()
    for gl in gs:
        ids = [t for m in gl["milestones"] for t in m["task_ids"]]
        ts = {t["id"]: t for t in await db.tasks.find({"id": {"$in": ids}}, {"_id": 0, "id": 1, "status": 1, "deadline": 1}).to_list(500)}
        gl["progress"] = round(100 * sum(1 for t in ts.values() if t["status"] == "completed") / len(ids)) if ids else 0
        gl["delayed"] = sum(1 for t in ts.values() if t.get("deadline") and t["deadline"][:10] < today and t["status"] != "completed")
        for m in gl["milestones"]:
            m["done"] = sum(1 for i in m["task_ids"] if ts.get(i, {}).get("status") == "completed")
    return gs


DEPTS = {"Executive": "Chief Executive Officer", "Finance": "Chief Financial Officer", "Marketing": "Marketing Strategist", "Sales": "Sales Coach",
         "Human Resources": "HR Assistant", "Operations": "Operations Optimizer", "Customer Support": "Customer Support Agent",
         "Research and Development": "Research Assistant", "Technology": "Cloud Architect"}


class CompanyIn(BaseModel):
    name: str = Field(..., min_length=2, max_length=80)
    industry: str = Field("", max_length=80)
    departments: List[str] = list(DEPTS)


@router.post("/companies")
async def create_company(body: CompanyIn, w=Depends(W)):
    import ecosystem
    deps = []
    for dn in body.departments:
        if dn not in DEPTS:
            continue
        best = (await ecosystem.search_agents(DEPTS[dn], 1) or [{}])[0]
        deps.append({"name": dn, "head_title": f"AI {DEPTS[dn]}", "agent_id": best.get("id"), "agent_name": best.get("name"), "target": "", "responsibilities": ""})
    c = {"id": uid(), "workspace_id": w["id"], "name": body.name, "industry": body.industry, "departments": deps, "created_at": now()}
    await db.companies.insert_one(c.copy())
    c.pop("_id", None)
    return c


@router.get("/companies")
async def list_companies(w=Depends(W)):
    return await db.companies.find({"workspace_id": w["id"]}, {"_id": 0}).sort("created_at", -1).to_list(50)


class DeptIn(BaseModel):
    target: str = Field("", max_length=300)
    responsibilities: str = Field("", max_length=600)
    agent_id: Optional[str] = None


@router.put("/companies/{cid}/departments/{name}")
async def edit_dept(cid: str, name: str, body: DeptIn, w=Depends(W)):
    c = await own("companies", cid, w)
    for d in c["departments"]:
        if d["name"] == name:
            d.update(target=body.target, responsibilities=body.responsibilities)
            if body.agent_id:
                a = await db.hub_agents.find_one({"id": body.agent_id}, {"_id": 0, "name": 1})
                if not a:
                    raise HTTPException(404, "Agent not found")
                d.update(agent_id=body.agent_id, agent_name=a["name"])
    await db.companies.update_one({"id": cid}, {"$set": {"departments": c["departments"]}})
    return await own("companies", cid, w)


@router.post("/companies/{cid}/command")
async def company_command(cid: str, body: CmdIn, w=Depends(W)):
    import ecosystem
    c = await own("companies", cid, w)
    roster = "; ".join(f"{d['name']} dept headed by {d['agent_name']} (target: {d['target'] or 'n/a'})" for d in c["departments"])
    return await ecosystem.start_orchestration(w, f"You are coordinating the virtual company '{c['name']}' ({c['industry']}). Departments: {roster}. "
                                                  f"Assign work to the relevant departments' specialists and produce an executive summary.\n\nCEO instruction: {body.text}", "auto")


# ------------------------------------------------------------------ product analytics (first-party)
class EventIn(BaseModel):
    name: str = Field(..., max_length=60)
    screen: str = Field("", max_length=120)


@router.post("/analytics/events")
async def track(body: EventIn, w=Depends(W)):
    await db.app_events.insert_one({"workspace_id": w["id"], "name": body.name, "screen": body.screen, "day": date.today().isoformat(), "created_at": now()})
    return {"ok": True}


@router.get("/admin/product-analytics")
async def product_analytics(request: Request, w=Depends(W)):
    if not w.get("is_owner"):
        raise HTTPException(403, "Admin access required")
    d = lambda n: (date.today() - timedelta(days=n)).isoformat()  # noqa: E731
    act = lambda n: db.app_events.distinct("workspace_id", {"day": {"$gte": d(n)}})  # noqa: E731
    screens = await db.app_events.aggregate([{"$match": {"name": "screen_view", "day": {"$gte": d(30)}}}, {"$group": {"_id": "$screen", "n": {"$sum": 1}}}, {"$sort": {"n": -1}}, {"$limit": 15}]).to_list(15)
    daily = await db.app_events.aggregate([{"$match": {"day": {"$gte": d(14)}}}, {"$group": {"_id": "$day", "users": {"$addToSet": "$workspace_id"}, "events": {"$sum": 1}}}, {"$sort": {"_id": 1}}]).to_list(15)
    return {"dau": len(await act(0)), "wau": len(await act(6)), "mau": len(await act(29)), "registered_users": await db.users.count_documents({}),
            "new_users_7d": await db.users.count_documents({"created_at": {"$gte": d(7)}}), "top_screens": [{"screen": s["_id"], "views": s["n"]} for s in screens],
            "daily": [{"day": x["_id"], "users": len(x["users"]), "events": x["events"]} for x in daily],
            "source": "First-party TEAMLO AI event tracking (Firebase Analytics is not connected)"}

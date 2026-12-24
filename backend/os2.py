"""TEAMLO AI OS modules (part 2): Emergent-managed Google sign-in, persistent sessions & Security Center,
push notifications (Emergent relay), Cloud Computer (sandboxed Python + persistent files + AI operator),
AI App Builder (generated single-file web apps with share links), Knowledge Graph."""
import asyncio
import hashlib
import logging
import os
import secrets
import shutil
import subprocess
import tempfile
import time
from datetime import datetime, timedelta, timezone
from typing import List, Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

import gateway
from engine import activity, now, parse_json, uid
from os_modules import W, _issue, optional_ws

router = APIRouter()
db = None
log = logging.getLogger("os2")
SESSION_DAYS = 30


def init(database):
    global db
    db = database
    _prepare_sandbox()


async def U(w=Depends(W)):
    """Signed-in account required (device-only workspaces cannot use compute or AI-heavy features)."""
    if not w.get("user_id"):
        raise HTTPException(401, "Sign in to use this feature")
    return w


def session_expiry() -> str:
    return (datetime.now(timezone.utc) + timedelta(days=SESSION_DAYS)).isoformat()


async def ai(w, system, prompt) -> str:
    return await gateway.complete(w, system, prompt)


# ------------------------------------------------------------------ Emergent-managed Google sign-in
class SessionIn(BaseModel):
    session_id: str = Field(..., min_length=4, max_length=500)


@router.post("/auth/session")
async def emergent_session(body: SessionIn, request: Request):
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.get("https://api.emergent.sh/auth/v1/env/oauth/session-data", headers={"X-Session-ID": body.session_id})
    if r.status_code != 200:
        raise HTTPException(401, "Google sign-in could not be completed. Please try again.")
    info = r.json()
    email = (info.get("email") or "").lower().strip()
    if not email:
        raise HTTPException(401, "Google did not share an email address")
    u = await db.users.find_one({"email": email})
    if not u:
        u = {"id": uid(), "email": email, "name": info.get("name") or email.split("@")[0], "picture": info.get("picture"), "password_hash": None,
             "google_sub": info.get("id"), "email_verified": True, "auth_provider": "google", "created_at": now()}
        await db.users.insert_one(u.copy())
    else:
        await db.users.update_one({"id": u["id"]}, {"$set": {"email_verified": True, "picture": info.get("picture") or u.get("picture"), "google_sub": u.get("google_sub") or info.get("id")}})
    return await _issue(u, await optional_ws(request), request)


# ------------------------------------------------------------------ Security Center
def _tok_hash(request: Request) -> str:
    import server
    return server._hash((request.headers.get("authorization") or "")[7:])


@router.get("/security/overview")
async def security_overview(request: Request, w=Depends(W)):
    if not w.get("user_id"):
        raise HTTPException(401, "Sign in first")
    cur = _tok_hash(request)
    sess = await db.sessions.find({"user_id": w["user_id"]}, {"_id": 0}).sort("created_at", -1).to_list(50)
    u = await db.users.find_one({"id": w["user_id"]}, {"_id": 0, "email": 1})
    ev = await db.security_events.find({"$or": [{"workspace_id": w["id"]}, {"email": (u or {}).get("email", "-")}]}, {"_id": 0}).sort("created_at", -1).to_list(30)
    creds = await db.credentials.find({"workspace_id": w["id"]}, {"_id": 0, "key": 1, "status": 1, "account": 1, "updated_at": 1}).to_list(50)
    return {"sessions": [{"id": s["id"], "device": s.get("device") or "Unknown device", "created_at": s["created_at"], "last_used_at": s.get("last_used_at"),
                          "expires_at": s.get("expires_at"), "current": s.get("token_hash") == cur} for s in sess],
            "events": ev, "connections": creds, "session_days": SESSION_DAYS}


@router.delete("/security/sessions/{sid}")
async def revoke_session(sid: str, w=Depends(W)):
    r = await db.sessions.delete_one({"id": sid, "user_id": w.get("user_id") or "-"})
    if not r.deleted_count:
        raise HTTPException(404, "Session not found")
    await activity(w["id"], "security", "Signed out a device")
    return {"ok": True}


@router.post("/security/signout-others")
async def signout_others(request: Request, w=Depends(W)):
    r = await db.sessions.delete_many({"user_id": w.get("user_id") or "-", "token_hash": {"$ne": _tok_hash(request)}})
    await activity(w["id"], "security", f"Signed out {r.deleted_count} other device(s)")
    return {"revoked": r.deleted_count}


# ------------------------------------------------------------------ Push notifications (Emergent relay)
PUSH_BASE_URL = "https://integrations.emergentagent.com"


def _push_headers() -> dict:
    return {"X-Push-Key": os.environ.get("EMERGENT_PUSH_KEY", "placeholder")}


class RegisterPushIn(BaseModel):
    platform: str = Field(..., pattern="^(android|ios)$")
    device_token: str = Field(..., min_length=10, max_length=4096)


@router.post("/register-push", status_code=201)
async def register_push(body: RegisterPushIn, w=Depends(W)):
    if not w.get("user_id"):
        raise HTTPException(401, "Sign in first")
    async with httpx.AsyncClient(base_url=PUSH_BASE_URL, timeout=10) as c:
        resp = await c.post("/api/v1/push/users/register", json={"user_id": w["user_id"], "platform": body.platform, "device_token": body.device_token}, headers=_push_headers())
    if resp.status_code == 401:
        raise HTTPException(500, "Push is not set up yet (publish and deploy the app)")
    if resp.status_code >= 500:
        raise HTTPException(502, "Push provider unavailable")
    resp.raise_for_status()
    await db.workspaces.update_one({"id": w["id"]}, {"$set": {"push_registered_at": now(), "push_platform": body.platform}})
    return {"status": "registered"}


async def send_push(recipients: List[str], data: dict, idempotency_key: Optional[str] = None, _attempt: int = 0) -> None:
    if not recipients:
        return
    payload: dict = {"recipients": recipients[:100], "data": data}
    if idempotency_key:
        payload["$idempotency_key"] = idempotency_key
    async with httpx.AsyncClient(base_url=PUSH_BASE_URL, timeout=10) as c:
        resp = await c.post("/api/v1/push/trigger", json=payload, headers=_push_headers())
    if resp.status_code == 401:
        raise RuntimeError("Push is not set up yet (publish and deploy the app)")
    is_json = resp.headers.get("content-type", "").startswith("application/json")
    code = resp.json().get("code", "") if is_json else ""
    if code == "idempotency_key_in_progress" and idempotency_key and _attempt < 3:
        await asyncio.sleep(3)
        return await send_push(recipients, data, idempotency_key, _attempt + 1)
    if code in ("insufficient_credits", "integration_disabled", "daily_limit_reached"):
        log.warning("Push paused: %s: %s", code, resp.json().get("message", ""))
        await db.push_log.insert_one({"id": uid(), "status": "paused", "code": code, "created_at": now()})
        return
    if resp.status_code >= 500:
        raise RuntimeError("Push provider unavailable")
    resp.raise_for_status()


async def push_for_workspace(ws_id: str, title: str, message: str, action_url: str = "/notifications"):
    """Non-blocking push for server-side events (approval needed, run finished, budget alert...)."""
    try:
        ws = await db.workspaces.find_one({"id": ws_id}, {"_id": 0, "user_id": 1, "settings": 1})
        if not ws or not ws.get("user_id") or (ws.get("settings") or {}).get("push_enabled") is False:
            return
        await send_push([ws["user_id"]], {"title": title[:60], "message": message[:200], "action_url": action_url})
        await db.push_log.insert_one({"id": uid(), "workspace_id": ws_id, "status": "sent", "title": title[:60], "created_at": now()})
    except Exception as e:  # noqa: BLE001
        log.warning("Push failed (non-blocking): %s", e)
        await db.push_log.insert_one({"id": uid(), "workspace_id": ws_id, "status": "failed", "error": str(e)[:200], "created_at": now()})


@router.get("/push/status")
async def push_status(w=Depends(W)):
    last = await db.push_log.find({"workspace_id": w["id"]}, {"_id": 0}).sort("created_at", -1).to_list(10)
    return {"registered_at": w.get("push_registered_at"), "platform": w.get("push_platform"), "enabled": (w.get("settings") or {}).get("push_enabled", True),
            "relay_ready": os.environ.get("EMERGENT_PUSH_KEY", "placeholder") != "placeholder", "recent": last}


@router.post("/push/test")
async def push_test(w=Depends(W)):
    if not w.get("user_id"):
        raise HTTPException(401, "Sign in first")
    try:
        await send_push([w["user_id"]], {"title": "TEAMLO AI", "message": "Test notification: push is working.", "action_url": "/notifications"})
    except Exception as e:  # noqa: BLE001
        raise HTTPException(503, str(e))
    return {"ok": True}


# ------------------------------------------------------------------ Cloud Computer
MAX_FILE = 1_000_000
MAX_FILES = 60
_SRC_RUNNER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cloud_runner.py")
RUNNER = "/opt/teamlo_sandbox/cloud_runner.py"


def _prepare_sandbox():
    """Install the runner outside the app folder and make the backend folder unreadable to sandbox users."""
    global RUNNER
    try:
        os.makedirs(os.path.dirname(RUNNER), mode=0o755, exist_ok=True)
        shutil.copyfile(_SRC_RUNNER, RUNNER)
        os.chmod(RUNNER, 0o644)
        if os.getuid() == 0:
            here = os.path.dirname(os.path.abspath(__file__))
            os.chmod(here, 0o700)
            for p in (os.path.join(here, ".env"), os.path.join(os.path.dirname(here), "memory", "test_credentials.md"), os.path.join(os.path.dirname(here), "backend_test.py")):
                if os.path.exists(p):
                    os.chmod(p, 0o600)
    except OSError as e:
        log.warning("sandbox prepare failed: %s", e)
        RUNNER = _SRC_RUNNER
PY = "/usr/bin/python3" if os.path.exists("/usr/bin/python3") else "python3"


class FileIn(BaseModel):
    path: str = Field(..., min_length=1, max_length=120, pattern=r"^[A-Za-z0-9_\-./ ]+$")
    content: str = Field("", max_length=MAX_FILE)


def _clean(path: str) -> str:
    p = os.path.normpath(path.strip().lstrip("/"))
    if p.startswith("..") or p in (".", ""):
        raise HTTPException(400, "Invalid file path")
    return p


@router.get("/cloud/files")
async def cloud_files(w=Depends(U)):
    files = await db.cloud_files.find({"workspace_id": w["id"]}, {"_id": 0, "content": 0}).sort("path", 1).to_list(MAX_FILES)
    used = sum(f.get("size", 0) for f in files)
    return {"files": files, "used_bytes": used, "limit_files": MAX_FILES}


@router.get("/cloud/file")
async def cloud_file(path: str, w=Depends(U)):
    f = await db.cloud_files.find_one({"workspace_id": w["id"], "path": _clean(path)}, {"_id": 0})
    if not f:
        raise HTTPException(404, "File not found")
    return f


async def _save_file(ws_id, path, content):
    p = _clean(path)
    if not await db.cloud_files.find_one({"workspace_id": ws_id, "path": p}) and await db.cloud_files.count_documents({"workspace_id": ws_id}) >= MAX_FILES:
        raise HTTPException(400, f"Your Cloud Computer holds up to {MAX_FILES} files. Delete some first.")
    await db.cloud_files.update_one({"workspace_id": ws_id, "path": p}, {"$set": {"content": content, "size": len(content.encode()), "updated_at": now()},
                                                                         "$setOnInsert": {"id": uid(), "created_at": now()}}, upsert=True)
    return p


@router.put("/cloud/file")
async def cloud_save(body: FileIn, w=Depends(U)):
    return {"path": await _save_file(w["id"], body.path, body.content)}


@router.delete("/cloud/file")
async def cloud_delete(path: str, w=Depends(U)):
    r = await db.cloud_files.delete_one({"workspace_id": w["id"], "path": _clean(path)})
    if not r.deleted_count:
        raise HTTPException(404, "File not found")
    return {"ok": True}


def _demote(sandbox_uid):
    import resource
    resource.setrlimit(resource.RLIMIT_CPU, (20, 20))
    resource.setrlimit(resource.RLIMIT_AS, (768 * 1024 * 1024, 768 * 1024 * 1024))
    resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_FILE * 5, MAX_FILE * 5))
    resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
    os.setsid()
    if os.getuid() == 0:
        os.setgroups([])
        os.setgid(sandbox_uid)
        os.setuid(sandbox_uid)


def _execute(code: str, files: list) -> dict:
    work = tempfile.mkdtemp(prefix="teamlo_cc_")
    suid = 200000 + secrets.randbelow(800000)  # unique unprivileged uid per run: runs cannot see each other
    try:
        for f in files:
            dst = os.path.join(work, f["path"])
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, "w", encoding="utf-8") as fh:
                fh.write(f.get("content", ""))
        if os.getuid() == 0:
            for root, dirs, fs in os.walk(work):
                for n in dirs + fs:
                    os.chown(os.path.join(root, n), suid, suid)
            os.chown(work, suid, suid)
        before = {f["path"]: f.get("content", "") for f in files}
        t0 = time.time()
        try:
            p = subprocess.run([PY, "-I", "-B", RUNNER], input=code, capture_output=True, text=True, cwd=work, timeout=30,
                               preexec_fn=lambda: _demote(suid), env={"PATH": "/usr/bin:/bin", "HOME": work, "LANG": "C.UTF-8"})
            out, err, rc, timed = p.stdout, p.stderr, p.returncode, False
        except subprocess.TimeoutExpired as e:
            out, err, rc, timed = (e.stdout or b"").decode("utf-8", "ignore") if isinstance(e.stdout, bytes) else (e.stdout or ""), "Stopped: the program ran longer than 30 seconds", -9, True
        changed = []
        for root, _, fs in os.walk(work):
            for n in fs:
                full = os.path.join(root, n)
                rel = os.path.relpath(full, work)
                if os.path.getsize(full) > MAX_FILE or "__pycache__" in rel:
                    continue
                try:
                    with open(full, encoding="utf-8") as fh:
                        txt = fh.read()
                except UnicodeDecodeError:
                    continue
                if before.get(rel) != txt:
                    changed.append({"path": rel, "content": txt})
        err = err.replace(RUNNER, "sandbox")
        if rc < 0 and not err:
            err = "Stopped: the program used more than its CPU or memory limit (20 s CPU, 768 MB)"
        return {"stdout": out[-20000:], "stderr": err[-8000:], "exit_code": rc, "timed_out": timed, "duration_ms": int((time.time() - t0) * 1000), "changed": changed[:20]}
    finally:
        shutil.rmtree(work, ignore_errors=True)


async def _run(w, code, source="manual", goal=None):
    files = await db.cloud_files.find({"workspace_id": w["id"]}, {"_id": 0, "path": 1, "content": 1}).to_list(MAX_FILES)
    res = await run_in_threadpool(_execute, code, files)
    for c in res["changed"]:
        try:
            await _save_file(w["id"], c["path"], c["content"])
        except HTTPException:
            pass
    rec = {"id": uid(), "workspace_id": w["id"], "code": code[:20000], "source": source, "goal": goal, "stdout": res["stdout"], "stderr": res["stderr"],
           "exit_code": res["exit_code"], "timed_out": res["timed_out"], "duration_ms": res["duration_ms"], "files_changed": [c["path"] for c in res["changed"]], "created_at": now()}
    await db.cloud_runs.insert_one(rec.copy())
    rec.pop("workspace_id")
    return rec


class RunCodeIn(BaseModel):
    code: str = Field(..., min_length=1, max_length=20000)


@router.post("/cloud/run")
async def cloud_run(body: RunCodeIn, w=Depends(U)):
    return await _run(w, body.code)


@router.post("/cloud/run-file")
async def cloud_run_file(path: str, w=Depends(U)):
    f = await cloud_file(path, w)
    return await _run(w, f["content"], source=f"file:{f['path']}")


@router.delete("/cloud/runs")
async def clear_cloud_runs(w=Depends(U)):
    r = await db.cloud_runs.delete_many({"workspace_id": w["id"]})
    return {"deleted": r.deleted_count}


@router.get("/cloud/runs")
async def cloud_runs(w=Depends(U)):
    return await db.cloud_runs.find({"workspace_id": w["id"]}, {"_id": 0, "workspace_id": 0}).sort("created_at", -1).to_list(30)


class OperatorIn(BaseModel):
    goal: str = Field(..., min_length=3, max_length=2000)


OPERATOR_SYS = ("You are the TEAMLO AI Cloud Computer operator. You write ONE self-contained Python 3.11 program (standard library only; no network, no "
                "subprocess, files only in the current folder) that accomplishes the user's goal and prints a clear result. Save any output files the user "
                "asked for into the current folder. Reply ONLY with JSON: {\"plan\": \"one sentence\", \"code\": \"...python...\"}.")


@router.post("/cloud/operator")
async def cloud_operator(body: OperatorIn, w=Depends(U)):
    """AI operator: plan → write code → run in the sandbox → self-heal from errors (up to 3 attempts)."""
    files = await db.cloud_files.find({"workspace_id": w["id"]}, {"_id": 0, "path": 1, "size": 1}).to_list(MAX_FILES)
    ctx = "Files in the folder: " + (", ".join(f"{f['path']} ({f['size']} B)" for f in files) or "none")
    attempts, prompt = [], f"Goal: {body.goal}\n{ctx}"
    for i in range(3):
        j = parse_json(await ai(w, OPERATOR_SYS, prompt)) or {}
        code = j.get("code")
        if not code:
            raise HTTPException(502, "The AI did not return runnable code. Try rephrasing the goal.")
        r = await _run(w, code, source="operator", goal=body.goal)
        attempts.append({"attempt": i + 1, "plan": j.get("plan", ""), "run": r})
        if r["exit_code"] == 0:
            break
        prompt = f"Goal: {body.goal}\n{ctx}\nYour previous program failed:\n```python\n{code[:6000]}\n```\nError output:\n{r['stderr'][-3000:]}\nFix it."
    ok = attempts[-1]["run"]["exit_code"] == 0
    await activity(w["id"], "cloud", f"Cloud Computer {'completed' if ok else 'could not complete'}: {body.goal[:80]}")
    return {"ok": ok, "attempts": attempts}


# ------------------------------------------------------------------ AI App Builder
APP_SYS = ("You are TEAMLO AI App Builder. Produce ONE complete, working, mobile-friendly single-file web app (HTML with inline CSS and JavaScript, "
           "no external scripts, fonts or network requests). It must be fully functional, not a mockup: every button works. Keep state in JavaScript "
           "memory; if you persist, wrap localStorage in try/catch because it may be unavailable. Reply ONLY with JSON: "
           "{\"name\": \"short app name\", \"description\": \"one sentence\", \"html\": \"<!doctype html>...\"}.")


class AppIn(BaseModel):
    prompt: str = Field(..., min_length=5, max_length=3000)


class AppEditIn(BaseModel):
    instruction: str = Field(..., min_length=3, max_length=2000)


def _app_out(a):
    a = {k: v for k, v in a.items() if k not in ("_id", "workspace_id")}
    a["versions"] = len(a.pop("history", []) or []) + 1
    return a


async def _gen_app(w, prompt):
    j = parse_json(await ai(w, APP_SYS, prompt)) or {}
    html = j.get("html") or ""
    if "<" not in html or len(html) < 200:
        raise HTTPException(502, "The AI did not return a working app. Try describing it differently.")
    return j.get("name") or "My app", j.get("description") or "", html


@router.post("/built-apps")
async def build_app(body: AppIn, w=Depends(U)):
    name, desc, html = await _gen_app(w, f"Build this app: {body.prompt}")
    a = {"id": uid(), "workspace_id": w["id"], "name": name[:60], "description": desc[:200], "prompt": body.prompt, "html": html, "history": [],
         "share_key": secrets.token_urlsafe(12), "created_at": now(), "updated_at": now()}
    await db.built_apps.insert_one(a.copy())
    await activity(w["id"], "app_builder", f"Built app: {a['name']}")
    return _app_out(a)


@router.get("/built-apps")
async def list_apps(w=Depends(U)):
    return [_app_out(a) | {"html": None} for a in await db.built_apps.find({"workspace_id": w["id"]}, {"_id": 0}).sort("updated_at", -1).to_list(100)]


async def _own_app(aid, w):
    a = await db.built_apps.find_one({"id": aid, "workspace_id": w["id"]}, {"_id": 0})
    if not a:
        raise HTTPException(404, "App not found")
    return a


@router.get("/built-apps/{aid}")
async def get_app(aid: str, w=Depends(U)):
    return _app_out(await _own_app(aid, w))


@router.post("/built-apps/{aid}/edit")
async def edit_app(aid: str, body: AppEditIn, w=Depends(U)):
    a = await _own_app(aid, w)
    name, desc, html = await _gen_app(w, f"Here is the current app:\n{a['html'][:60000]}\n\nApply this change and return the full updated app: {body.instruction}")
    hist = (a.get("history") or [])[-9:] + [{"html": a["html"], "instruction": body.instruction, "at": now()}]
    await db.built_apps.update_one({"id": aid}, {"$set": {"html": html, "description": desc[:200] or a["description"], "history": hist, "updated_at": now()}})
    return _app_out(await _own_app(aid, w))


@router.post("/built-apps/{aid}/undo")
async def undo_app(aid: str, w=Depends(U)):
    a = await _own_app(aid, w)
    if not a.get("history"):
        raise HTTPException(400, "Nothing to undo")
    prev = a["history"][-1]
    await db.built_apps.update_one({"id": aid}, {"$set": {"html": prev["html"], "history": a["history"][:-1], "updated_at": now()}})
    return _app_out(await _own_app(aid, w))


@router.delete("/built-apps/{aid}")
async def delete_app(aid: str, w=Depends(U)):
    await _own_app(aid, w)
    await db.built_apps.delete_one({"id": aid, "workspace_id": w["id"]})
    return {"ok": True}


@router.get("/built-apps/{aid}/view", response_class=HTMLResponse)
async def view_app(aid: str, k: str):
    """Public share link. Served in a sandboxed opaque origin so the app cannot read TEAMLO AI data."""
    a = await db.built_apps.find_one({"id": aid}, {"_id": 0, "html": 1, "share_key": 1})
    if not a or not secrets.compare_digest(a.get("share_key", ""), k):
        raise HTTPException(404, "App not found")
    return HTMLResponse(a["html"], headers={"Content-Security-Policy": "sandbox allow-scripts allow-forms allow-modals allow-popups; connect-src 'none'",
                                            "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"})


# ------------------------------------------------------------------ Knowledge Graph
KG_SYS = ("Extract a knowledge graph from the user's workspace data. Entities are people, organisations, projects, goals, places, products, topics, "
          "documents, skills or events that matter to the user. Reply ONLY with JSON: {\"entities\": [{\"name\": str, \"type\": str, \"summary\": str}], "
          "\"relations\": [{\"source\": str, \"relation\": str, \"target\": str}]}. Use only facts present in the data. Max 40 entities.")


def _nid(ws_id, name):
    return hashlib.sha1(f"{ws_id}:{name.strip().lower()}".encode()).hexdigest()[:16]


async def _upsert_graph(w, data, source):
    n_new = e_new = 0
    for e in (data.get("entities") or [])[:60]:
        name = str(e.get("name", "")).strip()[:80]
        if not name:
            continue
        r = await db.kg_nodes.update_one({"id": _nid(w["id"], name), "workspace_id": w["id"]},
                                         {"$set": {"name": name, "type": str(e.get("type", "topic"))[:30].lower(), "summary": str(e.get("summary", ""))[:400], "updated_at": now()},
                                          "$addToSet": {"sources": source}, "$setOnInsert": {"created_at": now()}}, upsert=True)
        n_new += 1 if r.upserted_id else 0
    for rel in (data.get("relations") or [])[:120]:
        s, t, lab = str(rel.get("source", "")).strip(), str(rel.get("target", "")).strip(), str(rel.get("relation", "related to")).strip()[:60]
        if not s or not t:
            continue
        for nm in (s, t):
            await db.kg_nodes.update_one({"id": _nid(w["id"], nm), "workspace_id": w["id"]}, {"$setOnInsert": {"name": nm[:80], "type": "topic", "summary": "", "sources": [source], "created_at": now(), "updated_at": now()}}, upsert=True)
        eid = hashlib.sha1(f"{_nid(w['id'], s)}|{lab.lower()}|{_nid(w['id'], t)}".encode()).hexdigest()[:16]
        r = await db.kg_edges.update_one({"id": eid, "workspace_id": w["id"]}, {"$set": {"source": _nid(w["id"], s), "target": _nid(w["id"], t), "relation": lab, "updated_at": now()},
                                                                             "$setOnInsert": {"created_at": now(), "origin": source}}, upsert=True)
        e_new += 1 if r.upserted_id else 0
    return n_new, e_new


@router.post("/kg/build")
async def kg_build(w=Depends(U)):
    q = {"workspace_id": w["id"]}
    parts = []
    for m in await db.memory.find(q, {"_id": 0}).sort("created_at", -1).to_list(60):
        parts.append(f"Memory: {m.get('content') or m.get('text') or ''}")
    for d in await db.documents.find(q, {"_id": 0, "title": 1, "summary": 1, "prompt": 1}).sort("created_at", -1).to_list(30):
        parts.append(f"Document: {d.get('title')} — {d.get('summary') or d.get('prompt') or ''}")
    for g in await db.goals.find(q, {"_id": 0, "title": 1, "milestones": 1}).to_list(20):
        parts.append(f"Goal: {g.get('title')} milestones: {', '.join(str(x.get('title', x)) for x in (g.get('milestones') or [])[:8])}")
    for c in await db.companies.find(q, {"_id": 0, "name": 1, "mission": 1}).to_list(10):
        parts.append(f"Company: {c.get('name')} — {c.get('mission', '')}")
    for p in await db.projects.find(q, {"_id": 0, "name": 1, "goal": 1, "description": 1}).to_list(30):
        parts.append(f"Project: {p.get('name')} — {p.get('goal') or p.get('description') or ''}")
    for t in await db.tasks.find(q, {"_id": 0, "title": 1}).sort("created_at", -1).to_list(40):
        parts.append(f"Task: {t.get('title')}")
    for m in await db.messages.find({**q, "role": "user"}, {"_id": 0, "content": 1}).sort("created_at", -1).to_list(40):
        parts.append(f"User said: {str(m.get('content', ''))[:300]}")
    text = "\n".join(x for x in parts if x.strip())[:24000]
    if len(text) < 30:
        raise HTTPException(400, "Not enough workspace data yet. Add memories, goals, projects or chat with agents first, or add facts manually.")
    data = parse_json(await ai(w, KG_SYS, text)) or {}
    n, e = await _upsert_graph(w, data, "workspace")
    await activity(w["id"], "knowledge", f"Knowledge graph updated: {n} new entities, {e} new relations")
    return {"new_entities": n, "new_relations": e, "sources_used": len(parts)}


class FactIn(BaseModel):
    text: str = Field(..., min_length=3, max_length=4000)


@router.post("/kg/facts")
async def kg_add_facts(body: FactIn, w=Depends(U)):
    data = parse_json(await ai(w, KG_SYS, body.text)) or {}
    n, e = await _upsert_graph(w, data, "manual")
    return {"new_entities": n, "new_relations": e}


@router.get("/kg")
async def kg_get(q: str = "", w=Depends(U)):
    f = {"workspace_id": w["id"]}
    if q:
        import re
        f["name"] = {"$regex": re.escape(q), "$options": "i"}
    nodes = await db.kg_nodes.find(f, {"_id": 0, "workspace_id": 0}).sort("updated_at", -1).to_list(300)
    deg = {}
    for e in await db.kg_edges.find({"workspace_id": w["id"]}, {"_id": 0, "source": 1, "target": 1}).to_list(3000):
        deg[e["source"]] = deg.get(e["source"], 0) + 1
        deg[e["target"]] = deg.get(e["target"], 0) + 1
    for n in nodes:
        n["connections"] = deg.get(n["id"], 0)
    nodes.sort(key=lambda n: -n["connections"])
    types = {}
    for n in nodes:
        types[n["type"]] = types.get(n["type"], 0) + 1
    return {"nodes": nodes, "types": types, "edge_count": await db.kg_edges.count_documents({"workspace_id": w["id"]})}


@router.get("/kg/nodes/{nid}")
async def kg_node(nid: str, w=Depends(U)):
    n = await db.kg_nodes.find_one({"id": nid, "workspace_id": w["id"]}, {"_id": 0, "workspace_id": 0})
    if not n:
        raise HTTPException(404, "Entity not found")
    edges = await db.kg_edges.find({"workspace_id": w["id"], "$or": [{"source": nid}, {"target": nid}]}, {"_id": 0}).to_list(200)
    ids = {e["source"] for e in edges} | {e["target"] for e in edges}
    names = {x["id"]: x for x in await db.kg_nodes.find({"workspace_id": w["id"], "id": {"$in": list(ids)}}, {"_id": 0, "id": 1, "name": 1, "type": 1}).to_list(400)}
    n["links"] = [{"edge_id": e["id"], "relation": e["relation"], "direction": "out" if e["source"] == nid else "in",
                   "other": names.get(e["target"] if e["source"] == nid else e["source"], {"id": "", "name": "?", "type": ""})} for e in edges]
    return n


@router.delete("/kg/nodes/{nid}")
async def kg_del_node(nid: str, w=Depends(U)):
    r = await db.kg_nodes.delete_one({"id": nid, "workspace_id": w["id"]})
    if not r.deleted_count:
        raise HTTPException(404, "Entity not found")
    await db.kg_edges.delete_many({"workspace_id": w["id"], "$or": [{"source": nid}, {"target": nid}]})
    return {"ok": True}


@router.delete("/kg/edges/{eid}")
async def kg_del_edge(eid: str, w=Depends(U)):
    await db.kg_edges.delete_one({"id": eid, "workspace_id": w["id"]})
    return {"ok": True}


class AskIn(BaseModel):
    question: str = Field(..., min_length=3, max_length=1000)


@router.post("/kg/ask")
async def kg_ask(body: AskIn, w=Depends(U)):
    nodes = {n["id"]: n for n in await db.kg_nodes.find({"workspace_id": w["id"]}, {"_id": 0, "id": 1, "name": 1, "type": 1, "summary": 1}).to_list(400)}
    if not nodes:
        raise HTTPException(400, "Your knowledge graph is empty. Build it first.")
    edges = await db.kg_edges.find({"workspace_id": w["id"]}, {"_id": 0}).to_list(1500)
    facts = [f"{nodes[e['source']]['name']} —{e['relation']}→ {nodes[e['target']]['name']}" for e in edges if e["source"] in nodes and e["target"] in nodes]
    ents = [f"{n['name']} ({n['type']}): {n['summary']}" for n in nodes.values()]
    ans = await ai(w, "Answer using ONLY the user's knowledge graph below. If the graph does not contain the answer, say so plainly.",
                   "Entities:\n" + "\n".join(ents)[:12000] + "\n\nRelations:\n" + "\n".join(facts)[:12000] + f"\n\nQuestion: {body.question}")
    return {"answer": ans, "entities_considered": len(nodes), "relations_considered": len(facts)}

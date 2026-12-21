"""Playwright browser sessions with logs, screenshots and approval checkpoints. Never bypasses CAPTCHAs or logins."""
import asyncio
import json
import re
import uuid

from starlette.concurrency import run_in_threadpool

import gateway
from engine import now, notify, parse_json, uid
from integrations_hub import browser_path
from storage import APP_NAME, put_object

db = None
RISKY = re.compile(r"\b(submit|buy|pay|purchase|order|book|send|confirm|checkout|delete|sign up|register|transfer)\b", re.I)


async def log(sid, kind, message, shot_id=None):
    await db.browser_sessions.update_one({"id": sid}, {"$push": {"steps": {"at": now(), "kind": kind, "message": message[:1500], "screenshot_file_id": shot_id}},
                                                      "$set": {"updated_at": now()}})


async def shot(ws_id, page):
    data = await page.screenshot(type="jpeg", quality=60)
    path = f"{APP_NAME}/browser/{ws_id}/{uuid.uuid4()}.jpg"
    res = await run_in_threadpool(put_object, path, data, "image/jpeg")
    rec = {"id": uid(), "workspace_id": ws_id, "storage_path": res["path"], "original_filename": "screenshot.jpg", "content_type": "image/jpeg",
           "size": len(data), "folder_id": None, "project_id": None, "is_deleted": False, "kind": "screenshot", "created_at": now()}
    await db.files.insert_one(rec.copy())
    return rec["id"]


async def stopped(sid):
    s = await db.browser_sessions.find_one({"id": sid}, {"_id": 0, "control": 1})
    return s.get("control") == "stop"


async def approve(ws, sid, summary):
    a = {"id": uid(), "workspace_id": ws["id"], "run_id": sid, "agent_name": "Browser agent", "tool": "browser.action", "args": {"summary": summary},
         "summary": summary, "status": "pending", "created_at": now(), "decided_at": None}
    await db.approvals.insert_one(a.copy())
    await db.browser_sessions.update_one({"id": sid}, {"$set": {"status": "waiting_approval", "pending_approval_id": a["id"]}})
    await notify(ws["id"], "approval", "Browser approval needed", summary, sid)
    for _ in range(600):
        await asyncio.sleep(1.5)
        d = await db.approvals.find_one({"id": a["id"]}, {"_id": 0, "status": 1})
        if d["status"] != "pending":
            await db.browser_sessions.update_one({"id": sid}, {"$set": {"status": "running", "pending_approval_id": None}})
            return d["status"] == "approved"
        if await stopped(sid):
            await db.approvals.update_one({"id": a["id"]}, {"$set": {"status": "cancelled"}})
            return False
    return False


async def run_session(ws, sid, max_steps=6) -> str:
    s = await db.browser_sessions.find_one({"id": sid}, {"_id": 0})
    exe = browser_path()
    if not exe:
        raise RuntimeError("Browser automation is unavailable: Chromium is not installed on this server")
    from playwright.async_api import async_playwright
    await db.browser_sessions.update_one({"id": sid}, {"$set": {"status": "running", "started_at": now()}})
    result = ""
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=exe, headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        try:
            page = await (await b.new_context(user_agent="TEAMLO-AI/1.0 browser agent", viewport={"width": 1280, "height": 900})).new_page()
            await page.goto(s["url"], wait_until="domcontentloaded", timeout=30000)
            await log(sid, "navigate", f"Opened {page.url}", await shot(ws["id"], page))
            for step in range(max_steps):
                if await stopped(sid):
                    raise asyncio.CancelledError()
                text = " ".join((await page.inner_text("body"))[:6000].split())
                if "captcha" in text.lower() or await page.query_selector("iframe[src*='captcha']"):
                    await log(sid, "blocked", "CAPTCHA detected. TEAMLO AI does not bypass CAPTCHAs; finish this step manually.")
                    result = "Stopped at a CAPTCHA. Content gathered so far:\n" + text[:2000]
                    break
                links = await page.eval_on_selector_all("a,button,input[type=submit]", "els => els.slice(0,60).map(e => (e.innerText||e.value||'').trim()).filter(Boolean)")
                inputs = await page.eval_on_selector_all("input:not([type=hidden]),textarea", "els => els.slice(0,20).map(e => e.name||e.placeholder||e.id||e.type)")
                sysmsg = ("You control a real headless browser for the user's goal. Reply ONLY JSON, one of: "
                          '{"action":"click","text":"visible text"} {"action":"fill","field":"name/placeholder","value":"..."} '
                          '{"action":"goto","url":"https://..."} {"action":"done","result":"markdown answer with the extracted information"}. '
                          "Never attempt logins, CAPTCHAs or paywalls. Prefer done as soon as the goal is answered.")
                reply = await gateway.complete(ws, sysmsg, f"GOAL: {s['goal']}\nURL: {page.url}\nTITLE: {await page.title()}\nCLICKABLE: {json.dumps(links)[:1500]}\nINPUTS: {json.dumps(inputs)}\nPAGE TEXT: {text[:4500]}")
                act = parse_json(reply) or {"action": "done", "result": reply}
                kind = act.get("action")
                if kind == "done":
                    result = str(act.get("result", ""))
                    await log(sid, "extract", "Extracted the answer from the page")
                    break
                desc = f"{kind} {act.get('text') or act.get('field') or act.get('url')}" + (f" = {act.get('value')}" if kind == "fill" else "")
                if kind == "click" and RISKY.search(str(act.get("text", ""))):
                    if not await approve(ws, sid, f"Browser wants to click '{act.get('text')}' on {page.url}"):
                        await log(sid, "approval", f"Rejected: {desc}")
                        result = "The user rejected the browser action. Nothing was submitted."
                        break
                try:
                    if kind == "click":
                        await page.get_by_text(str(act["text"]), exact=False).first.click(timeout=8000)
                    elif kind == "fill":
                        f = str(act["field"])
                        loc = page.locator(f"[name='{f}'],[placeholder='{f}'],#{re.sub(r'[^A-Za-z0-9_-]', '', f) or 'x'}").first
                        await loc.fill(str(act.get("value", "")), timeout=8000)
                    elif kind == "goto":
                        await page.goto(str(act["url"]), wait_until="domcontentloaded", timeout=30000)
                    await page.wait_for_timeout(1200)
                    await log(sid, kind, desc, await shot(ws["id"], page))
                except Exception as e:  # noqa: BLE001
                    await log(sid, "error", f"{desc} failed: {str(e)[:200]}")
            if not result:
                result = "Step limit reached. Last page text:\n" + " ".join((await page.inner_text("body"))[:2500].split())
        finally:
            await b.close()
    return result


async def execute(ws, sid):
    try:
        out = await run_session(ws, sid)
        await db.browser_sessions.update_one({"id": sid}, {"$set": {"status": "completed", "result": out, "completed_at": now()}})
        return out
    except asyncio.CancelledError:
        await db.browser_sessions.update_one({"id": sid}, {"$set": {"status": "stopped", "completed_at": now()}})
        return "Browser session stopped by the user."
    except Exception as e:  # noqa: BLE001
        await log(sid, "error", str(e)[:500])
        await db.browser_sessions.update_one({"id": sid}, {"$set": {"status": "failed", "error": str(e)[:500], "completed_at": now()}})
        raise

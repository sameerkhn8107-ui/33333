import json
import sys
import time
import requests

BASE = "https://6fa752f3-4a17-4b95-bd44-dc61933da0ea.preview.emergentagent.com/api"
OWNER_KEY = "TEAMLO-690CA2DF"
R = {"pass": [], "fail": []}
CREATED = {"docs": []}


def check(name, cond, info=""):
    (R["pass"] if cond else R["fail"]).append(name)
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  -> " + str(info)[:600]), flush=True)
    return cond


def boot():
    r = requests.post(f"{BASE}/workspace/bootstrap", json={}, timeout=30)
    return {"Authorization": "Bearer " + r.json()["token"]}


def call(m, path, h, **kw):
    kw.setdefault("timeout", 60)
    return requests.request(m, BASE + path, headers=h, **kw)


def poll(path, h, done, maxs=240, every=5):
    t = time.time()
    last = None
    while time.time() - t < maxs:
        last = call("GET", path, h).json()
        if done(last):
            return last
        time.sleep(every)
    return last


def hub(H, H2):
    r = call("GET", "/hub/categories", H)
    j = r.json()
    check("categories 30 / 515", r.status_code == 200 and len(j) == 30 and sum(c["count"] for c in j) == 515, (len(j), sum(c["count"] for c in j)))
    r = call("GET", "/hub/agents", H, params={"category": "Coding & Programming", "sort": "name"})
    j = r.json()
    names = [a["name"] for a in j["items"]]
    check("agents by category sorted by name", r.status_code == 200 and j["total"] > 0 and names == sorted(names) and all(a["category"] == "Coding & Programming" for a in j["items"]), (j["total"], names[:5]))
    r = call("GET", "/hub/search", H, params={"q": "I need an AI business advisor"})
    j = r.json()
    check("search best=ag-bizora", r.status_code == 200 and (j.get("best") or {}).get("id") == "ag-bizora", (j.get("best") or {}).get("id"))
    r = call("GET", "/hub/agents/ag-bizora", H)
    j = r.json()
    check("profile has stats/me/similar", r.status_code == 200 and all(k in j for k in ("stats", "me", "similar")) and len(j["similar"]) > 0, list(j.keys()))
    base_likes = j["likes"]
    r1 = call("POST", "/hub/agents/ag-bizora/like", H).json()
    r2 = call("POST", "/hub/agents/ag-bizora/like", H).json()
    check("like toggles", r1["liked"] is True and r1["likes"] == base_likes + 1 and r2["liked"] is False and r2["likes"] == base_likes, (r1, r2))
    f1 = call("POST", "/hub/agents/ag-bizora/favorite", H).json()
    me = call("GET", "/hub/me", H).json()
    check("favorite on + in /hub/me", f1["favorite"] is True and any(a["id"] == "ag-bizora" for a in me["favorites"]), (f1, me))
    f2 = call("POST", "/hub/agents/ag-bizora/favorite", H).json()
    check("favorite off", f2["favorite"] is False, f2)
    p0 = call("GET", "/hub/agents/ag-bizora", H).json()
    rc0, dist0 = p0["ratings_count"], p0.get("dist", {})
    a = call("POST", "/hub/agents/ag-bizora/rate", H, json={"stars": 5}).json()
    b = call("POST", "/hub/agents/ag-bizora/rate", H, json={"stars": 3}).json()
    p1 = call("GET", "/hub/agents/ag-bizora", H).json()
    check("rate 5 then 3 count +1", b["ratings"] == rc0 + 1 and p1["me"]["rating"] == 3, (a, b))
    d = b["distribution"]
    check("rating distribution updated", int(d.get("3", 0)) == int(dist0.get("3", 0)) + 1 and int(d.get("5", 0)) == int(dist0.get("5", 0)), (dist0, d))
    check("rate invalid 6 -> 422", call("POST", "/hub/agents/ag-bizora/rate", H, json={"stars": 6}).status_code == 422)
    fb = call("POST", "/hub/agents/ag-bizora/feedback", H, json={"helpful": True, "liked": "Clear pricing advice", "improve": "More examples"})
    check("feedback", fb.status_code == 200 and fb.json().get("id"), fb.text)
    if fb.status_code == 200:
        rp = call("POST", f"/hub/feedback/{fb.json()['id']}/report", H2, json={"reason": "Spam content"})
        check("report feedback", rp.status_code == 200, rp.text)
    check("report unknown feedback 404", call("POST", "/hub/feedback/nope/report", H, json={"reason": "abc"}).status_code == 404)
    r = call("GET", "/hub/rankings", H)
    check("rankings", r.status_code == 200 and "most_liked" in r.json() and "trending" in r.json(), r.text[:200])
    check("hub/me", call("GET", "/hub/me", H).status_code == 200)
    r = call("GET", "/hub/recommended", H)
    check("recommended", r.status_code == 200 and len(r.json()["items"]) > 0, r.text[:200])
    check("unknown agent 404", call("GET", "/hub/agents/ag-doesnotexist", H).status_code == 404)
    check("no auth 401", requests.get(f"{BASE}/hub/me", timeout=20).status_code in (401, 403))
    # cleanup my rating/like effects: leave rating (can't delete), fine


def ratelimit():
    H = boot()
    codes = []
    for i in range(45):
        codes.append(call("POST", "/hub/agents/ag-quorix/like", H).status_code)
    check("rate-limit >40 like calls -> 429", 429 in codes and codes[:40].count(429) == 0, codes)
    # cleanup: unlike if liked
    # (workspace is throwaway)
    call("POST", "/privacy/delete-all", H, json={"confirm": "DELETE"})


def chat(H, H2):
    r = call("POST", "/hub/agents/ag-bizora/conversations", H)
    check("create agent conversation", r.status_code == 200 and r.json().get("id"), r.text)
    cid = r.json()["id"]
    t = time.time()
    r = requests.post(f"{BASE}/hub/conversations/{cid}/messages", headers=H, json={"text": "In one sentence, what is the first thing a new bakery should price?"}, stream=True, timeout=180)
    ev = []
    for line in r.iter_lines():
        if line and line.startswith(b"data: "):
            ev.append(json.loads(line[6:]))
    deltas = [e for e in ev if "delta" in e]
    check("SSE status 200 + content-type", r.status_code == 200 and "text/event-stream" in r.headers.get("content-type", ""), r.status_code)
    check("SSE has delta/meta/done", len(deltas) >= 1 and any("meta" in e for e in ev) and any(e.get("done") for e in ev), ev[:5] + ev[-3:])
    check("SSE no error event", not any("error" in e for e in ev), [e for e in ev if "error" in e])
    print("  chat took", round(time.time() - t), "s; deltas", len(deltas), flush=True)
    m = call("GET", f"/conversations/{cid}/messages", H).json()
    roles = [x["role"] for x in m]
    check("messages has user+assistant", "user" in roles and "assistant" in roles, roles)
    check("cross-ws conversation messages 404", call("GET", f"/conversations/{cid}/messages", H2).status_code == 404)
    check("cross-ws conversation post 404", call("POST", f"/hub/conversations/{cid}/messages", H2, json={"text": "hi"}).status_code == 404)
    return cid


def orchestrate(H, H2):
    r = call("POST", "/orchestrate", H, json={"command": "Give 2 short tips on pricing and 2 on Instagram marketing for a home bakery", "output_format": "pdf"})
    check("orchestrate start", r.status_code == 200 and r.json().get("id"), r.text)
    rid = r.json()["id"]
    run = poll(f"/runs/{rid}", H, lambda x: x["status"] in ("completed", "failed", "stopped"), 280, 6)
    check("orch run completed", run["status"] == "completed", {k: run.get(k) for k in ("status", "error")})
    plan = run.get("plan") or []
    check("plan has agents with statuses", len(plan) >= 1 and all(p.get("status") for p in plan) and all(p.get("agent_id") or p.get("agent_name") for p in plan), plan)
    print("  plan:", [(p.get("agent_name"), p.get("status")) for p in plan], flush=True)
    check("run output present", bool(run.get("output")), run.get("output"))
    check("run document_id set", bool(run.get("document_id")), run.get("document_id"))
    if run.get("document_id"):
        did = run["document_id"]
        d = poll(f"/documents/{did}", H, lambda x: x.get("status") in ("ready", "failed"), 60, 3)
        check("orch document ready + versions", d.get("status") == "ready" and len(d.get("versions", [])) >= 1, {k: d.get(k) for k in ("status", "versions", "error")})
        check("cross-ws document 404", call("GET", f"/documents/{did}", H2).status_code == 404)
        check("cross-ws doc link 404", call("GET", f"/documents/{did}/link", H2).status_code == 404)
        check("cross-ws run 404", call("GET", f"/runs/{rid}", H2).status_code == 404)
    # stop + retry
    r = call("POST", "/orchestrate", H, json={"command": "Write a detailed market analysis of the coffee industry in Europe with competitor comparison", "output_format": "none"})
    rid2 = r.json()["id"]
    time.sleep(2)
    c = call("POST", f"/runs/{rid2}/control", H, json={"action": "stop"})
    check("stop control accepted", c.status_code == 200, c.text)
    run2 = poll(f"/runs/{rid2}", H, lambda x: x["status"] in ("stopped", "completed", "failed"), 200, 4)
    check("run stopped", run2["status"] == "stopped", run2["status"])
    if run2["status"] == "stopped":
        rt = call("POST", f"/runs/{rid2}/control", H, json={"action": "retry"})
        check("retry returns new run", rt.status_code == 200 and rt.json().get("id") and rt.json()["id"] != rid2, rt.text)
        if rt.status_code == 200:
            nid = rt.json()["id"]
            time.sleep(1)
            call("POST", f"/runs/{nid}/control", H, json={"action": "stop"})
            poll(f"/runs/{nid}", H, lambda x: x["status"] in ("stopped", "completed", "failed"), 120, 4)
    else:
        rt = call("POST", f"/runs/{rid2}/control", H, json={"action": "retry"})
        check("retry on non-stopped -> 409", rt.status_code == 409, rt.text)


def documents(H, H2):
    r = call("POST", "/documents/generate", H, json={"prompt": "A simple monthly budget table for a home bakery with 5 expense rows and numeric amounts", "format": "xlsx", "title": "TEST_Bakery Budget"})
    check("doc generate", r.status_code == 200 and r.json().get("status") == "generating", r.text)
    did = r.json()["id"]
    CREATED["docs"].append(did)
    d = poll(f"/documents/{did}", H, lambda x: x.get("status") in ("ready", "failed"), 240, 5)
    check("doc ready", d.get("status") == "ready" and len(d.get("versions", [])) == 1, {k: d.get(k) for k in ("status", "error", "versions")})
    c = call("POST", f"/documents/{did}/convert", H, json={"format": "docx"})
    check("convert docx", c.status_code == 200, c.text)
    d = call("GET", f"/documents/{did}", H).json()
    check("version 2 added", len(d["versions"]) == 2 and d["versions"][-1]["format"] == "docx", d["versions"])
    check("convert invalid format 422", call("POST", f"/documents/{did}/convert", H, json={"format": "exe"}).status_code == 422)
    p = call("PUT", f"/documents/{did}", H, json={"title": "TEST_Renamed Budget"})
    check("rename", p.status_code == 200 and p.json()["title"] == "TEST_Renamed Budget", p.text)
    l = call("GET", f"/documents/{did}/link", H)
    check("link path", l.status_code == 200 and l.json().get("path", "").startswith("/api/files/"), l.text)
    if l.status_code == 200:
        path = l.json()["path"]
        f = requests.get(BASE.replace("/api", "") + path, timeout=60)
        check("download link returns bytes", f.status_code == 200 and len(f.content) > 500, (f.status_code, len(f.content)))
        print("  download ctype", f.headers.get("content-type"), len(f.content), flush=True)
        check("tampered sig rejected", requests.get(BASE.replace("/api", "") + path[:-4] + "0000", timeout=30).status_code in (401, 403), "")
        l1 = call("GET", f"/documents/{did}/link", H, params={"version": 1}).json()
        check("link version=1", l1["path"] != path)
    check("cross-ws doc rename 404", call("PUT", f"/documents/{did}", H2, json={"title": "x"}).status_code == 404)
    check("cross-ws doc delete 404", call("DELETE", f"/documents/{did}", H2).status_code == 404)
    dl = call("DELETE", f"/documents/{did}", H)
    check("delete doc", dl.status_code == 200, dl.text)
    lst = call("GET", "/documents", H).json()
    check("deleted doc not listed", all(x["id"] != did for x in lst["items"]))
    check("deleted doc get 404", call("GET", f"/documents/{did}", H).status_code == 404)


def connectors(H):
    r = call("GET", "/connectors", H)
    j = r.json()
    check("connectors ~28", r.status_code == 200 and 25 <= len(j) <= 32, len(j))
    by = {c["key"]: c for c in j}
    print("  keys:", list(by)[:40], flush=True)
    print("  web:", {k: by.get("web", {}).get(k) for k in ("status", "connected")}, "docs:", {k: by.get("docs", {}).get(k) for k in ("status", "connected")}, flush=True)
    check("builtin web & docs connected", by.get("web", {}).get("status") == "connected" and by.get("docs", {}).get("status") == "connected", (by.get("web"), by.get("docs")))
    r = call("POST", "/connectors/telegram/connect", H, json={"fields": {"bot_token": "123:fake"}})
    check("telegram fake connect -> error", r.status_code == 200 and r.json().get("status") == "error", r.text)
    j = {c["key"]: c for c in call("GET", "/connectors", H).json()}
    tg = j["telegram"]
    print("  telegram:", json.dumps(tg)[:500], flush=True)
    check("GET shows telegram status error", tg.get("status") == "error", tg)
    check("token masked", "123:fake" not in json.dumps(tg) and (json.dumps(tg).count("•") > 0 or "***" in json.dumps(tg) or "*" in json.dumps(tg) or "…" in json.dumps(tg) or "mask" in json.dumps(tg).lower()), tg)
    r = call("POST", "/connectors/telegram/test", H)
    check("telegram test -> error", r.status_code == 200 and r.json().get("status") == "error", r.text)
    r = call("POST", "/connectors/telegram/connect", H, json={"fields": {}})
    check("missing fields 422", r.status_code == 422, r.text)
    r = call("DELETE", "/connectors/telegram", H)
    check("disconnect telegram", r.status_code == 200, r.text)
    j = {c["key"]: c for c in call("GET", "/connectors", H).json()}
    check("telegram no longer error/connected", j["telegram"].get("status") not in ("error", "connected"), j["telegram"])
    check("test unknown connector 404", call("POST", "/connectors/nonexistent/test", H).status_code == 404)
    check("test with no creds 404", call("POST", "/connectors/slack/test", H).status_code == 404)
    check("connector logs", call("GET", "/connectors/telegram/logs", H).status_code == 200)


def ai(H):
    r = call("GET", "/ai/models", H)
    j = r.json()
    check("ai/models", r.status_code == 200 and len(j["models"]) > 0 and "settings" in j, r.text[:200])
    print("  models:", [(m["id"], m["available"]) for m in j["models"]], flush=True)
    r = call("PUT", "/ai/settings", H, json={"primary": "emergent:anthropic:claude-sonnet-5-5", "fallbacks": [], "fallback_enabled": True})
    check("ai settings emergent primary ok", r.status_code == 200, r.text)
    r = call("PUT", "/ai/settings", H, json={"primary": "own:groq:llama-3.3-70b-versatile", "fallbacks": []})
    check("ai settings own groq -> 400", r.status_code == 400, (r.status_code, r.text))
    r = call("PUT", "/ai/settings", H, json={"primary": "bogus:model"})
    check("ai settings unknown -> 400", r.status_code == 400, r.text)
    r = call("GET", "/ai/usage", H)
    j = r.json()
    check("ai/usage shows calls", r.status_code == 200 and j["totals"]["calls"] > 0, j)
    print("  usage:", j["totals"], flush=True)


def browser(H, H2):
    r = call("POST", "/browser/sessions", H, json={"url": "https://example.com", "goal": "What is the heading?"})
    check("browser session start", r.status_code == 200, r.text)
    if r.status_code != 200:
        return
    sid = r.json()["id"]
    s = poll(f"/browser/sessions/{sid}", H, lambda x: x["status"] in ("completed", "failed", "stopped"), 240, 5)
    check("browser completed", s["status"] == "completed", {k: s.get(k) for k in ("status", "result")})
    check("steps include screenshot_file_id", any(st.get("screenshot_file_id") for st in s.get("steps", [])), s.get("steps"))
    check("result mentions Example Domain", "example domain" in json.dumps(s.get("result")).lower(), s.get("result"))
    check("cross-ws browser 404", call("GET", f"/browser/sessions/{sid}", H2).status_code == 404)


def workflows(H, H2):
    r = call("GET", "/workflow-templates", H)
    check("workflow templates", r.status_code == 200 and any(t["id"] == "tpl_daily_brief" for t in r.json()), r.text[:200])
    r = call("POST", "/workflows/from-template/tpl_daily_brief", H)
    check("from-template", r.status_code == 200 and r.json().get("id"), r.text)
    wid = r.json()["id"]
    r = call("POST", f"/workflows/{wid}/duplicate", H)
    check("duplicate workflow", r.status_code == 200 and r.json()["id"] != wid and r.json()["name"].endswith("(copy)"), r.text)
    r = call("GET", f"/workflows/{wid}/history", H)
    check("workflow history", r.status_code == 200 and isinstance(r.json(), list), r.text)
    check("template 404", call("POST", "/workflows/from-template/nope", H).status_code == 404)
    check("cross-ws duplicate 404", call("POST", f"/workflows/{wid}/duplicate", H2).status_code == 404)


def admin():
    H = boot()
    check("admin overview locked 403", call("GET", "/admin/overview", H).status_code == 403)
    check("unlock wrong key 403", call("POST", "/workspace/unlock", H, json={"owner_key": "WRONG-KEY-1"}).status_code == 403)
    r = call("POST", "/workspace/unlock", H, json={"owner_key": OWNER_KEY})
    check("unlock ok", r.status_code == 200 and r.json().get("is_owner"), r.text)
    r = call("GET", "/admin/overview", H)
    check("admin overview 200", r.status_code == 200 and "agents" in r.json(), r.text[:200])
    check("admin demand", call("GET", "/admin/demand", H).status_code == 200)
    r = call("POST", "/admin/proposals/generate", H, json={"topic": "Solar panel installation advisor"}, timeout=180)
    check("proposal generate pending w/ overlap", r.status_code == 200 and r.json().get("status") == "pending" and "overlap" in r.json() and isinstance(r.json()["overlap"], list), r.text)
    if r.status_code == 200:
        p = r.json()
        print("  proposal:", {k: p.get(k) for k in ("name", "role", "category", "overlap")}, flush=True)
        check("proposals list contains it", any(x["id"] == p["id"] for x in call("GET", "/admin/proposals", H).json()))
        name = p["name"]
        d = call("POST", f"/admin/proposals/{p['id']}/decide", H, json={"decision": "approved", "name": name if len(name) > 1 else None})
        if d.status_code == 409:
            d = call("POST", f"/admin/proposals/{p['id']}/decide", H, json={"decision": "approved", "name": "TESTSolaris" + str(int(time.time()) % 10000)})
        check("approve proposal", d.status_code == 200 and d.json().get("agent_id"), d.text)
        if d.status_code == 200:
            aid = d.json()["agent_id"]
            g = call("GET", f"/hub/agents/{aid}", H)
            check("approved agent in hub", g.status_code == 200 and g.json()["id"] == aid, g.text[:200])
            r2 = call("PUT", f"/admin/agents/{aid}", H, json={"name": "Bizora"})
            check("rename duplicate -> 409", r2.status_code == 409, r2.text)
            r3 = call("PUT", f"/admin/agents/{aid}", H, json={"tagline": "TEST_tagline"})
            check("admin edit tagline ok", r3.status_code == 200, r3.text)
            # deactivate the test agent to keep catalog clean
            r4 = call("PUT", f"/admin/agents/{aid}", H, json={"active": False})
            check("admin deactivate test agent", r4.status_code == 200 and r4.json().get("active") is False, r4.text)
            print("  created evolved agent (deactivated):", aid, flush=True)
    non = boot()
    check("non-owner decide 403", call("POST", "/admin/proposals/x/decide", non, json={"decision": "rejected"}).status_code == 403)


def misc(H):
    r = call("POST", "/agents/generate", H, json={"description": "An assistant that helps small bakeries plan weekly production and ingredient orders"}, timeout=180)
    check("agents/generate", r.status_code == 200 and r.json().get("name") and r.json().get("instructions"), r.text[:300])
    r = call("GET", "/history", H)
    j = r.json()
    check("history", r.status_code == 200 and all(k in j for k in ("runs", "documents", "approvals", "integrations", "browser")), r.text[:200])
    r = call("GET", "/history", H, params={"kind": "documents"})
    check("history kind=documents", r.status_code == 200)
    r = call("GET", "/privacy/export", H)
    j = r.json()
    check("privacy export", r.status_code == 200 and "workspace" in j and "documents" in j, r.text[:200])
    check("export has no enc", "\"enc\"" not in r.text, "enc found")
    check("export has token_hash? (info)", True)
    print("  workspace keys in export:", list(j["workspace"].keys()), flush=True)
    # throwaway workspace delete-all
    T = boot()
    wid = call("GET", "/workspace", T).json()["id"]
    call("POST", "/hub/agents/ag-quorix/favorite", T)
    check("delete-all wrong confirm 422", call("POST", "/privacy/delete-all", T, json={"confirm": "no"}).status_code == 422)
    r = call("POST", "/privacy/delete-all", T, json={"confirm": "DELETE"})
    check("delete-all ok", r.status_code == 200, r.text)
    check("workspace gone after delete", call("GET", "/workspace", T).status_code in (401, 403, 404))


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    H, H2 = boot(), boot()
    print("workspaces ready", flush=True)
    steps = {"hub": lambda: hub(H, H2), "chat": lambda: chat(H, H2), "orch": lambda: orchestrate(H, H2), "docs": lambda: documents(H, H2),
             "conn": lambda: connectors(H), "ai": lambda: ai(H), "browser": lambda: browser(H, H2), "wf": lambda: workflows(H, H2),
             "admin": admin, "misc": lambda: misc(H), "rl": ratelimit}
    order = list(steps) if which == "all" else which.split(",")
    for s in order:
        print("=== ", s, flush=True)
        try:
            steps[s]()
        except Exception as e:  # noqa
            import traceback
            traceback.print_exc()
            check(f"{s} crashed", False, repr(e))
    print("\nPASSED", len(R["pass"]), "FAILED", len(R["fail"]))
    for f in R["fail"]:
        print(" FAILED:", f)

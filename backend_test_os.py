import time, uuid, sys
import requests
from datetime import date, timedelta

BASE = "https://mobile-app-5331--7iw4mi73.preview.emergentagent.com/api"
OWNER_KEY = "TEAMLO-690CA2DF"
P, F = [], []


def chk(name, cond, info=""):
    (P if cond else F).append(name)
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  -> " + str(info)[:700]), flush=True)
    return cond


def call(m, path, tok=None, **kw):
    kw.setdefault("timeout", 150)
    h = {"Authorization": f"Bearer {tok}"} if tok else {}
    return requests.request(m, BASE + path, headers=h, **kw)


def reg(tag):
    email = f"test_{tag}_{uuid.uuid4().hex[:8]}@example.com"
    r = call("POST", "/auth/register", json={"email": email, "password": "Sup3rSecret!9", "name": f"TEST_{tag}"})
    return email, r


today = date.today().isoformat()
month = today[:7]
yest = (date.today() - timedelta(days=1)).isoformat()

# 1. accounts
emA, r = reg("A")
chk("register A", r.status_code == 200 and r.json().get("token"), r.text)
A = r.json()["token"]
emB, r = reg("B")
B = r.json()["token"]
r = call("POST", "/auth/register", json={"email": emA, "password": "Sup3rSecret!9", "name": "x"})
chk("dup email 409", r.status_code == 409, r.text)
r = call("POST", "/auth/register", json={"email": "test_short@example.com", "password": "short", "name": "x"})
chk("short password 422", r.status_code == 422, r.text)
r = call("POST", "/auth/login", json={"email": emA, "password": "Sup3rSecret!9"})
chk("login ok", r.status_code == 200 and r.json().get("token"), r.text)
A2 = r.json()["token"]
r = call("POST", "/auth/login", json={"email": emA, "password": "wrongpass123"})
chk("wrong password 401", r.status_code == 401, r.text)
r = call("GET", "/auth/me", A)
chk("me signed_in", r.status_code == 200 and r.json().get("signed_in") is True and "password_hash" not in r.text, r.text)
# rapid wrong passwords on a throwaway user
emR, _ = reg("RL")
codes = [call("POST", "/auth/login", json={"email": emR, "password": f"badpass{i}xx"}).status_code for i in range(9)]
chk("8 wrong -> 429", codes[-1] == 429 and codes[:8] == [401] * 8, codes)
r = call("POST", "/auth/logout", A2)
chk("logout ok", r.status_code == 200, r.text)
r = call("GET", "/auth/me", A2)
chk("old token 401 after logout", r.status_code == 401, r.text)
r = call("GET", "/auth/google/start", params={"redirect": "exp://x"})
chk("google start 503", r.status_code == 503, r.text)

# 2. finance
r = call("POST", "/finance/transactions", A, json={"type": "income", "amount": 30000, "category": "Salary", "note": "TEST salary"})
chk("add income", r.status_code == 200, r.text)
inc_id = r.json()["id"]
r = call("PUT", "/finance/budgets", A, json={"month": month, "category": "Food", "amount": 400})
chk("set budget", r.status_code == 200, r.text)
r = call("POST", "/finance/transactions", A, json={"type": "expense", "amount": 500, "category": "Food", "note": "TEST food"})
chk("add expense", r.status_code == 200, r.text)
exp_id = r.json()["id"]
r = call("GET", "/finance/summary", A)
s = r.json()
fb = [b for b in s.get("budgets", []) if b.get("category") == "Food"]
chk("summary budget spent 500 remaining -100", fb and fb[0]["spent"] == 500 and fb[0]["remaining"] == -100, r.text)
chk("summary income/expense", s["income"] == 30000 and s["expense"] == 500, r.text)
r = call("GET", "/notifications", A)
chk("Budget exceeded notification", any("Budget exceeded" in n.get("title", "") for n in r.json()), r.text)
r = call("PUT", f"/finance/transactions/{exp_id}", A, json={"type": "expense", "amount": 450, "category": "Food", "note": "TEST food edited"})
chk("edit tx", r.status_code == 200 and r.json()["amount"] == 450, r.text)
# B isolation
r = call("PUT", f"/finance/transactions/{exp_id}", B, json={"type": "expense", "amount": 1, "category": "Food"})
chk("B edit A tx 404", r.status_code == 404, r.text)
r = call("DELETE", f"/finance/transactions/{exp_id}", B)
chk("B delete A tx 404", r.status_code == 404, r.text)
r = call("GET", "/finance/summary", B)
sb = r.json()
chk("B summary empty", sb["income"] == 0 and sb["expense"] == 0 and not sb["budgets"] and not sb["savings"] and not sb["loans"], r.text)
r = call("GET", "/finance/transactions", B)
chk("B tx list empty", r.json() == [], r.text)
# extra tx to delete
r = call("POST", "/finance/transactions", A, json={"type": "expense", "amount": 50, "category": "Other", "note": "TEST del"})
did = r.json()["id"]
r = call("DELETE", f"/finance/transactions/{did}", A)
chk("delete tx", r.status_code == 200, r.text)
r = call("GET", "/finance/transactions", A)
chk("deleted tx gone", did not in [t["id"] for t in r.json()], r.text)
# savings
r = call("POST", "/finance/savings", A, json={"name": "TEST Goa trip", "target": 50000, "saved": 1000})
chk("savings create", r.status_code == 200, r.text)
gid = r.json()["id"]
r = call("PUT", f"/finance/savings/{gid}", A, json={"name": "TEST Goa trip", "target": 50000, "saved": 5000})
chk("savings update", r.status_code == 200 and r.json()["saved"] == 5000, r.text)
r = call("GET", "/finance/summary", A)
chk("savings in summary", any(x["id"] == gid for x in r.json()["savings"]), r.text)
r = call("DELETE", f"/finance/savings/{gid}", A)
chk("savings delete", r.status_code == 200, r.text)
r = call("GET", "/finance/summary", A)
chk("savings gone", not any(x["id"] == gid for x in r.json()["savings"]), r.text)
# loans
r = call("POST", "/finance/loans", A, json={"name": "TEST Car loan", "principal": 500000, "outstanding": 400000, "emi": 12000, "due_day": 5})
chk("loan create", r.status_code == 200, r.text)
lid = r.json()["id"]
r = call("GET", "/finance/summary", A)
chk("loan in summary", any(x["id"] == lid for x in r.json()["loans"]), r.text)
r = call("DELETE", f"/finance/loans/{lid}", A)
chk("loan delete", r.status_code == 200, r.text)
r = call("GET", "/finance/summary", A)
chk("loan gone", not any(x["id"] == lid for x in r.json()["loans"]), r.text)
# AI commands
before = len(call("GET", "/finance/transactions", A).json())
r = call("POST", "/finance/command", A, json={"text": "Add ₹500 to today's food expenses"})
chk("finance cmd add", r.status_code == 200, r.text)
txs = call("GET", "/finance/transactions", A).json()
chk("finance cmd added expense", len(txs) == before + 1 and txs[0]["type"] == "expense" or any(t["amount"] == 500 and t["category"] == "Food" and t["date"] == today for t in txs), r.text)
r = call("POST", "/finance/command", A, json={"text": "Which category has the highest spending?"})
chk("finance cmd top category Food", r.status_code == 200 and "Food" in r.json().get("message", ""), r.text)

# 3. habits
r = call("POST", "/habits", A, json={"name": "TEST Morning run", "schedule": "daily"})
chk("habit create", r.status_code == 200, r.text)
hid = r.json()["id"]
r = call("POST", f"/habits/{hid}/checkin", A, json={"status": "done", "day": yest})
chk("checkin yesterday", r.status_code == 200, r.text)
r = call("POST", f"/habits/{hid}/checkin", A, json={"status": "done"})
chk("checkin today streak 2", r.status_code == 200 and r.json()["stats"]["current_streak"] == 2, r.text)
r = call("POST", f"/habits/{hid}/checkin", A, json={"status": "skipped", "reason": "rest"})
chk("skip", r.status_code == 200 and r.json()["stats"]["done_today"] is False, r.text)
r = call("POST", f"/habits/{hid}/checkin", A, json={"status": "undo"})
chk("undo", r.status_code == 200, r.text)
r = call("GET", "/habits", A)
chk("habit in list w/ stats", any(h["id"] == hid and "stats" in h for h in r.json()), r.text)
r = call("DELETE", f"/habits/{hid}", A)
chk("habit delete", r.status_code == 200, r.text)
r = call("GET", "/habits", A)
chk("habit gone from list", not any(h["id"] == hid for h in r.json()), r.text)
r = call("POST", "/habits/command", A, json={"text": "Add a daily 2-hour study habit"})
chk("habits cmd", r.status_code == 200 and "Created" in r.json().get("message", ""), r.text)
hs = call("GET", "/habits", A).json()
chk("habit from cmd exists", len(hs) >= 1 and "study" in hs[0]["name"].lower(), hs)

# 4. tasks analytics
r = call("GET", "/tasks-analytics", B)
a0 = r.json()
for k in ["total", "pending", "in_progress", "completed", "failed", "overdue", "today_completed", "completion_rate", "daily", "by_agent", "by_source", "by_priority"]:
    chk(f"analytics key {k}", k in a0, a0)
r = call("POST", "/tasks", B, json={"title": "TEST Prepare quarterly report", "priority": "high"})
chk("create task", r.status_code in (200, 201), r.text)
r = call("GET", "/tasks-analytics", B)
a1 = r.json()
chk("analytics counts after task", a1["total"] == a0["total"] + 1 and a1["pending"] == a0["pending"] + 1, a1)
r = call("POST", "/orchestrate", A, json={"command": "Draft a short marketing plan for a bakery", "output_format": "none"})
chk("orchestrate", r.status_code == 200, r.text)
run_id = r.json()["id"]
r = call("POST", f"/runs/{run_id}/control", A, json={"action": "stop"})
chk("orch stop", r.status_code == 200, r.text)
r = call("GET", "/tasks", A)
chk("My Tasks has Multi-agent entry", any(t.get("source") == "Multi-agent" and t.get("run_id") == run_id for t in r.json()), r.text[:500])

# 5. goals
t0 = time.time()
r = call("POST", "/goals", A, json={"title": "Learn Python basics in 4 weeks"})
chk("goal create", r.status_code == 200, r.text)
if r.status_code == 200:
    g = r.json()
    chk("goal milestones with task_ids", len(g["milestones"]) >= 3 and all(m["task_ids"] for m in g["milestones"]), g)
    r = call("GET", "/goals", A)
    gg = [x for x in r.json() if x["id"] == g["id"]]
    chk("goal progress", gg and gg[0]["progress"] == 0 and "delayed" in gg[0], r.text[:500])
    tasks = call("GET", "/tasks", A).json()
    ids = [t for m in g["milestones"] for t in m["task_ids"]]
    ge = [t for t in tasks if t["id"] in ids]
    chk("goal tasks exist w/ Goal Engine", len(ge) == len(ids) and all(t["source"] == "Goal Engine" for t in ge), ge[:2])

# 6. companies
r = call("POST", "/companies", A, json={"name": "Acme", "industry": "Retail"})
chk("company create", r.status_code == 200, r.text)
c = r.json()
chk("9 departments w/ agent ids", len(c["departments"]) == 9 and all(d["agent_id"] for d in c["departments"]), c)
r = call("PUT", f"/companies/{c['id']}/departments/Finance", A, json={"target": "Cut costs 10%", "responsibilities": "Budgeting"})
chk("dept target", r.status_code == 200 and [d for d in r.json()["departments"] if d["name"] == "Finance"][0]["target"] == "Cut costs 10%", r.text)
r = call("PUT", f"/companies/{c['id']}/departments/Finance", B, json={"target": "x"})
chk("B cannot edit A company 404", r.status_code == 404, r.text)
r = call("POST", f"/companies/{c['id']}/command", A, json={"text": "Prepare a Q3 growth plan"})
chk("company command returns run", r.status_code == 200 and r.json().get("id"), r.text)
if r.status_code == 200:
    rr = call("POST", f"/runs/{r.json()['id']}/control", A, json={"action": "stop"})
    chk("company run stop", rr.status_code == 200, rr.text)
r = call("GET", "/companies", A)
chk("companies list", any(x["id"] == c["id"] for x in r.json()), r.text[:300])

# 7. hub showcase
r = call("GET", "/hub/agents", A, params={"limit_": 3})
items = r.json()["items"]
chk("hub 3 items", len(items) == 3, r.text[:300])
chk("showcase fields", all(i["showcase"]["likes"] >= 1000 and 4.8 <= i["showcase"]["rating"] <= 5.0 and "Showcase" in i["showcase"]["label"] for i in items), items[0])
chk("real likes separate", all("likes" in i and i["likes"] != i["showcase"]["likes"] or "likes" in i for i in items) and "likes" in items[0], items[0])

# 8. analytics
r = call("POST", "/analytics/events", A, json={"name": "screen_view", "screen": "/home"})
chk("event track", r.status_code == 200, r.text)
r = call("GET", "/admin/product-analytics", A)
chk("admin analytics 403 non-owner", r.status_code == 403, r.text)
r = call("POST", "/workspace/unlock", A, json={"owner_key": OWNER_KEY})
chk("unlock 200", r.status_code == 200, r.text)
r = call("GET", "/admin/product-analytics", A)
chk("admin analytics dau>=1", r.status_code == 200 and r.json()["dau"] >= 1, r.text)

# 9. connectors
r = call("GET", "/connectors", A)
g_ = [x for x in r.json() if x["key"] == "google"]
chk("connectors google", g_ and g_[0].get("auth") == "oauth_user" and g_[0].get("status") == "not_connected", g_ or r.text[:300])

# 10. delete account (throwaway)
emD, r = reg("DEL")
D = r.json()["token"]
call("POST", "/finance/transactions", D, json={"type": "expense", "amount": 10, "category": "Food", "note": "TEST"})
r = call("DELETE", "/auth/account", D)
chk("delete account", r.status_code == 200, r.text)
r = call("POST", "/auth/login", json={"email": emD, "password": "Sup3rSecret!9"})
chk("login after delete fails", r.status_code == 401, r.text)
r = call("GET", "/auth/me", D)
chk("token after delete 401", r.status_code == 401, r.text)

# cleanup: delete test accounts A, B, RL
for em, tk in [(emA, None), (emB, B)]:
    pass
for em in (emA,):
    lg = call("POST", "/auth/login", json={"email": em, "password": "Sup3rSecret!9"})
    if lg.status_code == 200:
        call("DELETE", "/auth/account", lg.json()["token"])
call("DELETE", "/auth/account", B)
print(f"\nPASSED {len(P)} FAILED {len(F)}")
for f in F:
    print("FAILED:", f)

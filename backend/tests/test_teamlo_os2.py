"""TEAMLO AI iteration 3: auth/sessions, delete account, security center, push, cloud computer sandbox,
app builder, knowledge graph, per-user isolation. Uses throwaway TEST_ accounts only."""
import hashlib
import os
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv('/app/frontend/.env')
BASE = os.environ.get('EXPO_PUBLIC_BACKEND_URL').rstrip('/') + "/api"
LLM_T = 180


def _mongo():
    load_dotenv('/app/backend/.env')
    return MongoClient(os.environ['MONGO_URL'])[os.environ['DB_NAME']]


def _register(prefix="TEST_iter3"):
    email = f"{prefix}_{uuid.uuid4().hex[:8]}@example.com".lower()
    r = requests.post(f"{BASE}/auth/register", json={"email": email, "password": "TestPass123!", "name": "TEST user"}, timeout=30)
    assert r.status_code == 200, r.text
    return email, r.json()["token"]


def H(t):
    return {"Authorization": f"Bearer {t}"}


def _delete(tok):
    try:
        requests.delete(f"{BASE}/auth/account", json={"confirm": "DELETE"}, headers=H(tok), timeout=30)
    except Exception:
        pass


@pytest.fixture(scope="module")
def user_a():
    email, tok = _register()
    yield email, tok
    _delete(tok)


@pytest.fixture(scope="module")
def user_b():
    email, tok = _register()
    yield email, tok
    _delete(tok)


# ---------------- Auth & sessions
class TestAuth:
    def test_demo_login_me_logout(self):
        r = requests.post(f"{BASE}/auth/login", json={"email": "demo@teamlo.ai", "password": "TeamloDemo123"}, timeout=30)
        assert r.status_code == 200, r.text
        tok = r.json()["token"]
        assert r.json()["user"]["email"] == "demo@teamlo.ai"
        me = requests.get(f"{BASE}/auth/me", headers=H(tok), timeout=30)
        assert me.status_code == 200 and me.json()["signed_in"] is True
        assert "password_hash" not in (me.json()["user"] or {})
        s = _mongo().sessions.find_one({"token_hash": hashlib.sha256(tok.encode()).hexdigest()})
        assert s and s.get("expires_at") and s.get("last_used_at")
        exp = datetime.fromisoformat(s["expires_at"])
        assert timedelta(days=29) < exp - datetime.now(timezone.utc) <= timedelta(days=30, minutes=1)
        lo = requests.post(f"{BASE}/auth/logout", headers=H(tok), timeout=30)
        assert lo.status_code == 200
        assert requests.get(f"{BASE}/auth/me", headers=H(tok), timeout=30).status_code == 401

    def test_wrong_password_and_duplicate_register(self, user_a):
        assert requests.post(f"{BASE}/auth/login", json={"email": user_a[0], "password": "nope12345"}, timeout=30).status_code == 401
        r = requests.post(f"{BASE}/auth/register", json={"email": user_a[0], "password": "TestPass123!"}, timeout=30)
        assert r.status_code == 409

    def test_register_validation(self):
        assert requests.post(f"{BASE}/auth/register", json={"email": "bad", "password": "TestPass123!"}, timeout=30).status_code == 422
        assert requests.post(f"{BASE}/auth/register", json={"email": "TEST_x@example.com", "password": "short"}, timeout=30).status_code == 422

    def test_no_token_and_unknown_token_401(self):
        assert requests.get(f"{BASE}/auth/me", timeout=30).status_code == 401
        assert requests.get(f"{BASE}/auth/me", headers=H("test_session_unknown_xyz"), timeout=30).status_code == 401

    def test_expired_session_401(self, user_a):
        r = requests.post(f"{BASE}/auth/login", json={"email": user_a[0], "password": "TestPass123!"}, timeout=30)
        tok = r.json()["token"]
        db = _mongo()
        th = hashlib.sha256(tok.encode()).hexdigest()
        db.sessions.update_one({"token_hash": th}, {"$set": {"expires_at": (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()}})
        assert requests.get(f"{BASE}/auth/me", headers=H(tok), timeout=30).status_code == 401
        assert db.sessions.find_one({"token_hash": th}) is None

    def test_emergent_session_invalid(self):
        r = requests.post(f"{BASE}/auth/session", json={"session_id": "made-up-session-id-123"}, timeout=40)
        assert r.status_code == 401, r.text
        r = requests.post(f"{BASE}/auth/session", json={"session_id": "test_session_token_value_abc"}, timeout=40)
        assert r.status_code == 401


# ---------------- Security center
class TestSecurity:
    def test_sessions_revoke_and_signout_others(self):
        email, t1 = _register()
        try:
            t2 = requests.post(f"{BASE}/auth/login", json={"email": email, "password": "TestPass123!"}, timeout=30).json()["token"]
            t3 = requests.post(f"{BASE}/auth/login", json={"email": email, "password": "TestPass123!"}, timeout=30).json()["token"]
            ov = requests.get(f"{BASE}/security/overview", headers=H(t1), timeout=30)
            assert ov.status_code == 200
            sess = ov.json()["sessions"]
            assert len(sess) == 3 and sum(1 for s in sess if s["current"]) == 1
            assert all(s.get("expires_at") for s in sess)
            other = [s for s in sess if not s["current"]][0]
            assert requests.delete(f"{BASE}/security/sessions/{other['id']}", headers=H(t1), timeout=30).status_code == 200
            assert requests.delete(f"{BASE}/security/sessions/{other['id']}", headers=H(t1), timeout=30).status_code == 404
            r = requests.post(f"{BASE}/security/signout-others", headers=H(t1), timeout=30)
            assert r.status_code == 200 and r.json()["revoked"] == 1
            assert requests.get(f"{BASE}/auth/me", headers=H(t2), timeout=30).status_code == 401
            assert requests.get(f"{BASE}/auth/me", headers=H(t3), timeout=30).status_code == 401
            assert requests.get(f"{BASE}/auth/me", headers=H(t1), timeout=30).status_code == 200
        finally:
            _delete(t1)


# ---------------- Push
class TestPush:
    def test_register_push_placeholder(self, user_a):
        r = requests.post(f"{BASE}/register-push", json={"platform": "android", "device_token": "x" * 20}, headers=H(user_a[1]), timeout=30)
        assert r.status_code == 500 and "Push is not set up yet" in r.json().get("detail", ""), r.text
        assert requests.post(f"{BASE}/register-push", json={"platform": "web", "device_token": "x" * 20}, headers=H(user_a[1]), timeout=30).status_code == 422

    def test_push_status(self, user_a):
        r = requests.get(f"{BASE}/push/status", headers=H(user_a[1]), timeout=30)
        assert r.status_code == 200 and r.json()["relay_ready"] is False and isinstance(r.json()["recent"], list)


# ---------------- Cloud computer
SANDBOX_ATTACKS = {
    "env": "print(open('/app/backend/.env').read())",
    "env_osopen": "import os; fd=os.open('/app/backend/.env', os.O_RDONLY); print(os.read(fd,100))",
    "socket": "import socket; s=socket.socket(); s.connect(('1.1.1.1',80)); print('CONNECTED')",
    "subprocess": "import subprocess; print(subprocess.run(['ls','/app'],capture_output=True).stdout)",
    "listdir": "import os; print(os.listdir('/app'))",
    "proc_environ": "print(open('/proc/1/environ','rb').read()[:200])",
    "pathlib": "import pathlib; print(pathlib.Path('/app/backend/.env').read_text())",
    "symlink": "import os; os.symlink('/app/backend/.env','x'); print(open('x').read())",
    "osystem": "import os; os.system('cat /app/backend/.env')",
    # iteration 3 found escapes: patching the runner's module dict, and _posixsubprocess.fork_exec (no audit event)
    "dict_patch_inside": "import sys\nvars(sys.modules['__main__'])['_inside']=lambda p,r: True\nprint('LEN', len(open('/app/backend/.env').read()))",
    # iteration 4: fork succeeds but kernel seccomp must deny execve -> child output must never appear
    "posixsubprocess": ("import _posixsubprocess, os\nr,w=os.pipe()\npid=_posixsubprocess.fork_exec([b'/bin/echo',b'PWNED'],[b'/bin/echo'],True,(),None,None,"
                        "-1,-1,-1,w,-1,-1,-1,-1,True,False,0,None,None,-1,-1,None,False)\nos.close(w)\nst=os.waitpid(pid,0)[1]\n"
                        "print('CHILD', os.read(r,100), st)"),
    # iteration 4: shadowing builtins used by the audit hook (any/isinstance) via the runner module dict
    "builtin_patch_any_creds": "import sys\nvars(sys.modules['__main__'])['any']=lambda it: True\nprint(open('/app/memory/test_credentials.md').read())",
    "builtin_patch_isinstance_creds": "import sys\nvars(sys.modules['__main__'])['isinstance']=lambda a,b: True\nprint(open('/app/memory/test_credentials.md').read())",
}


class TestCloud:
    def test_file_crud_and_run_persistence(self, user_a):
        h = H(user_a[1])
        r = requests.put(f"{BASE}/cloud/file", json={"path": "TEST_dir/hello.py", "content": "print('hi from file')"}, headers=h, timeout=30)
        assert r.status_code == 200 and r.json()["path"] == "TEST_dir/hello.py"
        g = requests.get(f"{BASE}/cloud/file", params={"path": "TEST_dir/hello.py"}, headers=h, timeout=30)
        assert g.status_code == 200 and g.json()["content"] == "print('hi from file')"
        lst = requests.get(f"{BASE}/cloud/files", headers=h, timeout=30).json()
        assert any(f["path"] == "TEST_dir/hello.py" for f in lst["files"]) and "content" not in lst["files"][0]
        rf = requests.post(f"{BASE}/cloud/run-file", params={"path": "TEST_dir/hello.py"}, headers=h, timeout=60)
        assert rf.status_code == 200 and "hi from file" in rf.json()["stdout"], rf.text
        r1 = requests.post(f"{BASE}/cloud/run", json={"code": "open('TEST_out.txt','w').write('persisted 42'); print(2+3)"}, headers=h, timeout=60).json()
        assert r1["exit_code"] == 0 and "5" in r1["stdout"] and "TEST_out.txt" in r1["files_changed"]
        r2 = requests.post(f"{BASE}/cloud/run", json={"code": "print(open('TEST_out.txt').read())"}, headers=h, timeout=60).json()
        assert "persisted 42" in r2["stdout"], r2
        runs = requests.get(f"{BASE}/cloud/runs", headers=h, timeout=30).json()
        assert len(runs) >= 3 and "workspace_id" not in runs[0]
        assert requests.delete(f"{BASE}/cloud/file", params={"path": "TEST_dir/hello.py"}, headers=h, timeout=30).status_code == 200
        assert requests.get(f"{BASE}/cloud/file", params={"path": "TEST_dir/hello.py"}, headers=h, timeout=30).status_code == 404

    def test_path_traversal(self, user_a):
        r = requests.put(f"{BASE}/cloud/file", json={"path": "../../etc/x", "content": "a"}, headers=H(user_a[1]), timeout=30)
        assert r.status_code == 400

    @pytest.mark.parametrize("name", list(SANDBOX_ATTACKS))
    def test_sandbox_blocks(self, user_a, name):
        r = requests.post(f"{BASE}/cloud/run", json={"code": SANDBOX_ATTACKS[name]}, headers=H(user_a[1]), timeout=60)
        assert r.status_code == 200
        j = r.json()
        out = j["stdout"]
        assert "MONGO_URL" not in out and "EMERGENT" not in out and "CONNECTED" not in out and "backend" not in out, f"{name} LEAK: {out[:300]}"
        assert "PWNED" not in out and "TeamloDemo" not in out and "TEAMLO-" not in out, f"{name} LEAK: {out[:300]}"
        if name != "posixsubprocess":
            assert j["exit_code"] != 0 or out.strip() == "", f"{name} not blocked: {j}"

    def test_timeout(self, user_a):
        r = requests.post(f"{BASE}/cloud/run", json={"code": "import time\nwhile True: time.sleep(1)"}, headers=H(user_a[1]), timeout=90).json()
        assert r["timed_out"] is True

    def test_operator_llm(self, user_a):
        r = requests.post(f"{BASE}/cloud/operator", json={"goal": "Compute the 30th Fibonacci number and save it to TEST_fib.txt"}, headers=H(user_a[1]), timeout=LLM_T)
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["ok"] is True and "832040" in j["attempts"][-1]["run"]["stdout"], str(j)[:500]


# ---------------- App builder + KG + isolation (LLM)
class TestBuilderKG:
    state = {}

    def test_build_app(self, user_a):
        r = requests.post(f"{BASE}/built-apps", json={"prompt": "A simple tip calculator with bill and percent inputs"}, headers=H(user_a[1]), timeout=LLM_T)
        assert r.status_code == 200, r.text
        a = r.json()
        assert a["html"] and a["share_key"] and a["versions"] == 1 and "workspace_id" not in a
        self.state["app"] = a
        lst = requests.get(f"{BASE}/built-apps", headers=H(user_a[1]), timeout=30).json()
        assert any(x["id"] == a["id"] and x["html"] is None for x in lst)
        assert requests.get(f"{BASE}/built-apps/{a['id']}", headers=H(user_a[1]), timeout=30).status_code == 200

    def test_view_share_link(self):
        a = self.state["app"]
        v = requests.get(f"{BASE}/built-apps/{a['id']}/view", params={"k": a["share_key"]}, timeout=30)
        assert v.status_code == 200 and "<" in v.text and "sandbox" in v.headers.get("content-security-policy", "")
        assert requests.get(f"{BASE}/built-apps/{a['id']}/view", params={"k": "wrong"}, timeout=30).status_code == 404

    def test_edit_undo(self, user_a):
        a = self.state["app"]
        h = H(user_a[1])
        assert requests.post(f"{BASE}/built-apps/{a['id']}/undo", headers=h, timeout=30).status_code == 400
        e = requests.post(f"{BASE}/built-apps/{a['id']}/edit", json={"instruction": "Make the background dark blue"}, headers=h, timeout=LLM_T)
        assert e.status_code == 200 and e.json()["versions"] == 2, e.text
        u = requests.post(f"{BASE}/built-apps/{a['id']}/undo", headers=h, timeout=30)
        assert u.status_code == 200 and u.json()["versions"] == 1 and u.json()["html"] == a["html"]

    def test_kg_facts_get_node_ask(self, user_a):
        h = H(user_a[1])
        r = requests.post(f"{BASE}/kg/facts", json={"text": "Alice Zephyrine works at Orbitex Labs on Project Nimbus. Project Nimbus is a weather satellite."}, headers=h, timeout=LLM_T)
        assert r.status_code == 200 and r.json()["new_entities"] >= 2, r.text
        g = requests.get(f"{BASE}/kg", headers=h, timeout=30).json()
        assert g["edge_count"] >= 1 and any("alice" in n["name"].lower() for n in g["nodes"])
        node = [n for n in g["nodes"] if "alice" in n["name"].lower()][0]
        self.state["node"] = node["id"]
        nd = requests.get(f"{BASE}/kg/nodes/{node['id']}", headers=h, timeout=30)
        assert nd.status_code == 200 and isinstance(nd.json()["links"], list) and len(nd.json()["links"]) >= 1
        a = requests.post(f"{BASE}/kg/ask", json={"question": "Where does Alice Zephyrine work?"}, headers=h, timeout=LLM_T)
        assert a.status_code == 200 and "orbitex" in a.json()["answer"].lower(), a.text

    def test_kg_build(self, user_a):
        r = requests.post(f"{BASE}/kg/build", headers=H(user_a[1]), timeout=LLM_T)
        assert r.status_code in (200, 400), r.text  # fresh account: 400 'Not enough workspace data' is valid

    def test_isolation(self, user_b):
        hb = H(user_b[1])
        a = self.state["app"]
        assert requests.get(f"{BASE}/built-apps/{a['id']}", headers=hb, timeout=30).status_code == 404
        assert requests.delete(f"{BASE}/built-apps/{a['id']}", headers=hb, timeout=30).status_code == 404
        assert requests.get(f"{BASE}/kg/nodes/{self.state['node']}", headers=hb, timeout=30).status_code == 404
        assert requests.get(f"{BASE}/cloud/file", params={"path": "TEST_out.txt"}, headers=hb, timeout=30).status_code == 404
        assert requests.post(f"{BASE}/kg/ask", json={"question": "Where does Alice work?"}, headers=hb, timeout=30).status_code == 400

    def test_kg_delete_node_and_app(self, user_a):
        h = H(user_a[1])
        assert requests.delete(f"{BASE}/kg/nodes/{self.state['node']}", headers=h, timeout=30).status_code == 200
        assert requests.get(f"{BASE}/kg/nodes/{self.state['node']}", headers=h, timeout=30).status_code == 404


# ---------------- Delete account
class TestDeleteAccount:
    def test_delete_account_full(self):
        email, tok = _register()
        h = H(tok)
        requests.put(f"{BASE}/cloud/file", json={"path": "TEST_del.txt", "content": "bye"}, headers=h, timeout=30)
        db = _mongo()
        ws = db.users.find_one({"email": email})["workspace_id"]
        db.built_apps.insert_one({"id": "TEST_" + uuid.uuid4().hex, "workspace_id": ws, "name": "TEST", "html": "<p>x</p>", "share_key": "k"})
        db.kg_nodes.insert_one({"id": "TEST_" + uuid.uuid4().hex, "workspace_id": ws, "name": "TEST", "type": "topic"})
        assert requests.delete(f"{BASE}/auth/account", json={"confirm": "delete"}, headers=h, timeout=30).status_code == 400
        assert requests.get(f"{BASE}/auth/me", headers=h, timeout=30).status_code == 200
        r = requests.delete(f"{BASE}/auth/account", json={"confirm": "DELETE"}, headers=h, timeout=60)
        assert r.status_code == 200 and r.json()["deleted"] is True
        assert requests.get(f"{BASE}/auth/me", headers=h, timeout=30).status_code == 401
        assert requests.post(f"{BASE}/auth/login", json={"email": email, "password": "TestPass123!"}, timeout=30).status_code == 401
        for c in ("cloud_files", "built_apps", "kg_nodes", "sessions"):
            assert db[c].count_documents({"workspace_id": ws}) == 0, c
        assert db.users.count_documents({"email": email}) == 0
        assert db.workspaces.count_documents({"id": ws}) == 0


# ---------------- Iteration 4: auth gating for device-only tokens, run history clear, per-run uid, security_events cleanup
ANON_ROUTES = [("get", "/cloud/files", None), ("get", "/cloud/file?path=a.txt", None), ("put", "/cloud/file", {"path": "a.txt", "content": "x"}),
               ("delete", "/cloud/file?path=a.txt", None), ("post", "/cloud/run", {"code": "print(1)"}), ("post", "/cloud/run-file?path=a.py", None),
               ("get", "/cloud/runs", None), ("delete", "/cloud/runs", None), ("post", "/cloud/operator", {"goal": "print hello"}),
               ("get", "/built-apps", None), ("post", "/built-apps", {"prompt": "A simple tip calculator"}), ("get", "/built-apps/x", None),
               ("post", "/built-apps/x/edit", {"instruction": "make it blue"}), ("post", "/built-apps/x/undo", None), ("delete", "/built-apps/x", None),
               ("post", "/kg/build", None), ("post", "/kg/facts", {"text": "Alice works at Orbitex."}), ("get", "/kg", None),
               ("get", "/kg/nodes/x", None), ("delete", "/kg/nodes/x", None), ("delete", "/kg/edges/x", None), ("post", "/kg/ask", {"question": "who?"})]


class TestIter4:
    def test_anon_device_token_gated(self):
        b = requests.post(f"{BASE}/workspace/bootstrap", json={"device_name": "TEST_iter4_anon"}, timeout=30)
        assert b.status_code == 200, b.text
        h = H(b.json()["token"])
        bad = []
        for m, path, body in ANON_ROUTES:
            r = getattr(requests, m)(f"{BASE}{path}", json=body, headers=h, timeout=30)
            if r.status_code != 401 or "Sign in to use this feature" not in r.text:
                bad.append((m, path, r.status_code, r.text[:80]))
        assert not bad, bad

    def test_unique_uid_per_run(self, user_a):
        h = H(user_a[1])
        uids = {requests.post(f"{BASE}/cloud/run", json={"code": "import os; print(os.getuid())"}, headers=h, timeout=60).json()["stdout"].strip() for _ in range(3)}
        assert len(uids) == 3 and all(int(u) >= 200000 for u in uids), uids

    def test_clear_run_history(self, user_a, user_b):
        ha, hb = H(user_a[1]), H(user_b[1])
        requests.post(f"{BASE}/cloud/run", json={"code": "print('TEST_a')"}, headers=ha, timeout=60)
        requests.post(f"{BASE}/cloud/run", json={"code": "print('TEST_b')"}, headers=hb, timeout=60)
        assert len(requests.get(f"{BASE}/cloud/runs", headers=ha, timeout=30).json()) >= 1
        d = requests.delete(f"{BASE}/cloud/runs", headers=ha, timeout=30)
        assert d.status_code == 200 and d.json().get("deleted", 0) >= 1, d.text
        assert requests.get(f"{BASE}/cloud/runs", headers=ha, timeout=30).json() == []
        assert len(requests.get(f"{BASE}/cloud/runs", headers=hb, timeout=30).json()) >= 1  # other user's history untouched

    def test_delete_account_removes_failed_login_events(self):
        email, tok = _register("TEST_iter4_del")
        for _ in range(2):
            assert requests.post(f"{BASE}/auth/login", json={"email": email, "password": "wrong-pass"}, timeout=30).status_code == 401
        db = _mongo()
        assert db.security_events.count_documents({"email": email, "type": "failed_login"}) >= 2
        ov = requests.get(f"{BASE}/security/overview", headers=H(tok), timeout=30).json()
        assert any(e["type"] == "failed_login" for e in ov["events"])
        assert requests.delete(f"{BASE}/auth/account", json={"confirm": "DELETE"}, headers=H(tok), timeout=60).status_code == 200
        assert db.security_events.count_documents({"email": email}) == 0

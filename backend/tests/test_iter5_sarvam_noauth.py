"""Iteration 5: no-sign-in device workspace + Sarvam AI for all AI responses + latency checks."""
import io
import json
import time

import pytest
import requests
from PIL import Image, ImageDraw, ImageFont

import os
from dotenv import load_dotenv

load_dotenv('/app/frontend/.env')


def resolve_base_url():
    return os.environ['EXPO_PUBLIC_BACKEND_URL']


BASE = resolve_base_url().rstrip("/") + "/api"
LLM_T = 180
LAT = {}


def H(t):
    return {"Authorization": f"Bearer {t}"}


def _boot(name="TEST_iter5"):
    r = requests.post(f"{BASE}/workspace/bootstrap", json={"device_name": name}, timeout=30)
    assert r.status_code == 200, r.text
    j = r.json()
    assert isinstance(j["token"], str) and len(j["token"]) > 20 and j["workspace_id"]
    return j["token"]


@pytest.fixture(scope="module")
def tok():
    t = _boot()
    yield t
    requests.delete(f"{BASE}/auth/account", json={"confirm": "DELETE"}, headers=H(t), timeout=60)


def _sse(url, body, h):
    t0, first, deltas, events = time.time(), None, [], []
    with requests.post(url, json=body, headers=h, stream=True, timeout=LLM_T) as r:
        assert r.status_code == 200, r.text
        for line in r.iter_lines(decode_unicode=True):
            if not line or not line.startswith("data: "):
                continue
            ev = json.loads(line[6:])
            events.append(ev)
            if "delta" in ev:
                first = first or time.time() - t0
                deltas.append(ev["delta"])
    return "".join(deltas), events, first, len(deltas)


# Workspace identity (no sign-in)
class TestWorkspace:
    def test_bootstrap_and_workspace(self, tok):
        r = requests.get(f"{BASE}/workspace", headers=H(tok), timeout=30)
        assert r.status_code == 200 and r.json()["id"] and "token_hash" not in r.json()

    def test_no_token_401(self):
        assert requests.get(f"{BASE}/workspace", timeout=30).status_code == 401
        assert requests.get(f"{BASE}/workspace", headers=H("bogus"), timeout=30).status_code == 401

    def test_meta_model_label(self, tok):
        r = requests.get(f"{BASE}/meta", headers=H(tok), timeout=30)
        assert r.status_code == 200
        assert "sarvam" in str(r.json().get("model", "")).lower(), f"meta.model={r.json().get('model')} (Settings shows this)"


# Model catalog
class TestModels:
    def test_ai_models_sarvam_available(self, tok):
        r = requests.get(f"{BASE}/ai/models", headers=H(tok), timeout=30)
        assert r.status_code == 200
        data = r.json()
        models = data if isinstance(data, list) else data.get("models", [])
        sv = [m for m in models if m["id"].startswith("sarvam:")]
        assert len(sv) == 2 and all(m["available"] for m in sv)


# Latency of non-AI endpoints
class TestLatency:
    @pytest.mark.parametrize("path", ["/dashboard", "/hub/categories", "/hub/agents", "/hub/rankings", "/hub/recommended", "/hub/me", "/workspace", "/meta", "/ai/models", "/documents", "/kg", "/built-apps", "/cloud/files"])
    def test_latency(self, tok, path):
        best = 99.0
        for _ in range(3):
            t0 = time.time()
            r = requests.get(f"{BASE}{path}", headers=H(tok), timeout=30)
            best = min(best, time.time() - t0)
            assert r.status_code == 200, f"{path} {r.status_code} {r.text[:200]}"
        print(f"LATENCY {path}: {best:.3f}s")
        assert best < 1.5, f"{path} slow: {best:.2f}s"


# Sarvam-powered AI flows
class TestSarvamAI:
    def test_home_chat_stream(self, tok):
        c = requests.post(f"{BASE}/conversations", json={"title": "TEST_iter5 chat"}, headers=H(tok), timeout=30)
        assert c.status_code == 200, c.text
        text, events, first, n = _sse(f"{BASE}/conversations/{c.json()['id']}/messages", {"text": "Reply with exactly: hello teamlo"}, H(tok))
        print(f"HOME CHAT first token {first}s, {n} deltas, text={text[:80]!r}")
        assert text and "hello" in text.lower(), events[-3:]
        assert n >= 1 and events[-1].get("done")

    def test_hub_agent_chat(self, tok):
        aid = requests.get(f"{BASE}/hub/agents", headers=H(tok), timeout=30).json()
        aid = (aid if isinstance(aid, list) else aid.get("agents") or aid.get("items"))[0]["id"]
        c = requests.post(f"{BASE}/hub/agents/{aid}/conversations", headers=H(tok), timeout=30)
        assert c.status_code == 200, c.text
        text, events, first, n = _sse(f"{BASE}/hub/conversations/{c.json()['id']}/messages", {"text": "In one sentence, what can you help me with?"}, H(tok))
        print(f"HUB CHAT first token {first}s, {n} deltas")
        assert text, events[-3:]
        assert any("meta" in e and e["meta"]["model"].startswith("sarvam:") for e in events)

    def test_hub_agent_chat_image(self, tok):
        img = Image.new("RGB", (600, 200), "white")
        d = ImageDraw.Draw(img)
        try:
            f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 60)
        except OSError:
            f = ImageFont.load_default()
        d.text((30, 60), "ZEBRA 4217", fill="black", font=f)
        buf = io.BytesIO()
        img.save(buf, "JPEG")
        up = requests.post(f"{BASE}/files/upload", files={"file": ("TEST_iter5.jpg", buf.getvalue(), "image/jpeg")}, headers=H(tok), timeout=60)
        assert up.status_code == 200, up.text
        fid = up.json()["id"]
        aid = requests.get(f"{BASE}/hub/agents", headers=H(tok), timeout=30).json()
        aid = (aid if isinstance(aid, list) else aid.get("agents") or aid.get("items"))[0]["id"]
        c = requests.post(f"{BASE}/hub/agents/{aid}/conversations", headers=H(tok), timeout=30).json()
        text, events, _, _ = _sse(f"{BASE}/hub/conversations/{c['id']}/messages", {"text": "What text is written in the attached image? Reply with only the text.", "file_ids": [fid]}, H(tok))
        print(f"VISION reply: {text[:120]!r} events_tail={events[-2:]}")
        assert "ZEBRA" in text.upper() and "4217" in text
        assert any("meta" in e and e["meta"]["model"] == "sarvam:sarvam:gemma4" for e in events)

    def test_built_app(self, tok):
        t0 = time.time()
        r = requests.post(f"{BASE}/built-apps", json={"prompt": "TEST_iter5 simple counter app with + and - buttons"}, headers=H(tok), timeout=LLM_T)
        print(f"BUILD APP {time.time() - t0:.1f}s")
        assert r.status_code == 200, r.text[:300]
        a = r.json()
        assert a["id"] and "<" in (a.get("html") or json.dumps(a))
        v = requests.get(f"{BASE}/built-apps/{a['id']}/view", params={"k": a.get("share_key", "")}, timeout=30)
        assert v.status_code == 200 and "<" in v.text

    def test_cloud_operator(self, tok):
        r = requests.post(f"{BASE}/cloud/operator", json={"goal": "Compute 17*23 with Python and save the result to TEST_iter5.txt"}, headers=H(tok), timeout=LLM_T)
        assert r.status_code == 200, r.text[:300]
        print("OPERATOR", json.dumps(r.json())[:400])
        f = requests.get(f"{BASE}/cloud/file", params={"path": "TEST_iter5.txt"}, headers=H(tok), timeout=30)
        assert f.status_code == 200 and "391" in f.text

    def test_kg_facts_ask(self, tok):
        r = requests.post(f"{BASE}/kg/facts", json={"text": "Ravi Quintor is the CTO of Lumora Systems. Lumora Systems builds drones in Pune."}, headers=H(tok), timeout=LLM_T)
        assert r.status_code == 200, r.text[:300]
        g = requests.get(f"{BASE}/kg", headers=H(tok), timeout=30).json()
        assert len(g.get("nodes", [])) >= 2
        a = requests.post(f"{BASE}/kg/ask", json={"question": "Who is the CTO of Lumora Systems?"}, headers=H(tok), timeout=LLM_T)
        assert a.status_code == 200 and "ravi" in json.dumps(a.json()).lower()

    def test_orchestrate(self, tok):
        r = requests.post(f"{BASE}/orchestrate", json={"command": "List 3 short tips for remote team productivity", "output_format": "none"}, headers=H(tok), timeout=LLM_T)
        assert r.status_code == 200, r.text[:300]
        rid = r.json().get("id") or r.json().get("run_id") or r.json().get("run", {}).get("id")
        st = {}
        for _ in range(40):
            st = requests.get(f"{BASE}/runs/{rid}", headers=H(tok), timeout=30).json()
            s = st.get("status") or st.get("run", {}).get("status")
            if s in ("completed", "failed", "error", "waiting_approval", "awaiting_approval"):
                break
            time.sleep(3)
        print("ORCH status", s, json.dumps(st)[:300])
        assert s == "completed", s

    def test_document_generate(self, tok):
        r = requests.post(f"{BASE}/documents/generate", json={"prompt": "A one-page TEST_iter5 meeting agenda", "format": "md", "title": "TEST_iter5 agenda"}, headers=H(tok), timeout=LLM_T)
        assert r.status_code == 200, r.text[:300]
        assert r.json().get("id")

    def test_usage_all_sarvam(self, tok):
        u = requests.get(f"{BASE}/ai/usage", headers=H(tok), timeout=30).json()
        ids = [b["_id"] for b in u["by_model"]]
        print("USAGE", u["by_model"])
        assert ids and all(i.startswith("sarvam:") for i in ids), ids


# Integrations / push
class TestIntegrations:
    def test_google_connect_start(self, tok):
        origin = resolve_base_url().rstrip("/")
        r = requests.get(f"{BASE}/auth/google/start", params={"mode": "connect", "redirect": f"{origin}/apps", "ws_token": tok}, timeout=30)
        assert r.status_code == 200, r.text
        assert r.json()["url"].startswith("https://accounts.google.com/")

    def test_register_push(self, tok):
        r = requests.post(f"{BASE}/register-push", json={"platform": "android", "device_token": "t" * 20}, headers=H(tok), timeout=30)
        assert r.status_code in (200, 500), r.text


# Account deletion (throwaway device workspace)
class TestDelete:
    def test_delete_account(self):
        t = _boot("TEST_iter5_del")
        requests.put(f"{BASE}/cloud/file", json={"path": "TEST_x.txt", "content": "x"}, headers=H(t), timeout=30)
        assert requests.delete(f"{BASE}/auth/account", json={"confirm": "delete"}, headers=H(t), timeout=30).status_code == 400
        r = requests.delete(f"{BASE}/auth/account", json={"confirm": "DELETE"}, headers=H(t), timeout=60)
        assert r.status_code == 200, r.text
        assert requests.get(f"{BASE}/workspace", headers=H(t), timeout=30).status_code == 401

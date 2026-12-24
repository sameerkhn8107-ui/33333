"""Universal connector marketplace: catalog, real connection tests, and agent tools.

auth types: builtin (works now), api_key (user supplies credentials, stored encrypted in the vault),
oauth_owner (the app owner's OAuth connection through the owner connection), partner (needs partner approval).
A connector is 'connected' only after a real API call with its credentials succeeded.
"""
import base64
import shutil
import urllib.robotparser
from urllib.parse import urlparse

import httpx

import connectors as owner_conn
import vault

F = lambda name, label, secret=True: {"name": name, "label": label, "secret": secret}  # noqa: E731

CATALOG = [
    # AI & research
    {"key": "web", "name": "Built-in Web Search", "category": "AI and Research", "icon": "search", "auth": "builtin", "desc": "Live web search with cited sources through the TEAMLO AI cloud key."},
    {"key": "browser", "name": "Browser Automation", "category": "AI and Research", "icon": "globe", "auth": "builtin", "desc": "Playwright headless browser: open, read, click, fill and screenshot pages."},
    {"key": "docs", "name": "Document Generator", "category": "AI and Research", "icon": "file-text", "auth": "builtin", "desc": "PDF, DOCX, XLSX, PPTX, CSV, TXT, MD, PNG, JPG and ZIP generation."},
    {"key": "tavily", "name": "Tavily Search", "category": "AI and Research", "icon": "search", "auth": "api_key", "fields": [F("api_key", "Tavily API key")], "docs": "https://app.tavily.com", "desc": "Research-grade web search API."},
    {"key": "openrouter", "name": "OpenRouter", "category": "AI and Research", "icon": "cpu", "auth": "api_key", "fields": [F("api_key", "OpenRouter API key")], "docs": "https://openrouter.ai/keys", "desc": "Hundreds of models with your own key."},
    {"key": "groq", "name": "Groq", "category": "AI and Research", "icon": "zap", "auth": "api_key", "fields": [F("api_key", "Groq API key")], "docs": "https://console.groq.com/keys", "desc": "Ultra-fast open models with your own key."},
    {"key": "openai", "name": "OpenAI (own key)", "category": "AI and Research", "icon": "cpu", "auth": "api_key", "fields": [F("api_key", "OpenAI API key")], "docs": "https://platform.openai.com/api-keys", "desc": "Use your own OpenAI account."},
    {"key": "anthropic", "name": "Anthropic (own key)", "category": "AI and Research", "icon": "cpu", "auth": "api_key", "fields": [F("api_key", "Anthropic API key")], "docs": "https://console.anthropic.com", "desc": "Use your own Claude account."},
    {"key": "gemini", "name": "Google Gemini (own key)", "category": "AI and Research", "icon": "cpu", "auth": "api_key", "fields": [F("api_key", "Gemini API key")], "docs": "https://aistudio.google.com/apikey", "desc": "Use your own Gemini account."},
    {"key": "sarvam", "name": "Sarvam AI", "category": "AI and Research", "icon": "globe", "auth": "api_key", "fields": [F("api_key", "Sarvam API subscription key")], "docs": "https://dashboard.sarvam.ai", "desc": "Indian-language translation."},
    # communication
    {"key": "google", "name": "My Google account", "category": "Office and Productivity", "icon": "user-check", "auth": "oauth_user", "desc": "Connect your own Google account: Gmail, Sheets, Docs, Drive and Calendar. Only you can use it."},
    {"key": "gmail", "name": "Gmail", "category": "Communication", "icon": "mail", "auth": "oauth_owner", "desc": "Read, draft and send (with approval) through the owner's Google account."},
    {"key": "whatsapp", "name": "WhatsApp Cloud API", "category": "Communication", "icon": "message-circle", "auth": "api_key", "fields": [F("token", "Permanent access token"), F("phone_number_id", "Phone number ID", False)], "docs": "https://developers.facebook.com/docs/whatsapp/cloud-api", "desc": "Send business messages. Requires a Meta Business account and approved templates for first contact."},
    {"key": "telegram", "name": "Telegram Bot", "category": "Communication", "icon": "send", "auth": "api_key", "fields": [F("bot_token", "Bot token from @BotFather")], "docs": "https://core.telegram.org/bots", "desc": "Send messages from your bot."},
    {"key": "slack", "name": "Slack", "category": "Communication", "icon": "slack", "auth": "api_key", "fields": [F("bot_token", "Bot User OAuth token (xoxb-)")], "docs": "https://api.slack.com/apps", "desc": "Post messages to channels."},
    {"key": "zoom", "name": "Zoom", "category": "Communication", "icon": "video", "auth": "api_key", "fields": [F("account_id", "Account ID", False), F("client_id", "Client ID", False), F("client_secret", "Client secret")], "docs": "https://marketplace.zoom.us", "desc": "Create meetings (Server-to-Server OAuth app)."},
    {"key": "intercom", "name": "Intercom", "category": "Communication", "icon": "message-square", "auth": "api_key", "fields": [F("token", "Access token")], "docs": "https://developers.intercom.com", "desc": "Read customer conversations."},
    # office
    {"key": "googledocs", "name": "Google Docs", "category": "Office and Productivity", "icon": "file-text", "auth": "oauth_owner", "desc": "Owner OAuth connection required."},
    {"key": "googlesheets", "name": "Google Sheets", "category": "Office and Productivity", "icon": "grid", "auth": "oauth_owner", "desc": "Owner OAuth connection required."},
    {"key": "googlecalendar", "name": "Google Calendar", "category": "Office and Productivity", "icon": "calendar", "auth": "oauth_owner", "desc": "Read and create events (with approval)."},
    {"key": "googledrive", "name": "Google Drive", "category": "Office and Productivity", "icon": "hard-drive", "auth": "oauth_owner", "desc": "Owner OAuth connection required."},
    {"key": "notion", "name": "Notion", "category": "Office and Productivity", "icon": "book-open", "auth": "oauth_owner", "desc": "Search, read and write shared pages."},
    {"key": "flipkart_affiliate", "name": "Flipkart Affiliate", "category": "Shopping", "icon": "shopping-bag", "auth": "partner", "fields": [F("affiliate_id", "Affiliate tracking ID", False), F("token", "Affiliate token")], "docs": "https://affiliate.flipkart.com", "desc": "Product search. Requires an approved Flipkart Affiliate account."},
    # travel / maps / dev / automation / db
    {"key": "amadeus", "name": "Amadeus Travel", "category": "Food and Travel", "icon": "navigation", "auth": "api_key", "fields": [F("client_id", "API key", False), F("client_secret", "API secret")], "docs": "https://developers.amadeus.com", "desc": "Flight offers search (test environment). Bookings always need approval."},
    {"key": "google_maps", "name": "Google Maps Platform", "category": "Maps and Location", "icon": "map-pin", "auth": "api_key", "fields": [F("api_key", "Maps API key")], "docs": "https://console.cloud.google.com/google/maps-apis", "desc": "Geocoding and place search."},
    {"key": "github", "name": "GitHub", "category": "Coding and Development", "icon": "github", "auth": "api_key", "fields": [F("token", "Personal access token")], "docs": "https://github.com/settings/tokens", "desc": "Repos, files, issues (creating issues needs approval)."},
    {"key": "make", "name": "Make", "category": "Automation", "icon": "repeat", "auth": "api_key", "fields": [F("zone", "Zone (e.g. eu1, us1)", False), F("token", "API token")], "docs": "https://www.make.com/en/api-documentation", "desc": "List and run scenarios."},
    {"key": "supabase", "name": "Supabase", "category": "Database", "icon": "database", "auth": "api_key", "fields": [F("url", "Project URL", False), F("key", "Service or anon key")], "docs": "https://supabase.com/dashboard", "desc": "Read rows from your tables."},
]
BY_KEY = {c["key"]: c for c in CATALOG}
OWNER_ENV = {"googledocs": "GDOCS_CONNECTION_ID", "googlesheets": "GSHEETS_CONNECTION_ID", "googledrive": "GDRIVE_CONNECTION_ID"}


def browser_path():
    return shutil.which("chromium") or shutil.which("chromium-browser") or ("/root/bin/chromium" if shutil.os.path.exists("/root/bin/chromium") else None)


async def _get(url, **kw):
    async with httpx.AsyncClient(timeout=25) as c:
        r = await c.get(url, **kw)
    if r.status_code >= 400:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
    return r.json() if r.content else {}


async def _post(url, **kw):
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.post(url, **kw)
    if r.status_code >= 400:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
    return r.json() if r.content else {}


async def _zoom_token(f):
    basic = base64.b64encode(f"{f['client_id']}:{f['client_secret']}".encode()).decode()
    return (await _post(f"https://zoom.us/oauth/token?grant_type=account_credentials&account_id={f['account_id']}", headers={"Authorization": f"Basic {basic}"}))["access_token"]


async def _amadeus_token(f):
    return (await _post("https://test.api.amadeus.com/v1/security/oauth2/token",
                        data={"grant_type": "client_credentials", "client_id": f["client_id"], "client_secret": f["client_secret"]}))["access_token"]


async def test(key: str, f: dict) -> str:
    """Real API call. Returns an account label or raises."""
    B = lambda t: {"Authorization": f"Bearer {t}"}  # noqa: E731
    if key == "tavily":
        await _post("https://api.tavily.com/search", headers=B(f["api_key"]), json={"query": "TEAMLO connection test", "max_results": 1})
        return "Tavily API"
    if key == "openrouter":
        d = await _get("https://openrouter.ai/api/v1/key", headers=B(f["api_key"]))
        return (d.get("data") or {}).get("label") or "OpenRouter key"
    if key == "groq":
        d = await _get("https://api.groq.com/openai/v1/models", headers=B(f["api_key"]))
        return f"{len(d.get('data', []))} models"
    if key == "openai":
        d = await _get("https://api.openai.com/v1/models", headers=B(f["api_key"]))
        return f"{len(d.get('data', []))} models"
    if key == "anthropic":
        d = await _get("https://api.anthropic.com/v1/models", headers={"x-api-key": f["api_key"], "anthropic-version": "2023-06-01"})
        return f"{len(d.get('data', []))} models"
    if key == "gemini":
        d = await _get("https://generativelanguage.googleapis.com/v1beta/models", params={"key": f["api_key"]})
        return f"{len(d.get('models', []))} models"
    if key == "sarvam":
        await _post("https://api.sarvam.ai/translate", headers={"api-subscription-key": f["api_key"]},
                    json={"input": "Hello", "source_language_code": "en-IN", "target_language_code": "hi-IN"})
        return "Sarvam AI"
    if key == "telegram":
        d = await _get(f"https://api.telegram.org/bot{f['bot_token']}/getMe")
        return "@" + d["result"]["username"]
    if key == "slack":
        d = await _post("https://slack.com/api/auth.test", headers=B(f["bot_token"]))
        if not d.get("ok"):
            raise RuntimeError(d.get("error", "auth failed"))
        return f"{d.get('team')} / {d.get('user')}"
    if key == "whatsapp":
        d = await _get(f"https://graph.facebook.com/v21.0/{f['phone_number_id']}", headers=B(f["token"]))
        return d.get("display_phone_number") or "WhatsApp number"
    if key == "zoom":
        t = await _zoom_token(f)
        return (await _get("https://api.zoom.us/v2/users/me", headers=B(t))).get("email", "Zoom account")
    if key == "intercom":
        return (await _get("https://api.intercom.io/me", headers={**B(f["token"]), "Accept": "application/json"})).get("email", "Intercom")
    if key == "flipkart_affiliate":
        await _get(f"https://affiliate-api.flipkart.net/affiliate/api/{f['affiliate_id']}.json", headers={"Fk-Affiliate-Id": f["affiliate_id"], "Fk-Affiliate-Token": f["token"]})
        return f["affiliate_id"]
    if key == "amadeus":
        await _amadeus_token(f)
        return "Amadeus test environment"
    if key == "google_maps":
        d = await _get("https://maps.googleapis.com/maps/api/geocode/json", params={"address": "London", "key": f["api_key"]})
        if d.get("status") != "OK":
            raise RuntimeError(d.get("error_message") or d.get("status"))
        return "Maps API key"
    if key == "github":
        return (await _get("https://api.github.com/user", headers=B(f["token"]))).get("login", "GitHub")
    if key == "make":
        d = await _get(f"https://{f['zone']}.make.com/api/v2/users/me", headers={"Authorization": f"Token {f['token']}"})
        return (d.get("authUser") or {}).get("email", "Make")
    if key == "supabase":
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.get(f["url"].rstrip("/") + "/rest/v1/", headers={"apikey": f["key"], "Authorization": f"Bearer {f['key']}"})
        if r.status_code >= 400:
            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:150]}")
        return urlparse(f["url"]).hostname or "Supabase"
    raise RuntimeError("This connector has no API-key test")


async def status_list(ws, owner_available: set) -> list:
    creds = await vault.listing(ws["id"])
    out = []
    for c in CATALOG:
        item = {k: v for k, v in c.items()}
        item["fields"] = c.get("fields", [])
        if c["auth"] == "builtin":
            ok = c["key"] != "browser" or bool(browser_path())
            item.update(status="connected" if ok else "unavailable", account="Built in" if ok else None,
                        note=None if ok else "Chromium is not installed on this server.")
        elif c["auth"] == "oauth_owner":
            env_ok = owner_conn.connection_id(c["key"]) or (OWNER_ENV.get(c["key"]) and shutil.os.environ.get(OWNER_ENV[c["key"]]))
            if c["key"] in owner_available:
                item.update(status="connected", account="Owner account")
            elif env_ok and not ws.get("is_owner"):
                item.update(status="locked", account=None, note="Owner account is connected. Unlock admin access in Settings to let agents use it.")
            elif env_ok:
                item.update(status="configured", account=None, note="Connection exists; it is verified the first time an agent uses it.")
            else:
                item.update(status="not_connected", account=None, note="Needs the app owner to connect this Google/Notion account through the owner connection.")
        else:
            cr = creds.get(c["key"])
            if cr:
                item.update(status=cr.get("status", "untested"), account=cr.get("account"), masked=cr.get("masked"),
                            last_error=cr.get("last_error"), last_test_at=cr.get("last_test_at"))
            else:
                item.update(status="requires_partner" if c["auth"] == "partner" else "not_connected", account=None)
        out.append(item)
    return out


# ------------------------------------------------------------------ agent tools
TOOLS2 = {
    "web.search": {"integration": "web", "kind": "read", "sensitive": False, "desc": "Live web search with sources. args: {query}"},
    "web.read": {"integration": "web", "kind": "read", "sensitive": False, "desc": "Read a public webpage's text (respects robots.txt). args: {url}"},
    "browser.run": {"integration": "browser", "kind": "read", "sensitive": False, "desc": "Open a page in a real headless browser and extract its content. args: {url, goal}"},
    "docs.create": {"integration": "docs", "kind": "write", "sensitive": False, "desc": "Create a downloadable document. args: {title, format: pdf|docx|xlsx|pptx|csv|txt|md, content_markdown}"},
    "tavily.search": {"integration": "tavily", "kind": "read", "sensitive": False, "desc": "Tavily web search. args: {query, max_results?}"},
    "sarvam.translate": {"integration": "sarvam", "kind": "read", "sensitive": False, "desc": "Translate Indian languages. args: {text, source: en-IN, target: hi-IN}"},
    "telegram.send": {"integration": "telegram", "kind": "send", "sensitive": True, "desc": "Send a Telegram message (approval). args: {chat_id, text}"},
    "slack.post": {"integration": "slack", "kind": "send", "sensitive": True, "desc": "Post to a Slack channel (approval). args: {channel, text}"},
    "whatsapp.send": {"integration": "whatsapp", "kind": "send", "sensitive": True, "desc": "Send a WhatsApp text (approval). args: {to: E.164 number, text}"},
    "zoom.create_meeting": {"integration": "zoom", "kind": "send", "sensitive": True, "desc": "Create a Zoom meeting (approval). args: {topic, start_time: ISO, duration: minutes}"},
    "intercom.conversations": {"integration": "intercom", "kind": "read", "sensitive": False, "desc": "List recent Intercom conversations. args: {}"},
    "github.repos": {"integration": "github", "kind": "read", "sensitive": False, "desc": "List your GitHub repos. args: {}"},
    "github.read_file": {"integration": "github", "kind": "read", "sensitive": False, "desc": "Read a file. args: {repo: owner/name, path}"},
    "github.issues": {"integration": "github", "kind": "read", "sensitive": False, "desc": "List open issues. args: {repo}"},
    "github.create_issue": {"integration": "github", "kind": "write", "sensitive": True, "desc": "Create an issue (approval). args: {repo, title, body}"},
    "maps.geocode": {"integration": "google_maps", "kind": "read", "sensitive": False, "desc": "Geocode an address. args: {address}"},
    "maps.places": {"integration": "google_maps", "kind": "read", "sensitive": False, "desc": "Search places. args: {query}"},
    "amadeus.flights": {"integration": "amadeus", "kind": "read", "sensitive": False, "desc": "Search flight offers. args: {origin: IATA, destination: IATA, date: YYYY-MM-DD, adults?: int}"},
    "flipkart.search": {"integration": "flipkart_affiliate", "kind": "read", "sensitive": False, "desc": "Search Flipkart products. args: {query}"},
    "make.scenarios": {"integration": "make", "kind": "read", "sensitive": False, "desc": "List Make scenarios. args: {team_id}"},
    "supabase.select": {"integration": "supabase", "kind": "read", "sensitive": False, "desc": "Read rows. args: {table, limit?}"},
}
from gtools_spec import GTOOLS  # noqa: E402
TOOLS2.update({k: {"integration": "google", "kind": v[0], "sensitive": v[1], "desc": v[2]} for k, v in GTOOLS.items()})


async def web_read(url: str) -> dict:
    from bs4 import BeautifulSoup
    p = urlparse(url)
    if p.scheme not in ("http", "https"):
        raise RuntimeError("Only http(s) URLs are allowed")
    rp = urllib.robotparser.RobotFileParser()
    try:
        async with httpx.AsyncClient(timeout=10, follow_redirects=True) as c:
            rr = await c.get(f"{p.scheme}://{p.netloc}/robots.txt")
        rp.parse(rr.text.splitlines() if rr.status_code == 200 else [])
        if not rp.can_fetch("TEAMLO-AI", url):
            raise RuntimeError("robots.txt disallows automated access to this page")
    except httpx.HTTPError:
        pass
    async with httpx.AsyncClient(timeout=25, follow_redirects=True, headers={"User-Agent": "TEAMLO-AI/1.0 (+research agent)"}) as c:
        r = await c.get(url)
    if r.status_code >= 400:
        raise RuntimeError(f"HTTP {r.status_code}")
    soup = BeautifulSoup(r.text, "html.parser")
    for t in soup(["script", "style", "noscript"]):
        t.decompose()
    text = " ".join(soup.get_text(" ").split())
    if "captcha" in text.lower()[:3000]:
        raise RuntimeError("The page shows a CAPTCHA; TEAMLO AI does not bypass it")
    return {"url": str(r.url), "title": soup.title.string.strip() if soup.title and soup.title.string else "", "text": text[:7000]}


async def run_tool(ws_id: str, name: str, a: dict):
    spec = TOOLS2[name]
    f = await vault.get(ws_id, spec["integration"]) or {}
    B = lambda t: {"Authorization": f"Bearer {t}"}  # noqa: E731
    if name == "web.read":
        return await web_read(a["url"])
    if name == "tavily.search":
        d = await _post("https://api.tavily.com/search", headers=B(f["api_key"]), json={"query": a["query"], "max_results": min(int(a.get("max_results", 5)), 10)})
        return [{"title": x.get("title"), "url": x.get("url"), "content": (x.get("content") or "")[:500]} for x in d.get("results", [])]
    if name == "sarvam.translate":
        d = await _post("https://api.sarvam.ai/translate", headers={"api-subscription-key": f["api_key"]},
                        json={"input": a["text"], "source_language_code": a.get("source", "en-IN"), "target_language_code": a.get("target", "hi-IN")})
        return {"translated": d.get("translated_text")}
    if name == "telegram.send":
        d = await _post(f"https://api.telegram.org/bot{f['bot_token']}/sendMessage", json={"chat_id": a["chat_id"], "text": a["text"][:4000]})
        return {"message_id": d["result"]["message_id"], "status": "sent"}
    if name == "slack.post":
        d = await _post("https://slack.com/api/chat.postMessage", headers=B(f["bot_token"]), json={"channel": a["channel"], "text": a["text"]})
        if not d.get("ok"):
            raise RuntimeError(d.get("error"))
        return {"ts": d.get("ts"), "status": "posted"}
    if name == "whatsapp.send":
        d = await _post(f"https://graph.facebook.com/v21.0/{f['phone_number_id']}/messages", headers=B(f["token"]),
                        json={"messaging_product": "whatsapp", "to": a["to"], "type": "text", "text": {"body": a["text"]}})
        return {"id": (d.get("messages") or [{}])[0].get("id"), "status": "sent"}
    if name == "zoom.create_meeting":
        t = await _zoom_token(f)
        d = await _post("https://api.zoom.us/v2/users/me/meetings", headers=B(t), json={"topic": a["topic"], "type": 2, "start_time": a["start_time"], "duration": int(a.get("duration", 30))})
        return {"id": d.get("id"), "join_url": d.get("join_url")}
    if name == "intercom.conversations":
        d = await _get("https://api.intercom.io/conversations", headers={**B(f["token"]), "Accept": "application/json"}, params={"per_page": 10})
        return [{"id": c.get("id"), "title": c.get("title"), "state": c.get("state")} for c in d.get("conversations", [])]
    if name == "github.repos":
        d = await _get("https://api.github.com/user/repos", headers=B(f["token"]), params={"per_page": 30, "sort": "updated"})
        return [{"full_name": r["full_name"], "private": r["private"], "description": r.get("description")} for r in d]
    if name == "github.read_file":
        d = await _get(f"https://api.github.com/repos/{a['repo']}/contents/{a['path']}", headers=B(f["token"]))
        return {"path": d.get("path"), "content": base64.b64decode(d.get("content", "")).decode("utf-8", "ignore")[:7000]}
    if name == "github.issues":
        d = await _get(f"https://api.github.com/repos/{a['repo']}/issues", headers=B(f["token"]), params={"state": "open", "per_page": 20})
        return [{"number": i["number"], "title": i["title"]} for i in d]
    if name == "github.create_issue":
        d = await _post(f"https://api.github.com/repos/{a['repo']}/issues", headers=B(f["token"]), json={"title": a["title"], "body": a.get("body", "")})
        return {"number": d.get("number"), "url": d.get("html_url")}
    if name == "maps.geocode":
        d = await _get("https://maps.googleapis.com/maps/api/geocode/json", params={"address": a["address"], "key": f["api_key"]})
        return [{"address": r["formatted_address"], "location": r["geometry"]["location"]} for r in d.get("results", [])[:3]]
    if name == "maps.places":
        d = await _get("https://maps.googleapis.com/maps/api/place/textsearch/json", params={"query": a["query"], "key": f["api_key"]})
        return [{"name": r.get("name"), "address": r.get("formatted_address"), "rating": r.get("rating")} for r in d.get("results", [])[:8]]
    if name == "amadeus.flights":
        t = await _amadeus_token(f)
        d = await _get("https://test.api.amadeus.com/v2/shopping/flight-offers", headers=B(t), params={
            "originLocationCode": a["origin"], "destinationLocationCode": a["destination"], "departureDate": a["date"], "adults": int(a.get("adults", 1)), "max": 5})
        return [{"price": o["price"]["total"] + " " + o["price"]["currency"], "segments": [f"{s['departure']['iataCode']}→{s['arrival']['iataCode']} {s['departure']['at']}" for it in o["itineraries"] for s in it["segments"]]} for o in d.get("data", [])]
    if name == "flipkart.search":
        d = await _get("https://affiliate-api.flipkart.net/affiliate/1.0/search.json", params={"query": a["query"], "resultCount": 5},
                       headers={"Fk-Affiliate-Id": f["affiliate_id"], "Fk-Affiliate-Token": f["token"]})
        return [{"title": p["productBaseInfoV1"]["title"], "price": p["productBaseInfoV1"].get("flipkartSellingPrice"), "url": p["productBaseInfoV1"].get("productUrl")} for p in d.get("products", [])]
    if name == "make.scenarios":
        d = await _get(f"https://{f['zone']}.make.com/api/v2/scenarios", headers={"Authorization": f"Token {f['token']}"}, params={"teamId": a.get("team_id")})
        return [{"id": s["id"], "name": s["name"], "active": s.get("isActive")} for s in d.get("scenarios", [])]
    if name == "supabase.select":
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.get(f["url"].rstrip("/") + f"/rest/v1/{a['table']}", params={"select": "*", "limit": min(int(a.get("limit", 20)), 100)},
                            headers={"apikey": f["key"], "Authorization": f"Bearer {f['key']}"})
        if r.status_code >= 400:
            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:150]}")
        return r.json()
    raise RuntimeError(f"Tool {name} is handled elsewhere")

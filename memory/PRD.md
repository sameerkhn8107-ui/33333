# TEAMLO AI — PRD / status

## Vision
One platform, 515 specialist AI agents, one unified experience. No login (device-bound private workspace); admin = owner key unlock.

## Built (Sept 2026)
- Rebrand VELIX → TEAMLO AI (UI, app.json, backend prompts). Storage keys kept (velix_ws_token) to preserve data.
- 515 agents / 30 categories (backend/hub_catalog.py), original generated names, internal duplicate check, trademark screening flag, admin rename.
- Discover tab: natural search with demand tracking, category chips, sorts, rankings (trending/most liked/top rated/most used/rising/recently popular/recently added — real data only), recommended, favorites, recently used.
- Agent workspace (/hub/[id]): chat (SSE, web search, attachments, memory), like/save/rate, stats & distribution, feedback, history, per-agent settings (tone, length, permission level, web).
- Chief Orchestrator (/orchestrate, /command screen): plan → specialists → verification → merge → optional document; agent activity panel in /run/[id]; pause/stop/retry.
- Model gateway (backend/gateway.py): Universal Key models + own keys (Groq/OpenRouter/OpenAI/Anthropic/Gemini), fallback chain, 429 retry, usage/tokens/cost (estimated, labelled).
- Encrypted vault (Fernet, TEAMLO_VAULT_KEY), masked secrets, audit trail.
- Connector marketplace (27): real connection tests; tools for agents (web.search, web.read, browser.run, docs.create, telegram, slack, whatsapp, zoom, intercom, github, maps, amadeus, flipkart, make, supabase, tavily, sarvam). Google Docs/Sheets/Drive need owner OAuth connection (not connected).
- Browser automation (Playwright + Chromium): sessions, screenshots, logs, approval before submit/buy/send, CAPTCHA stop.
- Documents: PDF/DOCX/XLSX(SUM formulas + chart)/PPTX/CSV/TXT/MD/PNG/JPG/ZIP, validated; versions, convert, regenerate, rename/folder, share link (7 days), import & AI analysis.
- Workflows: step types agent/tool/approval/delay, templates, duplicate, history.
- Agent builder: generate config from description, permission levels, activate/deactivate, share for admin review.
- Admin dashboard: devices, active, agents, likes/ratings, categories, tasks, model usage/cost, integration health, weekly engagement, feedback, flags, demand gaps, proposals (approve → new live agent).
- Privacy: export JSON, delete-all (type DELETE), terms; share-memory-between-agents toggle.

## Backlog
- Owner OAuth for Google Docs/Sheets/Drive tools; Gmail-new-message trigger (currently interval polling templates).
- Voice interaction; vector memory search; true parallel sub-agents (blocked by 1 concurrent model request on the key).

## Sept 2026 — OS modules (session 3)
- Accounts: email/password (bcrypt, session tokens, lockout), Google sign-in (own OAuth client, pending keys), logout, delete account; sign-in gate; device data migrates into the account on sign-up.
- Per-user Google Workspace OAuth (vault-encrypted tokens, refresh, revoke detection) + 13 Gmail/Sheets/Docs/Drive/Calendar tools returning real URLs. Needs GOOGLE_CLIENT_ID/SECRET + redirect URI {APP_PUBLIC_URL}/api/auth/google/callback.
- My Tasks analytics strip; orchestrations/goals register tasks (dedupe).
- Finance Manager, Habit Tracker, Goals planner, AI Company (9 departments → AI CEO orchestration).
- Photo understanding in agent chat (Gemini vision). Showcase badges (labelled demo) separate from real metrics.
- First-party product analytics (DAU/WAU/MAU, screen views) in Admin. Firebase NOT connected.

## Dec 2026 — session 4
- Google Login/Signup now via Emergent-managed Google (POST /api/auth/session, auth.emergentagent.com). Email login/signup unchanged (own bcrypt). Own Google OAuth client kept ONLY for per-user Workspace connect (+YouTube, Classroom tools).
- Persistent sessions: 30-day sliding expiry (sessions.expires_at/last_used_at), gate shows loader then Home; expired → login.
- Delete Account in Settings (type DELETE) → DELETE /api/auth/account {confirm}; erases all workspace data, sessions, user, revokes Google grant.
- Security Center (/security): devices/sessions, revoke, sign out others, alerts, connections.
- Push notifications (Emergent relay, backend/os2.py): /register-push (auth), engine.notify → push; Settings toggle + contextual permission. EMERGENT_PUSH_KEY=placeholder until deploy. Android needs google-services.json from user.
- Cloud Computer (/cloud): Mongo-persisted files, sandboxed Python (cloud_runner.py: nobody uid, rlimits, audit-hook blocks net/subprocess/outside files), AI operator with self-healing retries, run history.
- AI App Builder (/app-builder, /built-app/[id]): LLM single-file HTML apps, edit/undo/versions, share link served with CSP sandbox.
- Knowledge Graph (/knowledge): build from workspace data, add facts, ask, entity detail.
- Not done: Firebase Analytics (first-party analytics instead), opportunity hunter, learning university, family workspace, digital twin, connector builder.

## Dec 2026 — session 5
- Login/Signup REMOVED (login.tsx deleted): app opens to /home; private device workspace per installation (token in secure storage). Cloud/AppBuilder/KG/push work without sign-in. Delete account (Settings) erases the device workspace and starts fresh. googleFlow moved to src/google.ts (redirect /apps).
- Sarvam AI powers ALL AI responses (gateway.py): sarvam-105b (reasoning_effort none, 8192 max tokens) for text, gemma4 for images; up to 5 attempts with backoff on transient errors; permanent 400/401/402/403/404 stop. Key: SARVAM_API_KEY. No live web search with Sarvam.
- Branding: new TEAMLO AI logo (icon, adaptive, splash, favicon, boot screen), +html title. Emergent strings removed from UI.
- Speed: react-query staleTime 30s/no refetch on focus, pooled httpx client, no global LLM lock for Sarvam, GZip, workspace_id+created_at indexes.

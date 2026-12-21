#====================================================================================================
# START - Testing Protocol - DO NOT EDIT OR REMOVE THIS SECTION
#====================================================================================================

# THIS SECTION CONTAINS CRITICAL TESTING INSTRUCTIONS FOR BOTH AGENTS
# BOTH MAIN_AGENT AND TESTING_AGENT MUST PRESERVE THIS ENTIRE BLOCK

# Communication Protocol:
# If the `testing_agent` is available, main agent should delegate all testing tasks to it.
#
# You have access to a file called `test_result.md`. This file contains the complete testing state
# and history, and is the primary means of communication between main and the testing agent.
#
# Main and testing agents must follow this exact format to maintain testing data. 
# The testing data must be entered in yaml format Below is the data structure:
# 
## user_problem_statement: {problem_statement}
## backend:
##   - task: "Task name"
##     implemented: true
##     working: true  # or false or "NA"
##     file: "file_path.py"
##     stuck_count: 0
##     priority: "high"  # or "medium" or "low"
##     needs_retesting: false
##     status_history:
##         -working: true  # or false or "NA"
##         -agent: "main"  # or "testing" or "user"
##         -comment: "Detailed comment about status"
##
## frontend:
##   - task: "Task name"
##     implemented: true
##     working: true  # or false or "NA"
##     file: "file_path.js"
##     stuck_count: 0
##     priority: "high"  # or "medium" or "low"
##     needs_retesting: false
##     status_history:
##         -working: true  # or false or "NA"
##         -agent: "main"  # or "testing" or "user"
##         -comment: "Detailed comment about status"
##
## metadata:
##   created_by: "main_agent"
##   version: "1.0"
##   test_sequence: 0
##   run_ui: false
##
## test_plan:
##   current_focus:
##     - "Task name 1"
##     - "Task name 2"
##   stuck_tasks:
##     - "Task name with persistent issues"
##   test_all: false
##   test_priority: "high_first"  # or "sequential" or "stuck_first"
##
## agent_communication:
##     -agent: "main"  # or "testing" or "user"
##     -message: "Communication message between agents"

# Protocol Guidelines for Main agent
#
# 1. Update Test Result File Before Testing:
#    - Main agent must always update the `test_result.md` file before calling the testing agent
#    - Add implementation details to the status_history
#    - Set `needs_retesting` to true for tasks that need testing
#    - Update the `test_plan` section to guide testing priorities
#    - Add a message to `agent_communication` explaining what you've done
#
# 2. Incorporate User Feedback:
#    - When a user provides feedback that something is or isn't working, add this information to the relevant task's status_history
#    - Update the working status based on user feedback
#    - If a user reports an issue with a task that was marked as working, increment the stuck_count
#    - Whenever user reports issue in the app, if we have testing agent and task_result.md file so find the appropriate task for that and append in status_history of that task to contain the user concern and problem as well 
#
# 3. Track Stuck Tasks:
#    - Monitor which tasks have high stuck_count values or where you are fixing same issue again and again, analyze that when you read task_result.md
#    - For persistent issues, use websearch tool to find solutions
#    - Pay special attention to tasks in the stuck_tasks list
#    - When you fix an issue with a stuck task, don't reset the stuck_count until the testing agent confirms it's working
#
# 4. Provide Context to Testing Agent:
#    - When calling the testing agent, provide clear instructions about:
#      - Which tasks need testing (reference the test_plan)
#      - Any authentication details or configuration needed
#      - Specific test scenarios to focus on
#      - Any known issues or edge cases to verify
#
# 5. Call the testing agent with specific instructions referring to test_result.md
#
# IMPORTANT: Main agent must ALWAYS update test_result.md BEFORE calling the testing agent, as it relies on this file to understand what to test next.

#====================================================================================================
# END - Testing Protocol - DO NOT EDIT OR REMOVE THIS SECTION
#====================================================================================================



#====================================================================================================
# Testing Data - Main Agent and testing sub agent both should log testing data below this section
#====================================================================================================
user_problem_statement: "Rebrand to TEAMLO AI and extend into a global AI agent ecosystem: 515 specialist agents (30 categories) with discovery, likes/ratings/favorites, agent workspaces with chat, multi-agent Chief Orchestrator, model gateway (Universal Key + user Groq/OpenRouter/OpenAI/Anthropic/Gemini keys, fallback, usage), encrypted credential vault, connector marketplace with real tests, browser automation (Playwright), document generation (PDF/DOCX/XLSX/PPTX/CSV/TXT/MD/PNG/JPG/ZIP), workflow templates & step types, demand-based agent proposals, admin dashboard (owner key), privacy export/delete. No login."

backend:
  - task: "Hub catalog, search, rankings, engagement (like/favorite/rate/feedback)"
    implemented: true
    working: true
    file: "backend/ecosystem.py, backend/hub_catalog.py"
    stuck_count: 0
    priority: "high"
    needs_retesting: true
    status_history:
      - working: true
        agent: "main"
        comment: "515 agents seeded into hub_agents. /api/hub/categories, /hub/agents, /hub/search, /hub/rankings, /hub/me, /hub/recommended, /hub/agents/{id}, like toggle, favorite toggle, rate (update), feedback, report. Manually verified like/rate."
  - task: "Agent workspace chat SSE + run as task"
    implemented: true
    working: true
    file: "backend/ecosystem.py, backend/gateway.py"
    stuck_count: 0
    priority: "high"
    needs_retesting: true
    status_history:
      - working: true
        agent: "main"
        comment: "POST /hub/agents/{id}/conversations then POST /hub/conversations/{cid}/messages streams SSE with meta. POST /hub/agents/{id}/run starts a pinned orchestrated run."
  - task: "Chief Orchestrator multi-agent runs"
    implemented: true
    working: true
    file: "backend/ecosystem.py, backend/engine.py"
    stuck_count: 0
    priority: "high"
    needs_retesting: true
    status_history:
      - working: true
        agent: "main"
        comment: "POST /api/orchestrate {command, output_format}. Run has kind=orchestrated, plan[] with per-agent status, verification, output, document_id. Control pause/stop/retry via /runs/{id}/control. Verified 4-agent run completed."
  - task: "Documents generate/convert/regenerate/rename/delete/link/import"
    implemented: true
    working: true
    file: "backend/ecosystem.py, backend/docgen.py"
    stuck_count: 0
    priority: "high"
    needs_retesting: true
    status_history:
      - working: true
        agent: "main"
        comment: "Generation is async (status generating->ready). Verified pdf/docx/pptx ready with sizes."
  - task: "Connectors marketplace, vault, AI models & usage, browser sessions, workflow templates, history, privacy, admin"
    implemented: true
    working: "NA"
    file: "backend/ecosystem.py, backend/integrations_hub.py, backend/vault.py, backend/browser.py"
    stuck_count: 0
    priority: "medium"
    needs_retesting: true
    status_history:
      - working: "NA"
        agent: "main"
        comment: "/connectors (connect with wrong key must show status error, never connected), /ai/models, PUT /ai/settings (rejects unavailable models), /ai/usage, /browser/sessions (example.com verified), /workflow-templates, /workflows/from-template/{id}, /workflows/{id}/duplicate, /history, /privacy/export, /privacy/delete-all {confirm:'DELETE'}, /admin/* requires owner unlock (403 otherwise; key in memory/test_credentials.md), /agents/generate."

metadata:
  created_by: "main_agent"
  version: "2.0"
  test_sequence: 3
  run_ui: false

test_plan:
  current_focus:
    - "Hub catalog, search, rankings, engagement (like/favorite/rate/feedback)"
    - "Chief Orchestrator multi-agent runs"
    - "Documents generate/convert/regenerate/rename/delete/link/import"
    - "Connectors marketplace, vault, AI models & usage, browser sessions, workflow templates, history, privacy, admin"
  stuck_tasks: []
  test_all: false
  test_priority: "high_first"

agent_communication:
  - agent: "main"
    message: "Auth: POST /api/workspace/bootstrap {} returns token; send Authorization: Bearer <token>. AI calls take 30-120s; only one in-flight model request per key, so run AI tests sequentially. Never approve approvals. Do not test /privacy/delete-all on a workspace you still need."

#====================================================================================================
# Backend testing run (testing agent) - /app/backend_test.py (103 checks, all PASS)
#====================================================================================================
backend_test_run_1:
  - agent: "testing"
    working: true
    comment: "All 4 focus tasks verified via external URL: Hub (categories 30/515, sort, search best=ag-bizora, profile, like/favorite/rate/feedback/report, rankings, me, recommended, 429 after 40 engage calls), agent chat SSE (delta/meta/done, messages persisted), orchestrator (run completed, plan statuses, output, document_id, doc ready; stop -> stopped -> retry new run), documents (xlsx generate, convert docx v2, rename, signed link + bytes download, tampered sig rejected, soft delete), connectors (telegram fake -> error, masked, test, delete, 422), AI models/settings (400 for unavailable own: model)/usage, browser session (screenshot_file_id + Example Domain), workflows, admin (403 locked, unlock, overview, demand, proposal generate/approve, duplicate rename 409), agents/generate, history, privacy export (no enc), delete-all on throwaway ws, cross-workspace 404s. Test side effects left: Bizora has 1-2 extra ratings from test workspaces; evolved agent ag-helioscope created (deactivated, active=false) by admin test; TEST_ documents soft-deleted."

agent_communication_testing:
  - agent: "testing"
    message: "Backend all green. No failures. Note: frontend/.env only has EXPO_PUBLIC_BACKEND_URL (not REACT_APP_BACKEND_URL); I used it for /api tests."

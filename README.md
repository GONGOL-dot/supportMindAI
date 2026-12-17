# SupportMind AI — Persistent Memory Customer Support Agent

**SupportMind AI** is an intelligent customer support assistant built for **HackwithHyderabad 4.0**. Unlike stateless chatbots that forget everything once a ticket closes, SupportMind AI uses **Hindsight by Vectorize** to persistently remember each customer's technical stack, communication preferences, past issues, and proven solutions across sessions and tickets.

---

## Key Features

1. **Real Hindsight Persistent Memory (`hindsight-client`)**
   - **Isolated Per-Customer Memory Banks**: Each customer gets a dedicated Hindsight bank (`supportmind-cust-XXXX`) configured with support-specific `retain_mission` and `reflect_mission`.
   - **Retain (`client.retain`)**: Stores important facts, preferences, conversation turns, and verified ticket resolutions.
   - **Recall (`client.recall`)**: Performs multi-strategy retrieval (semantic, keyword, graph, and temporal) whenever a customer sends a message.
   - **Reflect (`client.reflect`)**: Synthesizes accumulated customer history into recurring issue analysis, preference profiles, proven resolutions, and future support recommendations with cited evidence (`based_on`).
2. **Groq-Powered Personalized Responses (`groq`)**
   - Combines recalled Hindsight memories, Hindsight reflection insights, and SQLite ticket context to craft fast, grounded, personalized answers without forcing returning customers to repeat themselves.
   - Includes **Auto-Draft Resolution Summary** so resolved tickets automatically feed proven solutions back into Hindsight.
3. **Interactive Before & After Memory Demo**
   - Built-in live walkthrough using a **Payment Failure** scenario (`Rohan Kulkarni / PayGrid Commerce`):
     - **Before**: Cold-start interaction with 0 recalled memories where the customer reports a 3DS timeout payment failure and states an async email receipt preference; SupportMind AI resolves and retains the solution.
     - **After**: Returning customer asks a follow-up renewal question in a new ticket; Hindsight recalls the earlier payment failure and preferences, displaying every recalled memory alongside Groq's personalized response.
4. **Persistent Memory Dashboard & Analytics**
   - Dedicated dashboard showing **Customer ID**, **Previously Reported Issues**, **Customer Preferences**, **Past Resolutions**, **Relevant Recalled Memories**, and **Memory Retention Activity**.
   - **Analytics & Reflection** page combining SQLite CRM charts with 4-dimension Hindsight Reflection (`Frequently Reported Issues`, `Common Customer Preferences`, `Previously Successful Resolutions`, `Future Support Recommendations`).
5. **Privacy & Safety**
   - Strict per-customer bank isolation (`supportmind-cust-XXXX`), clearing UI trace state when switching customers.
   - Automatic secret redaction (`src/safety.py`) scrubbing Luhn-valid payment card numbers, CVVs, passwords, and API keys/tokens before saving to SQLite or calling Hindsight `retain()`.
   - One-click **Reset Demo Data** control in the sidebar that clears SQLite records and deletes isolated Hindsight banks.

---

## Architecture

```text
Customer Message (Streamlit UI)
        │
        ├──► 0. Privacy Guard          ──► Redacts cards, CVVs, passwords, API keys
        │
        ├──► 1. Hindsight `recall()`   ──► Multi-strategy memory retrieval (TEMPR)
        │
        ├──► 2. Hindsight `reflect()`  ──► Synthesized insight over customer history
        │
        ├──► 3. Groq LLM               ──► Personalized support response
        │
        ├──► 4. SQLite                 ──► Persist CRM customers, tickets & transcripts
        │
        └──► 5. Hindsight `retain()`   ──► Extract & store new facts + resolutions
```

### Project Structure

```text
Hackathon/
├── app.py                          # Main Streamlit entrypoint with sidebar navigation
├── components/
│   ├── analytics_reflection.py     # CRM analytics + 4-pattern Hindsight reflect() view
│   ├── before_after_demo.py        # Interactive Payment Failure Before-and-After demo
│   ├── chat_view.py                # Customer Support Chat + Live Memory Trace
│   ├── memory_dashboard.py         # Persistent Memory Dashboard (issues, prefs, resolutions, retain log)
│   ├── sidebar.py                  # Navigation, customer selector, system status, demo reset
│   ├── ticket_history.py           # SQLite CRM & transcript inspector
│   └── ui_helpers.py               # Shared styling, memory cards, session helpers
├── src/
│   ├── config.py                   # python-dotenv configuration loader
│   ├── database.py                 # SQLite persistence & demo seeding/reset
│   ├── llm_service.py              # Groq API chat & resolution summary generator
│   ├── memory_service.py           # Official hindsight-client SDK wrapper (retain/recall/reflect)
│   └── safety.py                   # Sensitive data & secret redaction guard
├── tests/
│   └── test_supportmind.py         # Unit tests
├── data/
│   └── supportmind.db              # Local SQLite database (auto-created/seeded)
├── .env.example
├── DEMO_SCRIPT.md                  # 3-minute hackathon presentation script
├── requirements.txt
└── README.md
```

---

## Tech Stack

- **Python**
- **Streamlit** — Interactive support dashboard & sidebar navigation
- **Hindsight by Vectorize (`hindsight-client`)** — Persistent AI memory (`retain`, `recall`, `reflect`)
- **Groq API (`groq`)** — Fast LLM inference (`llama-3.3-70b-versatile`)
- **SQLite (`sqlite3`)** — Customer & ticket CRM records
- **python-dotenv** — Environment variable management

---

## Setup & Running on Windows PowerShell

### 1. Create Virtual Environment & Install Dependencies

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Configure Environment Variables

```powershell
Copy-Item .env.example .env
```

Edit `.env` with your keys:

```env
GROQ_API_KEY=gsk_your_groq_api_key
GROQ_MODEL=llama-3.3-70b-versatile

# Option A: Local Hindsight server
HINDSIGHT_BASE_URL=http://localhost:8888
HINDSIGHT_API_KEY=

# Option B: Hindsight Cloud
# HINDSIGHT_BASE_URL=https://api.hindsight.vectorize.io
# HINDSIGHT_API_KEY=your_hindsight_api_key

SQLITE_DB_PATH=data/supportmind.db
```

### 3. Start the Hindsight Memory Server

Choose **one** of the following options:

- **Option A — Local Python Hindsight Server (with Groq):**
  ```powershell
  pip install hindsight-api
  $env:HINDSIGHT_API_LLM_PROVIDER = "groq"
  $env:HINDSIGHT_API_LLM_API_KEY = "gsk_your_groq_api_key"
  hindsight-api --port 8888
  ```
- **Option B — Docker:**
  ```powershell
  docker run -p 8888:8888 -p 9999:9999 `
    -e HINDSIGHT_API_LLM_PROVIDER=groq `
    -e HINDSIGHT_API_LLM_API_KEY=gsk_your_groq_api_key `
    ghcr.io/vectorize-io/hindsight:latest
  ```
- **Option C — Hindsight Cloud:**
  Set `HINDSIGHT_BASE_URL=https://api.hindsight.vectorize.io` and `HINDSIGHT_API_KEY` in `.env`.

### 4. Launch SupportMind AI

```powershell
.\.venv\Scripts\Activate.ps1
streamlit run app.py
```

---

## Demo Guidance

See [DEMO_SCRIPT.md](DEMO_SCRIPT.md) for the step-by-step hackathon presentation script covering:
1. **Before & After Memory Demo** (Payment failure cold start -> Hindsight retain -> Returning customer recall + personalized reply).
2. **Returning Technical Support Chat** (`Priya Nair / CUST-1001` webhook & stack recall).
3. **Persistent Memory Dashboard** & **4-Pattern Analytics & Reflection**.

---

## Running Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

# SupportMind AI — Hackathon Demo Script (3 Minutes)

## 1. Hook & Problem (0:00 – 0:30)
> "Every support team knows the pain of stateless chatbots: a customer explains their tech stack, payment setup, and past outage today — and next week, the bot treats them like a complete stranger.
> **SupportMind AI** fixes this using **Hindsight by Vectorize** for true persistent memory, **Groq** for sub-second responses, and **SQLite** for structured CRM ticketing."

## 2. Live Before & After Memory Demo (0:30 – 1:45)
1. Point out the sidebar status: **Hindsight: Connected** and **Groq API: Configured**.
2. Open **⚡ Before & After Memory Demo** in the sidebar.
3. Click **🧹 Prepare Fresh Demo (Reset Bank to 0 Memories)** for **Rohan Kulkarni (`CUST-1004`, PayGrid Commerce)** so his isolated Hindsight bank `supportmind-cust-1004` starts completely empty.
4. Click **▶️ Run Interaction 1 (Cold Start + Retain)**:
   - Highlight **Memories Recalled (Before): 0**.
   - Rohan reports a **$2,400 enterprise invoice 3DS payment failure** and mentions preferring **async email receipts (`finance-ops@paygrid.in`)** over phone calls.
   - Show that SupportMind AI responds via Groq and calls `client.retain()` to store the issue, preference, and ACH/wire fallback resolution in Hindsight.
5. Click **▶️ Run Interaction 2 (Recall + Personalized Reply)**:
   - Rohan returns days later in a brand-new ticket asking about a bounced renewal payment while adding 25 seats.
   - Highlight **Memories Recalled (After)** and show the exact recalled Hindsight memory cards!
   - Point out how Groq automatically suggests the proven **ACH/wire settlement + provisional seat activation** and confirms **async email receipt to `finance-ops@paygrid.in`** without asking Rohan to repeat anything.

## 3. Persistent Memory Dashboard & Reflect Analytics (1:45 – 2:35)
1. Switch to **🧠 Persistent Memory Dashboard** to show the unified view:
   - **Customer ID** & isolated bank (`supportmind-cust-1004`)
   - **Previously Reported Issues**, **Customer Preferences**, **Past Resolutions**
   - Live **Memory Retention Activity** and stored Hindsight memory units.
2. Switch to **🔮 Analytics & Reflection** and click **✨ Run Full 4-Pattern Hindsight Reflection**:
   - Show Hindsight `reflect()` synthesizing **Frequently Reported Issues**, **Common Customer Preferences**, **Previously Successful Resolutions**, and **Future Support Recommendations**, alongside CRM ticket analytics.

## 4. Privacy, Isolation & Wrap-Up (2:35 – 3:00)
1. Switch customers in the sidebar (e.g., to **Priya Nair / `CUST-1001`**) to show strict per-customer bank isolation (`supportmind-cust-1001`).
2. Mention the automatic **Privacy Guard** (redacting card numbers, CVVs, passwords, and API keys before storage) and the **Reset Demo Data** button in the sidebar.
3. Close: *"SupportMind AI turns every support ticket into compounding institutional memory. Thank you!"*

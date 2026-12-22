# Deployment Guide & Video Talking Points

## Part 1 — GitHub & Streamlit Community Cloud (Step by Step)

> **Before pushing anything public:**
> 1. Check the dataset's **redistribution / open-data license terms** before removing `data/*.csv` from `.gitignore`.
> 2. Never commit `.env`, API keys, or `.streamlit/secrets.toml`.
> 3. Ask/confirm before pushing to GitHub or publishing publicly.

### Step 1: Initialize Git & First Local Commit
```powershell
cd D:\anti_backup\PROJECT2
git init
git status   # Confirm data/*.csv and Toronto Island Ferry Tickets.csv are IGNORED
git add .
git commit -m "feat: Toronto Island Ferry analytics dashboard, tests, and docs"
```

### Step 2: Create a GitHub Repository & Push (Manual)
1. Go to https://github.com/new and create a new repository (e.g., `toronto-island-ferry-analytics`).
2. Keep it **Private** until you have verified the CSV license (or keep the CSV out of git and instruct users where to download it).
3. Push locally:
   ```powershell
   git remote add origin https://github.com/<your-username>/toronto-island-ferry-analytics.git
   git branch -M main
   git push -u origin main
   ```

### Step 3: Deploy to Streamlit Community Cloud
1. Go to https://share.streamlit.io/ and sign in with GitHub.
2. Click **Create app** → choose your repo, branch `main`, main file path `app.py`.
3. Under **Advanced settings**, select **Python 3.12**.
4. **If the CSV is excluded from Git:** either verify its redistribution license and add it to the repo, OR upload it via a private storage URL configured in Streamlit Cloud **Secrets** (never hardcode URLs/tokens in code).
5. Click **Deploy** and test every filter, tab, and download button in the live URL.

---

## Part 2 — Video Talking Points (Record Yourself)

### Video A: Project Demo (~3–5 minutes)
1. **Intro (20s):** State the project title (*Ferry Capacity Utilization & Operational Efficiency Analytics System*), location (Jack Layton Ferry Terminal, Toronto), and dataset span (May 2015 – Dec 2025, 261,538 observed 15-min intervals).
2. **Honesty Upfront (20s):** Explain that ticket sales + redemptions are an **activity proxy**, not real vessel occupancy, because there are no route, capacity, staffing, or cost columns.
3. **Architecture & Data Hygiene (30s):** Show the clean modular layout (`src/`, `app.py`, `tests/`, `docs/`), mention sorting chronologically, keeping missing slots excluded by default (29.92% absent), and flagging—never deleting—anomalies.
4. **Live Walkthrough — Overview Tab (60s):** Show the 5 KPI cards (hover tooltips with formula/unit/limit), timeline granularity toggle (`Daily` → `Hourly` → `15-minute`), threshold alerts, plain-language insights, and CSV download.
5. **Live Walkthrough — Heatmaps & Patterns (45s):** Show Summer vs Off-Season (`206.3` vs `51.6`, `3.99×`), Weekend vs Weekday (`143.9` vs `80.3`, `1.79×`), `12:00` midday peak, and partial years `2015` / `2025`.
6. **Live Walkthrough — Anomalies & Methodology (45s):** Show the 36 flagged suspected batch-sync bursts (max `14,445` on `2023-08-15 20:15`), missing-slot gap table, and opt-in zero-fill sensitivity check (`10.2%` vs `7.2%`).
7. **Wrap-Up (20s):** Mention automated `pytest` unit tests passing, limitations, and next step (integrating real route/vessel/staffing data).

### Video B: Unified Mentor Internship Experience (~2–3 minutes)
1. **Opening:** Introduce yourself, your role as a Data Analytics intern at Unified Mentor, and why you picked a real-world municipal ferry dataset.
2. **What You Built:** Summarize going from raw CSV profiling to a modular Python/Pandas/Plotly/Streamlit app with tests, stakeholder executive summary, and technical report.
3. **Key Technical Growth:** Highlight handling real-world messiness — newest-first timestamps, 29.92% absent intervals, non-destructive anomaly flagging, avoiding misleading "over-capacity" claims, and writing reproducible tests.
4. **Key Takeaway / Mindset:** Explain the shift from just plotting charts to checking data quality first, documenting KPI formulas and limits, and communicating honestly with non-technical stakeholders.
5. **Closing:** Thank Unified Mentor mentors and share what you'd tackle next (e.g., integrating weather/vessel data, cloud deployment).

# Deployment Guide & Video Talking Points

## Part 1 — GitHub & Streamlit Community Cloud (Step by Step)

> **Before pushing anything public:**
> 1. Confirm the dataset's **open-data license & attribution** (`Open Government Licence – Toronto`) remains visible.
> 2. Never commit `.env`, API keys, or `.streamlit/secrets.toml`.
> 3. Ask/confirm before pushing to GitHub or publishing publicly.

### Step 1: Confirm Repository Status & Push Approved Changes
The repository is already initialized on GitHub (`vanshkadia2511-pixel/toronto-island-ferry-analytics`, branch `main`), with `data/Toronto_Island_Ferry_Tickets.csv` tracked under the **Open Government Licence – Toronto** (root duplicate `Toronto Island Ferry Tickets.csv` is `.gitignore`d).
```powershell
cd D:\anti_backup\PROJECT2
git status
git diff --stat
# After reviewing and approving changes:
git add -A
git commit -m "feat: efficiency bands, client-brief mapping, pyproject.toml, 52/52 SQL check"
git push origin main
```

### Step 2: Deploy to Streamlit Community Cloud
1. Go to https://share.streamlit.io/ and sign in with GitHub.
2. Click **Create app** → choose `vanshkadia2511-pixel/toronto-island-ferry-analytics`, branch `main`, main file path `app.py`.
3. Under **Advanced settings**, select **Python 3.12**.
4. Confirm dataset attribution remains visible in the app footer/Methodology tab (`Open Government Licence – Toronto`).
5. Click **Deploy** and test every filter, tab, and lazy CSV download button in the live URL.

---

## Part 2 — Video Talking Points (Record Yourself)

### Video A: Project Demo (~3–5 minutes)
1. **Intro (20s):** State the project title (*Toronto Island Ferry Analytics System*), location (Jack Layton Ferry Terminal, Toronto), and dataset span (May 2015 – Dec 2025, `261,538` observed 15-min intervals).
2. **Honesty Upfront (20s):** Explain that ticket sales + redemptions are an **activity proxy**, not real vessel occupancy, because there are no route, capacity, staffing, or cost columns.
3. **Architecture & Data Hygiene (30s):** Show the clean modular layout (`src/`, `app.py`, `tests/`, `sql/`, `docs/`), mention sorting chronologically, unifying all calendar/missingness logic on `interval_start = timestamp - 15 min`, keeping missing slots excluded by default (`29.92%` absent), and flagging—never deleting—anomalies.
4. **Live Walkthrough — Overview Tab (60s):** Show the 5 KPI cards (hover tooltips with formula/unit/limit), timeline granularity toggle (`Daily` → `Hourly` → `15-minute` with min/max envelope + all `36/36` flagged spikes preserved), threshold alerts, plain-language insights, and lazy cached CSV download.
5. **Live Walkthrough — Heatmaps & Patterns (45s):** Show Summer vs Off-Season (`206.27` vs `51.64`, **`3.99×` per 15-min slot**; daily **`4.92×`**, Cliff's delta `0.756` *large*), Weekend vs Weekday (`144.05` vs `80.29`, **`1.79×`**, Cliff's delta `0.124` *negligible*), `11:00` mean peak / `15:00` median peak, the 4 efficiency bands (`Overnight / Morning / Afternoon / Evening` on `interval_start`), and partial years `2015` / `2025`.
6. **Live Walkthrough — Anomalies & Methodology (45s):** Show the `36` flagged suspected balanced-burst intervals (max `14,445` on `2023-08-15 20:15` — *unverified hypothesis*), missing-slot split (`84.07%` overnight vs `11.87%` daytime), opt-in zero-fill sensitivity at the `1.0%` P99 threshold (`29.86%` observed-only vs `50.84%` zero-filled), and the **Client-Brief Name Mapping & Scope Table**.
7. **Wrap-Up (20s):** Mention **`22/22` pytest** tests, full **`ruff`** lint passing, **`52/52` DuckDB SQL** exact matches, limitations, and next step (integrating real route/vessel/staffing data).

### Video B: Unified Mentor Internship Experience (~2–3 minutes)
1. **Opening:** Introduce yourself, your role as a Data Analytics intern at Unified Mentor, and why you picked a real-world municipal ferry dataset.
2. **What You Built:** Summarize going from raw CSV profiling to a modular Python/Pandas/Plotly/Streamlit app with tests, stakeholder executive summary, and technical report.
3. **Key Technical Growth:** Highlight handling real-world messiness — newest-first timestamps, 29.92% absent intervals, non-destructive anomaly flagging, avoiding misleading "over-capacity" claims, and writing reproducible tests.
4. **Key Takeaway / Mindset:** Explain the shift from just plotting charts to checking data quality first, documenting KPI formulas and limits, and communicating honestly with non-technical stakeholders.
5. **Closing:** Thank Unified Mentor mentors and share what you'd tackle next (e.g., integrating weather/vessel data, cloud deployment).

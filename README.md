# 🎯 JobHunter AI

All-in-one job sourcing dashboard: **company directory by city → live openings → resume match → apply via portal, or cold-mail the right person.**

## Features
| Tab | What it does |
|---|---|
| Companies | Starter directory for Chennai / Bengaluru / Hyderabad / Kochi. Upload the MCA/ROC company master CSV (data.gov.in) to cover **all registered companies** in any city. Shows open jobs per company. |
| Jobs | Live jobs (Adzuna for India/UK/US/AU/CA/SG/DE/UAE + remote feeds + company career boards) with **Resume match %** and missing skills per job. |
| Market insights | Most-posted domains, top hiring companies, locations, in-demand skills vs your skills. |
| Resume lab | Skill match, gaps, improvement tips; optional Claude deep review + tailored summary. |
| Cold-mail agent | Company → openings → contacts (job-posting emails, Hunter.io HR/manager search, your CSV) → AI-drafted email → human review → guarded Gmail send. |
| Pipeline | Log of every email (dry-runs included). |

## Deploy (GitHub + Streamlit Community Cloud)
1. Create a GitHub repo and push this folder (`git init && git add . && git commit -m init && git push`).
2. Go to share.streamlit.io → New app → pick the repo, main file `app.py`.
3. App settings → Secrets: paste the contents of `.streamlit/secrets.toml.example` and fill the keys you have.
4. GitHub Actions (`.github/workflows/ci.yml`) compile-checks and smoke-tests every push.

Run locally: `pip install -r requirements.txt && streamlit run app.py`

## Keys (all optional, app works without them)
- **Adzuna** (free) – real local listings and salaries. **Anthropic** – AI review and email drafting. **Hunter.io** – HR/manager emails.
- **Gmail app password** – sending. Needs 2-step verification.

## Responsible use
- Job sites like LinkedIn/Naukri/Indeed forbid scraping, so the app uses official APIs and search links only.
- Emails come only from public postings, a licensed provider (Hunter) or your own list. No guessing or bulk harvesting (India's DPDP Act and spam laws apply).
- Sending is human-approved, capped at 20/day, one mail per address, with an opt-out line. `outreach_log.csv` is ephemeral on Streamlit Cloud, so download it from the Pipeline tab if needed.

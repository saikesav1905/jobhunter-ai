import pandas as pd
import streamlit as st
from engine import companies as C, jobs as J, match as M, outreach as O
from engine.config import secret

st.set_page_config(page_title="JobHunter AI", page_icon="🎯", layout="wide")
CITIES = ["Chennai", "Bengaluru", "Hyderabad", "Kochi"]
ROLES = ["business analyst", "business development", "sales operations", "marketing analytics", "growth manager",
         "data analyst", "account manager", "product marketing", "strategy", "customer success"]
COUNTRIES = {"India": "in", "UK": "gb", "USA": "us", "Australia": "au", "Canada": "ca", "Singapore": "sg", "Germany": "de", "UAE": "ae"}
AI_KEY, AI_MODEL = secret("ANTHROPIC_API_KEY"), secret("ANTHROPIC_MODEL", "claude-sonnet-5-5")
ss = st.session_state
for k, v in dict(resume="", resume_name="", resume_bytes=None, jobs=pd.DataFrame()).items(): ss.setdefault(k, v)

@st.cache_data(ttl=3600, show_spinner=False)
def get_jobs(queries, country, cities, aid, key, days):
    return J.fetch_jobs(list(queries), country, tuple(cities), aid, key, days)

@st.cache_data(show_spinner=False)
def match_all(resume, descs):
    return M.score_many(resume, list(descs))

# ---------------- sidebar ----------------
with st.sidebar:
    st.title("🎯 JobHunter AI")
    f = st.file_uploader("1) Upload your resume", type=["pdf", "docx", "txt"])
    if f:
        ss.resume, ss.resume_name, ss.resume_bytes = M.read_resume(f), f.name, f.getvalue()
        st.success(f"{f.name}: {len(M.extract_skills(ss.resume))} skills detected")
    st.subheader("2) Search")
    country_name = st.selectbox("Country", list(COUNTRIES), index=0)
    cities = [c.strip() for c in st.text_input("Cities (comma separated, blank = whole country)", ", ".join(CITIES)).split(",")] or [""]
    roles = st.multiselect("Roles / keywords", ROLES + ["python developer", "energy", "solar", "operations manager"], default=ROLES[:6])
    days = st.slider("Posted within (days)", 3, 60, 30)
    aid, akey = secret("ADZUNA_ID"), secret("ADZUNA_KEY")
    if not (aid and akey): st.warning("Add ADZUNA_ID/KEY secrets for real local listings + salaries (free).")
    if st.button("🔎 Fetch live jobs", type="primary", width="stretch"):
        with st.spinner("Sourcing jobs from all feeds..."):
            ss.jobs = get_jobs(tuple(roles), COUNTRIES[country_name], tuple(cities), aid, akey, days)
        if ss.jobs.empty: st.error("No jobs returned (check internet / keys).")
    st.caption(f"AI agent: {'ON' if AI_KEY else 'OFF (rule-based mode)'}")

jobs = ss.jobs.copy()
if not jobs.empty and ss.resume:
    res = match_all(ss.resume, tuple(jobs["desc"].fillna("")))
    jobs["match"] = [r["score"] for r in res]
    jobs["missing_skills"] = [", ".join(r["missing"][:6]) for r in res]
    jobs["matched_skills"] = [", ".join(r["matched"][:6]) for r in res]
    jobs = jobs.sort_values("match", ascending=False).reset_index(drop=True)

t1, t2, t3, t4, t5, t6 = st.tabs(["🏢 Companies", "💼 Jobs", "📊 Market insights", "🧠 Resume lab", "✉️ Cold-mail agent", "📋 Pipeline"])

# ---------------- companies ----------------
with t1:
    st.subheader("Company directory by city")
    c1, c2 = st.columns([1, 2])
    city = c1.selectbox("City", CITIES + ["Other (type below)"])
    if city.startswith("Other"): city = c1.text_input("City name", "Coimbatore")
    up = c2.file_uploader("Load ALL registered companies: upload MCA/ROC company master CSV (data.gov.in) or any company CSV", type=["csv"])
    upl = pd.read_csv(up, encoding_errors="ignore", low_memory=False) if up else None
    directory = C.attach_openings(C.directory(city, upl), jobs if not jobs.empty else None)
    st.caption(f"{len(directory)} companies in {city}. The bundled list is a starter set; upload the MCA master data CSV to cover every registered company.")
    q = st.text_input("Filter companies / sector")
    view = directory[directory.apply(lambda r: q.lower() in (r["name"] + " " + str(r["sector"])).lower(), axis=1)] if q else directory
    st.dataframe(view, width="stretch", hide_index=True)
    st.download_button("Download directory CSV", view.to_csv(index=False), f"companies_{city}.csv")
    ss["directory"] = directory

# ---------------- jobs ----------------
with t2:
    if jobs.empty: st.info("Click **Fetch live jobs** in the sidebar.")
    else:
        a, b, c, d = st.columns(4)
        mode = a.multiselect("Work mode", sorted(jobs["mode"].unique()))
        dom = b.multiselect("Domain", sorted(jobs["domain"].unique()))
        loc = c.text_input("Location contains")
        mn = d.slider("Min resume match", 0, 100, 0) if "match" in jobs else 0
        v = jobs
        if mode: v = v[v["mode"].isin(mode)]
        if dom: v = v[v["domain"].isin(dom)]
        if loc: v = v[v["location"].str.contains(loc, case=False, na=False)]
        if "match" in v: v = v[v["match"] >= mn]
        cols = [c for c in ["match", "title", "company", "location", "mode", "domain", "salary", "age_days", "source", "missing_skills", "url"] if c in v]
        st.caption(f"{len(v)} jobs" + ("" if "match" in jobs else " - upload a resume to get a Match % column"))
        st.dataframe(v[cols], width="stretch", hide_index=True, column_config={
            "url": st.column_config.LinkColumn("Apply", display_text="Open"),
            "match": st.column_config.ProgressColumn("Resume match %", min_value=0, max_value=100, format="%d"),
            "age_days": st.column_config.NumberColumn("Days ago")})
        st.download_button("Download jobs CSV", v[cols].to_csv(index=False), "jobs.csv")

# ---------------- insights ----------------
with t3:
    if jobs.empty: st.info("Fetch jobs first.")
    else:
        l, r = st.columns(2)
        l.subheader("Most posted domains"); l.bar_chart(jobs["domain"].value_counts())
        r.subheader("Work mode"); r.bar_chart(jobs["mode"].value_counts())
        l.subheader("Top hiring companies"); l.bar_chart(jobs["company"].value_counts().head(15))
        r.subheader("Top locations"); r.bar_chart(jobs["location"].value_counts().head(15))
        sk = M.top_skills(jobs["desc"].fillna(""), 25); mine = M.extract_skills(ss.resume)
        st.subheader("In-demand skills" + (" (green = you have it)" if mine else ""))
        sdf = pd.DataFrame(sk, columns=["skill", "jobs"]); sdf["you_have"] = sdf["skill"].isin(mine)
        st.bar_chart(sdf.set_index("skill")["jobs"]); st.dataframe(sdf, hide_index=True, width="stretch")
        if mine: st.warning("Gaps to learn first: " + ", ".join(s for s, _ in sk[:15] if s not in mine))

# ---------------- resume lab ----------------
with t4:
    if not ss.resume: st.info("Upload your resume in the sidebar.")
    else:
        opts = ["(paste a JD)"] + [f"{r.title} - {r.company}" for r in jobs.head(300).itertuples()] if not jobs.empty else ["(paste a JD)"]
        pick = st.selectbox("Job to check against", opts)
        jd = st.text_area("Job description", "" if pick == opts[0] else jobs.iloc[opts.index(pick) - 1]["desc"], height=220)
        if jd.strip():
            r = M.score_many(ss.resume, [jd])[0]
            st.metric("Resume-JD match", f"{r['score']}%")
            x, y = st.columns(2)
            x.success("Matched: " + (", ".join(r["matched"]) or "none")); y.error("Missing: " + (", ".join(r["missing"]) or "none"))
            st.markdown("#### How to improve"); [st.markdown("- " + t) for t in M.suggestions(r["missing"], r["matched"])]
            if AI_KEY and st.button("🤖 AI deep review & tailored summary"):
                with st.spinner("Claude is reviewing..."):
                    try: st.markdown(M.ai_review(ss.resume, jd, AI_KEY, AI_MODEL))
                    except Exception as e: st.error(f"AI error: {e}")

# ---------------- cold mail ----------------
with t5:
    st.subheader("Company → openings → apply via portal → else cold mail")
    st.info("Every email is reviewed by you before sending. Defaults: dry-run ON, 20/day cap, one email per address, opt-out line added. Only contact relevant professionals.")
    dirdf = ss.get("directory", pd.DataFrame(columns=["name", "domain"]))
    names = sorted(set(dirdf["name"]) | (set(jobs["company"]) if not jobs.empty else set()))
    company = st.selectbox("Company", names) if names else st.text_input("Company")
    row = dirdf[dirdf["name"] == company]
    domain = st.text_input("Company domain", row["domain"].iloc[0] if len(row) and row["domain"].iloc[0] else "")
    cj = jobs[jobs["company"] == company] if not jobs.empty else pd.DataFrame()
    if len(cj):
        st.success(f"{len(cj)} opening(s) found - apply on the portal first:")
        st.dataframe(cj[[c for c in ["match", "title", "location", "mode", "url"] if c in cj]], hide_index=True, width="stretch",
                     column_config={"url": st.column_config.LinkColumn("Apply", display_text="Open")})
    else: st.warning("No listing found - cold mail is the right route.")
    job = (cj.iloc[0].to_dict() if len(cj) else dict(title=st.text_input("Role you want", "Business Development Manager"), company=company, desc=""))
    st.markdown("**Find contacts**")
    for k, u in O.research_links(company, domain).items(): st.markdown(f"- [{k}]({u})")
    if "contacts" not in ss: ss.contacts = pd.DataFrame(columns=["email", "name", "position", "department", "confidence", "source"])
    k1, k2, k3 = st.columns(3)
    if k1.button("Pull emails from job postings") and len(cj):
        found = [dict(email=e, name="", position="from posting", department="posting", confidence=None, source="Job posting") for d in cj["desc"] for e in O.emails_in_text(d)]
        ss.contacts = pd.concat([ss.contacts, pd.DataFrame(found)]).drop_duplicates("email")
    if k2.button("Find HR/manager emails (Hunter.io)") and domain:
        hk = secret("HUNTER_API_KEY")
        if hk: ss.contacts = pd.concat([ss.contacts, O.hunter_contacts(domain, hk)]).drop_duplicates("email")
        else: st.error("Add HUNTER_API_KEY secret.")
    mc = k3.file_uploader("Or upload contacts CSV (email,name,position)", type=["csv"])
    if mc: ss.contacts = pd.concat([ss.contacts, pd.read_csv(mc)]).drop_duplicates("email")
    ss.contacts = st.data_editor(ss.contacts, num_rows="dynamic", width="stretch", key="ce")
    valid = [e for e in ss.contacts["email"].dropna() if "@" in str(e)]
    if valid:
        to = st.selectbox("Recipient", valid); contact = ss.contacts[ss.contacts["email"] == to].iloc[0].to_dict()
        me = st.text_input("Your name", "Your Name")
        if st.button("✍️ Draft email"):
            try:
                ss.draft = (O.ai_email(ss.resume, job, contact, AI_KEY, AI_MODEL) if AI_KEY and ss.resume else
                            O.template_email(contact, job, me, "Manager - Sales & Marketing at SRJ Energy Technology (IIT Madras Research Park)",
                                             "I combine B2B sales ownership with Python, SQL and Power BI to turn data into revenue.",
                                             "I can contribute from day one on pipeline analytics and growth.", "[phone] | [LinkedIn]"))
            except Exception as e: st.error(f"Draft failed: {e}")
        if "draft" in ss:
            subj = st.text_input("Subject", ss.draft.get("subject", "")); body = st.text_area("Body (edit freely)", ss.draft.get("body", ""), height=260)
            dry = st.toggle("Dry run (don't actually send)", True)
            ok = st.checkbox("I reviewed this email and the recipient is a relevant professional contact")
            if st.button("📤 Send", disabled=not ok):
                gu, gp = secret("GMAIL_USER"), secret("GMAIL_APP_PASSWORD")
                if not dry and not (gu and gp): st.error("Add GMAIL_USER and GMAIL_APP_PASSWORD secrets.")
                else:
                    att = (ss.resume_name, ss.resume_bytes) if ss.resume_bytes else None
                    try: status = O.send_email(gu, gp, to, subj, body, att, dry)
                    except Exception as e: status = f"ERROR: {e}"
                    O.append_log(to=to, company=company, role=job.get("title", ""), subject=subj, status=status); st.write(status)

# ---------------- pipeline ----------------
with t6:
    st.subheader("Outreach log"); lg = O.read_log(); st.metric("Sent / logged today", O.sent_today()); st.dataframe(lg, width="stretch", hide_index=True)

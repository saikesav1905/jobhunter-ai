"""Job sourcing from legal public APIs (no scraping of LinkedIn/Naukri/Indeed)."""
import html, json, re, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import pandas as pd

UA = {"User-Agent": "Mozilla/5.0 (JobHunterAI personal use)"}
GREENHOUSE = ["groww", "postman", "browserstack", "phonepe", "chargebee", "freshworks", "druva", "uniphore", "cleartax"]
LEVER = ["cred", "meesho", "kreditbee", "paytm", "upgrad", "slice"]
ASHBY = ["zeta", "sarvam", "atlan", "juspay"]
CUR = {"in": "INR", "gb": "GBP", "us": "USD", "au": "AUD", "ca": "CAD", "sg": "SGD", "de": "EUR", "nl": "EUR", "fr": "EUR", "ae": "AED"}
DOMAINS = {
    "Sales & Business Development": ["business development", "sales", "account executive", "account manager", "bd ", "partnership", "pre-sales", "presales"],
    "Data & Analytics": ["analyst", "analytics", "data scientist", "bi ", "data engineer", "reporting"],
    "Marketing & Growth": ["marketing", "growth", "seo", "content", "brand", "demand generation", "performance"],
    "Product & Strategy": ["product manager", "product marketing", "strategy", "consultant", "program manager"],
    "Operations & Customer Success": ["operations", "customer success", "supply chain", "procurement", "support"],
    "Software Engineering": ["engineer", "developer", "devops", "sde", "qa "],
    "Finance & HR": ["finance", "accountant", "hr ", "recruiter", "talent"],
}

def _get(url, t=25):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=t) as r:
        return json.loads(r.read().decode("utf-8", "ignore"))

def clean(t):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(t or ""))).strip()

def pdate(s):
    try:
        if s in (None, ""): return None
        if isinstance(s, (int, float)):
            return datetime.fromtimestamp(s / 1000 if s > 1e11 else s, tz=timezone.utc)
        d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except Exception:
        return None

def domain_of(title):
    t = (title or "").lower() + " "
    for dom, kws in DOMAINS.items():
        if any(k in t for k in kws): return dom
    return "Other"

def mode_of(title, loc, desc, hint=None):
    h = (hint or "").lower()
    if "hybrid" in h: return "Hybrid"
    if "remote" in h: return "Remote"
    t = f"{title} {loc} {desc[:500]}".lower()
    if "hybrid" in t: return "Hybrid"
    if re.search(r"\b(remote|work from home|wfh|work from anywhere)\b", t): return "Remote"
    return "On-site"

def mk(title, company, loc, url, source, desc="", date=None, salary="", smin=None, hint=None):
    if not title or not url: return None
    return dict(title=title.strip(), company=(company or "Unknown").strip(), location=(loc or "")[:80],
                mode=mode_of(title, loc or "", desc, hint), domain=domain_of(title), salary=salary or "",
                salary_min=smin, url=url, source=source, date=date, desc=desc[:3000])

def remotive(q):
    return [mk(j["title"], j["company_name"], j.get("candidate_required_location", ""), j["url"], "Remotive",
               clean(j.get("description")), pdate(j.get("publication_date")), j.get("salary", ""), hint="remote")
            for j in _get("https://remotive.com/api/remote-jobs?search=" + urllib.parse.quote(q)).get("jobs", [])]

def remoteok(_):
    out = []
    for j in _get("https://remoteok.com/api")[1:]:
        s = f"${j['salary_min']:,}-{j.get('salary_max', 0):,}" if j.get("salary_min") else ""
        out.append(mk(j.get("position", ""), j.get("company", ""), j.get("location") or "Remote", j.get("url", ""), "RemoteOK",
                      clean(j.get("description")) + " " + " ".join(j.get("tags", [])), pdate(j.get("date")), s, j.get("salary_min"), "remote"))
    return out

def jobicy(q):
    out = []
    for j in _get("https://jobicy.com/api/v2/remote-jobs?count=50&tag=" + urllib.parse.quote(q)).get("jobs", []):
        s = f"{j.get('salaryCurrency', '')} {j['annualSalaryMin']:,}-{j.get('annualSalaryMax', '')}" if j.get("annualSalaryMin") else ""
        out.append(mk(j.get("jobTitle", ""), j.get("companyName", ""), j.get("jobGeo", "Remote"), j.get("url", ""), "Jobicy",
                      clean(j.get("jobExcerpt")) + " " + clean(j.get("jobDescription")), pdate(j.get("pubDate")), s, j.get("annualSalaryMin"), "remote"))
    return out

def adzuna(a):
    q, where, country, aid, key = a
    u = (f"https://api.adzuna.com/v1/api/jobs/{country}/search/1?app_id={aid}&app_key={key}&results_per_page=50"
         f"&what={urllib.parse.quote(q)}&where={urllib.parse.quote(where)}&max_days_old=30&sort_by=date")
    out = []
    for j in _get(u).get("results", []):
        lo, hi = j.get("salary_min"), j.get("salary_max")
        real = j.get("salary_is_predicted") != "1" and lo
        out.append(mk(j.get("title", ""), (j.get("company") or {}).get("display_name", ""), (j.get("location") or {}).get("display_name", ""),
                      j.get("redirect_url", ""), "Adzuna", clean(j.get("description")), pdate(j.get("created")),
                      f"{CUR.get(country, '')} {lo:,.0f}-{(hi or lo):,.0f}" if real else "", lo if real else None))
    return out

def greenhouse(s):
    return [mk(j.get("title", ""), j.get("company_name") or s.title(), (j.get("location") or {}).get("name", ""), j.get("absolute_url", ""),
               "Company site", clean(j.get("content")), pdate(j.get("updated_at")))
            for j in _get(f"https://boards-api.greenhouse.io/v1/boards/{s}/jobs?content=true").get("jobs", [])]

def lever(s):
    return [mk(j.get("text", ""), s.title(), (j.get("categories") or {}).get("location", ""), j.get("hostedUrl", ""), "Company site",
               j.get("descriptionPlain", ""), pdate(j.get("createdAt")), hint=j.get("workplaceType")) for j in _get(f"https://api.lever.co/v0/postings/{s}?mode=json")]

def ashby(s):
    return [mk(j.get("title", ""), s.title(), j.get("location", ""), j.get("jobUrl", ""), "Company site",
               clean(j.get("descriptionHtml") or j.get("descriptionPlain")), pdate(j.get("publishedAt")), hint="remote" if j.get("isRemote") else None)
            for j in _get(f"https://api.ashbyhq.com/posting-api/job-board/{s}").get("jobs", [])]

def fetch_jobs(queries, country="in", cities=("",), adz_id=None, adz_key=None, days=30, include_boards=True):
    tasks = [(remoteok, None)] + [(remotive, q) for q in queries] + [(jobicy, q) for q in queries[:6]]
    if adz_id and adz_key:
        tasks += [(adzuna, (q, c, country, adz_id, adz_key)) for q in queries for c in cities]
    if include_boards:
        tasks += [(greenhouse, s) for s in GREENHOUSE] + [(lever, s) for s in LEVER] + [(ashby, s) for s in ASHBY]
    def run(t):
        try: return [x for x in t[0](t[1]) if x]
        except Exception: return []
    rows = []
    with ThreadPoolExecutor(10) as ex:
        for r in ex.map(run, tasks): rows += r
    if not rows: return pd.DataFrame()
    df = pd.DataFrame(rows).drop_duplicates(subset=["url"]).drop_duplicates(subset=["title", "company", "location"])
    now = datetime.now(timezone.utc)
    df["age_days"] = df["date"].apply(lambda d: (now - d).days if d is not None and not pd.isna(d) else None)
    df = df[df["age_days"].isna() | (df["age_days"] <= days)]
    return df.reset_index(drop=True)

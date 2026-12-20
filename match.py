"""Resume <-> JD matching: rule-based (free, offline) + optional Claude review."""
import io, re
from collections import Counter

VOCAB = sorted({
    "python", "sql", "power bi", "tableau", "excel", "advanced excel", "vba", "google sheets", "looker", "r", "statistics", "machine learning",
    "forecasting", "etl", "data modeling", "data visualization", "dashboards", "kpi", "reporting", "a/b testing", "sas", "spss", "pandas", "numpy",
    "salesforce", "hubspot", "zoho crm", "crm", "sap", "erp", "lead generation", "b2b", "b2c", "account management", "key account",
    "business development", "negotiation", "pre-sales", "presales", "proposal", "tender", "rfp", "gtm", "go-to-market", "pricing",
    "channel partners", "sales operations", "revenue operations", "market research", "competitive analysis", "seo", "sem", "google ads",
    "meta ads", "email marketing", "content marketing", "branding", "digital marketing", "social media", "marketing automation",
    "performance marketing", "product marketing", "customer success", "project management", "stakeholder management", "supply chain",
    "procurement", "six sigma", "lean", "agile", "scrum", "jira", "renewable energy", "solar", "wind", "ev", "battery", "energy storage",
    "power electronics", "ppa", "tariff", "communication", "presentation", "leadership", "team management", "cold calling", "linkedin",
    "aws", "azure", "gcp", "docker", "git", "api", "java", "javascript", "react", "node.js"})
ALIAS = {"powerbi": "power bi", "ms excel": "excel", "microsoft excel": "excel", "advanced-excel": "advanced excel", "gtm strategy": "gtm",
         "bi": "power bi", "go to market": "go-to-market", "bd": "business development"}
LEARN = {"python": "Build a sales-forecast or lead-scoring notebook with pandas and publish it on GitHub.",
         "sql": "Practise joins, window functions and CTEs on a sales dataset; add a 'SQL analysis' project to the resume.",
         "power bi": "Publish a sales-funnel dashboard (DAX measures, drill-through) and describe the business impact in numbers.",
         "tableau": "Recreate your Power BI dashboard in Tableau Public to show tool flexibility.",
         "crm": "Learn HubSpot CRM (free) or Salesforce Trailhead; mention pipeline hygiene and conversion metrics.",
         "salesforce": "Complete the Salesforce Trailhead 'Sales Admin' path and cite the badge.",
         "forecasting": "Add a sales forecasting project (moving average / Prophet) with accuracy figures.",
         "seo": "Run a small SEO project on a site and report traffic growth.", "agile": "Add Scrum/Jira collaboration examples from your projects.",
         "go-to-market": "Document one GTM plan you executed: segment, pricing, channel, results."}

def _pat(s):
    return re.compile(r"(?<![\w+#])" + re.escape(s) + r"(?![\w+#])", re.I)
PATS = {s: _pat(s) for s in VOCAB}

def extract_skills(text):
    t = (text or "").lower()
    for a, b in ALIAS.items(): t = re.sub(r"(?<![\w])" + re.escape(a) + r"(?![\w])", b, t)
    found = {s for s, p in PATS.items() if p.search(t)}
    return {s for s in found if not (s == "r" and not re.search(r"\b(r programming|rstudio|ggplot|tidyverse|, r,| r and )", t))}

def read_resume(file):
    name = file.name.lower(); data = file.getvalue()
    if name.endswith(".pdf"):
        from pypdf import PdfReader
        return " ".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(data)).pages)
    if name.endswith(".docx"):
        import docx
        return " ".join(p.text for p in docx.Document(io.BytesIO(data)).paragraphs)
    return data.decode("utf-8", "ignore")

def score_many(resume, jds):
    """-> list of dict(score, matched, missing) for each JD text."""
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
    rs = extract_skills(resume)
    if not jds: return []
    X = TfidfVectorizer(stop_words="english", max_features=6000, ngram_range=(1, 2)).fit_transform([resume] + list(jds))
    sims = cosine_similarity(X[0], X[1:])[0]
    out = []
    for jd, s in zip(jds, sims):
        js = extract_skills(jd); matched = sorted(rs & js); missing = sorted(js - rs)
        txt = min(float(s) * 3, 1.0)
        score = 100 * (0.65 * (len(matched) / len(js)) + 0.35 * txt) if js else 100 * txt
        out.append(dict(score=round(score), matched=matched, missing=missing))
    return out

def suggestions(missing, matched):
    tips = [f"**{m}** - {LEARN.get(m, 'Add a project or measurable achievement that proves this skill, then list it in your Skills section.')}" for m in missing[:8]]
    tips += ["Start bullets with action verbs and add numbers (revenue, % growth, hours saved, leads converted).",
             "Mirror the JD's exact keywords where they are true for you (ATS filters look for them).",
             "Put a 3-line summary at the top: role target + years + 3 strongest skills + one headline result."]
    if matched: tips.append("Lead with your strongest matches: " + ", ".join(matched[:6]) + ".")
    return tips

def top_skills(descs, n=20):
    c = Counter()
    for d in descs: c.update(extract_skills(d))
    return c.most_common(n)

def ai_review(resume, jd, api_key, model):
    import anthropic
    msg = anthropic.Anthropic(api_key=api_key).messages.create(
        model=model, max_tokens=1400,
        messages=[{"role": "user", "content":
            "You are a senior recruiter and resume coach. Compare the RESUME with the JOB DESCRIPTION. Give: 1) match verdict with a score /100, "
            "2) matched skills, 3) missing skills/experience, 4) 5 specific resume edits (rewrite weak bullets using ONLY facts present in the resume; "
            "never invent experience), 5) a 3-line tailored professional summary. Be concise, use markdown.\n\n"
            f"RESUME:\n{resume[:9000]}\n\nJOB DESCRIPTION:\n{jd[:6000]}"}])
    return "".join(b.text for b in msg.content if b.type == "text")

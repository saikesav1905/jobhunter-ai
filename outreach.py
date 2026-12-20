"""Contact discovery (legit sources) + cold-mail drafting + guarded sending."""
import csv, json, re, smtplib, ssl, urllib.parse, urllib.request
from datetime import date, datetime
from email.message import EmailMessage
from pathlib import Path
import pandas as pd

LOG = Path("outreach_log.csv")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
BAD = re.compile(r"(no-?reply|donotreply|example\.|sentry|wixpress|\.png|\.jpg)", re.I)
DAILY_CAP = 20

def emails_in_text(text):
    return sorted({e.strip(".,;:").lower() for e in EMAIL_RE.findall(text or "") if not BAD.search(e)})

def hunter_contacts(domain, api_key):
    """Hunter.io domain search (your own API key). Returns HR + management contacts with confidence scores."""
    rows = []
    for dept in ("hr", "management"):
        u = f"https://api.hunter.io/v2/domain-search?domain={urllib.parse.quote(domain)}&department={dept}&limit=10&api_key={api_key}"
        try:
            with urllib.request.urlopen(u, timeout=25) as r:
                for e in json.loads(r.read()).get("data", {}).get("emails", []):
                    rows.append(dict(email=e.get("value"), name=f"{e.get('first_name') or ''} {e.get('last_name') or ''}".strip(),
                                     position=e.get("position") or "", department=dept, confidence=e.get("confidence"), source="Hunter.io"))
        except Exception as ex:
            rows.append(dict(email="", name="", position=f"Hunter error: {ex}", department=dept, confidence=None, source="Hunter.io"))
    return pd.DataFrame(rows)

def research_links(company, domain=""):
    q = urllib.parse.quote_plus
    return {"LinkedIn recruiters": f"https://www.linkedin.com/search/results/people/?keywords={q(company + ' talent acquisition recruiter')}",
            "LinkedIn hiring managers": f"https://www.linkedin.com/search/results/people/?keywords={q(company + ' head OR director OR manager sales OR analytics')}",
            "Google: public HR email": f"https://www.google.com/search?q={q(chr(34) + company + chr(34) + ' careers@ OR hr@ OR talent@')}",
            "Careers page": f"https://www.google.com/search?q={q(company + ' careers')}"}

TEMPLATE = """Hi {first},

I'm {me}, currently {headline}. {fit}

I noticed {company} is hiring for {role}. {proof}

I've attached my resume - would you be open to a quick chat or pointing me to the right person?

Thanks,
{me}
{contact}"""

def template_email(contact, job, me, headline, fit, proof, contact_line):
    first = (contact.get("name") or "there").split(" ")[0] or "there"
    return dict(subject=f"{job.get('title', 'Opportunity')} at {job.get('company', '')} - {me}",
                body=TEMPLATE.format(first=first, me=me, headline=headline, fit=fit, company=job.get("company", "your company"),
                                     role=job.get("title", "a role"), proof=proof, contact=contact_line))

def ai_email(resume, job, contact, api_key, model):
    import anthropic
    prompt = ("Write a short, polite, personalised cold email (max 120 words) from a job seeker to a recruiter/hiring manager. "
              "Use ONLY facts that appear in the resume; never invent claims. One concrete value proposition tied to the role, one clear ask. "
              "No hype, no emojis. Return JSON with keys subject and body.\n\n"
              f"RESUME:\n{resume[:6000]}\n\nROLE: {job.get('title')} at {job.get('company')}\nJD EXCERPT: {str(job.get('desc', ''))[:2000]}\n"
              f"RECIPIENT: {contact.get('name') or 'Hiring team'} ({contact.get('position') or ''})")
    msg = anthropic.Anthropic(api_key=api_key).messages.create(model=model, max_tokens=700, messages=[{"role": "user", "content": prompt}])
    txt = "".join(b.text for b in msg.content if b.type == "text")
    m = re.search(r"\{.*\}", txt, re.S)
    return json.loads(m.group(0)) if m else dict(subject="", body=txt)

def read_log():
    return pd.read_csv(LOG) if LOG.exists() else pd.DataFrame(columns=["time", "to", "company", "role", "subject", "status"])

def append_log(**row):
    new = read_log()
    new.loc[len(new)] = {"time": datetime.now().isoformat(timespec="seconds"), **row}
    new.to_csv(LOG, index=False)

def sent_today():
    d = read_log()
    return int(d["time"].astype(str).str.startswith(str(date.today())).sum()) if not d.empty else 0

def send_email(user, app_password, to, subject, body, attachment=None, dry_run=True):
    """Guarded sender: dry-run default, daily cap, no repeat to same address, opt-out line appended."""
    log = read_log()
    if to in set(log["to"]) and not dry_run: return "SKIPPED: already contacted"
    if sent_today() >= DAILY_CAP and not dry_run: return f"BLOCKED: daily cap {DAILY_CAP} reached"
    body = body.rstrip() + "\n\n--\nIf this isn't relevant, just reply 'stop' and I won't contact you again."
    if dry_run: return "DRY-RUN OK (nothing sent)"
    msg = EmailMessage(); msg["From"], msg["To"], msg["Subject"] = user, to, subject; msg.set_content(body)
    if attachment: msg.add_attachment(attachment[1], maintype="application", subtype="octet-stream", filename=attachment[0])
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context()) as s:
        s.login(user, app_password); s.send_message(msg)
    return "SENT"

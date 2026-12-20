"""Company directory by city: bundled seed list + any MCA/ROC or other CSV you upload."""
import re
from pathlib import Path
import pandas as pd

SEED = Path(__file__).resolve().parent.parent / "data" / "seed_companies.csv"
ALIASES = {"bengaluru": ["bengaluru", "bangalore"], "kochi": ["kochi", "cochin", "ernakulam"], "chennai": ["chennai", "madras"],
           "hyderabad": ["hyderabad", "secunderabad"], "delhi": ["delhi", "gurgaon", "gurugram", "noida"], "mumbai": ["mumbai", "navi mumbai", "thane"]}
GENERIC = {"gmail.com", "yahoo.com", "yahoo.co.in", "hotmail.com", "outlook.com", "rediffmail.com", "live.com", "protonmail.com"}
COLS = {"name": ["company_name", "name", "company"], "address": ["registered_office_address", "address", "registered_address"],
        "email": ["email_addr", "email", "email_id"], "status": ["company_status", "status"], "sector": ["principal_business_activity", "sector", "industry"],
        "city": ["city", "location"], "domain": ["domain", "website"]}

def _pick(df, keys):
    low = {c.lower().strip(): c for c in df.columns}
    for k in keys:
        if k in low: return low[k]
    return None

def city_terms(city):
    c = city.lower().strip()
    for terms in ALIASES.values():
        if c in terms: return terms
    return [c]

def normalize(df, city):
    """Map arbitrary company CSV (e.g. MCA master data from data.gov.in) to our schema, filtered to the city."""
    m = {k: _pick(df, v) for k, v in COLS.items()}
    out = pd.DataFrame({"name": df[m["name"]].astype(str)}) if m["name"] else pd.DataFrame()
    if out.empty: return out
    geo = df[m["address"]].astype(str) if m["address"] else (df[m["city"]].astype(str) if m["city"] else pd.Series([""] * len(df)))
    pat = "|".join(map(re.escape, city_terms(city)))
    keep = geo.str.contains(pat, case=False, na=False)
    if m["status"]: keep &= df[m["status"]].astype(str).str.contains("active", case=False, na=False)
    out["city"] = city.title()
    out["sector"] = df[m["sector"]].astype(str) if m["sector"] else ""
    reg_email = df[m["email"]].astype(str).str.lower().str.strip() if m["email"] else pd.Series([""] * len(df))
    out["registered_email"] = reg_email.where(reg_email.str.contains("@", na=False), "")
    dom = reg_email.str.extract(r"@([\w.-]+)$")[0].fillna("")
    dom = dom.where(~dom.isin(GENERIC), "")
    if m["domain"]: dom = df[m["domain"]].astype(str).str.replace(r"^https?://(www\.)?", "", regex=True).str.strip("/").where(df[m["domain"]].notna(), dom)
    out["domain"] = dom
    return out[keep].drop_duplicates("name").reset_index(drop=True)

def directory(city, uploaded=None):
    seed = pd.read_csv(SEED)
    seed = seed[seed["city"].str.lower().isin(city_terms(city))].copy()
    seed["registered_email"] = ""
    parts = [seed[["name", "city", "sector", "domain", "registered_email"]]]
    if uploaded is not None:
        up = normalize(uploaded, city)
        if not up.empty: parts.append(up[["name", "city", "sector", "domain", "registered_email"]])
    df = pd.concat(parts).drop_duplicates("name").reset_index(drop=True)
    return df

def attach_openings(dirdf, jobs):
    if jobs is None or jobs.empty or dirdf.empty:
        dirdf["open_jobs"] = 0
        return dirdf
    names = jobs["company"].str.lower()
    dirdf["open_jobs"] = [int(names.str.contains(re.escape(n.lower().split(" ")[0]), na=False).sum()) for n in dirdf["name"]]
    return dirdf.sort_values("open_jobs", ascending=False).reset_index(drop=True)

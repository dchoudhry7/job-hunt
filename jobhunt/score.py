"""Filtering and fit scoring. Deterministic, explainable, stdlib only.

Every job gets:
  track      which of the profile's role tracks it belongs to (ai / fullstack / sde / intern)
  fit        0-100 match score against the profile
  reasons    short strings explaining the score
  verdict    "keep" or the reason it was dropped
"""
import html
import re

INDIA_PLACES = [
    "india", "bengaluru", "bangalore", "gurugram", "gurgaon", "delhi", "new delhi", "ncr", "noida",
    "hyderabad", "pune", "mumbai", "navi mumbai", "chennai", "kolkata", "ahmedabad", "jaipur",
    "chandigarh", "mohali", "kochi", "cochin", "indore", "coimbatore", "trivandrum",
    "thiruvananthapuram", "bhubaneswar", "nagpur", "lucknow", "vadodara", "mysore", "mysuru",
]
FOREIGN_ONLY = [
    "united states", "usa", "us", "uk", "eu", "u.k.", "us visa", "u.s.", "us only", "us-only", "us based", "canada", "united kingdom", "uk only",
    "europe", "emea", "eu only", "germany", "france", "spain", "netherlands", "poland", "ireland",
    "latam", "latin america", "brazil", "mexico", "argentina", "colombia", "australia", "new zealand",
    "japan", "singapore", "philippines", "south africa", "israel", "americas", "north america",
    "portugal", "italy", "sweden", "switzerland", "romania", "ukraine", "turkey", "egypt", "nigeria",
    "kenya", "pakistan", "vietnam", "indonesia", "malaysia", "korea", "china", "taiwan", "hong kong",
    "dubai", "uae", "saudi", "qatar", "denmark", "norway", "finland", "austria", "belgium", "czech",
    "estonia", "lithuania", "hungary", "greece", "bulgaria", "serbia", "croatia", "chile", "peru",
    "san francisco", "new york", "seattle", "london", "berlin", "toronto", "vancouver", "amsterdam",
    "paris", "dublin", "sydney", "tokyo", "austin", "boston", "chicago", "los angeles", "denver",
]
REMOTE_WORDS = ["remote", "work from home", "wfh", "anywhere", "worldwide", "distributed"]
JUNIOR_WORDS = ["intern", "internship", "junior", "jr", "entry level", "entry-level", "graduate", "new grad",
                "fresher", "freshers", "associate", "trainee", "early career", "campus", "university", "2025", "2026"]

# Tech vocabulary used to find skills a posting asks for that the profile lacks.
TECH_VOCAB = [
    "python", "java", "javascript", "typescript", "go", "golang", "rust", "c++", "c#", "scala", "kotlin", "swift",
    "ruby", "php", "sql", "nosql", "react", "next.js", "vue", "angular", "svelte", "node.js", "express", "nestjs",
    "django", "flask", "fastapi", "spring", "spring boot", ".net", "graphql", "rest", "grpc", "redux", "tailwind",
    "html", "css", "webpack", "vite", "jest", "cypress", "playwright", "docker", "kubernetes", "terraform", "aws",
    "azure", "gcp", "linux", "ci/cd", "kafka", "rabbitmq", "redis", "postgresql", "postgres", "mysql", "mongodb",
    "elasticsearch", "spark", "hadoop", "airflow", "dbt", "snowflake", "bigquery", "pandas", "numpy",
    "scikit-learn", "pytorch", "tensorflow", "keras", "jax", "hugging face", "transformers", "langchain",
    "langgraph", "llamaindex", "llm", "llms", "rag", "vector database", "pinecone", "weaviate", "chromadb",
    "faiss", "embeddings", "fine-tuning", "rlhf", "nlp", "computer vision", "opencv", "mlops", "mlflow",
    "kubeflow", "sagemaker", "vertex ai", "openai", "prompt engineering", "agents", "generative ai",
    "microservices", "distributed systems", "system design", "data structures", "algorithms", "git",
    "figma", "react native", "flutter", "android", "ios", "solidity", "blockchain", "cuda", "triton",
]


def strip_html(s):
    if not s:
        return ""
    s = re.sub(r"(?is)<(script|style).*?</\1>", " ", s)
    s = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</div>|</h\d>", "\n", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t\r\f\v]+", " ", s)
    s = re.sub(r"\n\s*\n+", "\n", s)
    return s.strip()


def _kw_re(kw):
    kw = kw.strip().lower()
    return re.compile(r"(?<![a-z0-9])" + re.escape(kw) + r"(?![a-z0-9])")


_cache = {}


def has(text, kw):
    r = _cache.get(kw)
    if r is None:
        r = _cache[kw] = _kw_re(kw)
    return r.search(text) is not None


def find_track(title, profile):
    t = title.lower()
    tracks = profile.get("tracks", {})
    if "intern" in tracks and any(has(t, k) for k in tracks["intern"]["title_keywords"]):
        others = [k for n, tr in tracks.items() if n != "intern" for k in tr["title_keywords"]]
        return "intern" if any(has(t, k) for k in others + TECH_WORDS) else None
    for name in ("ai", "fullstack", "sde"):
        if name in tracks and any(has(t, k) for k in tracks[name]["title_keywords"]):
            return name
    for name, tr in tracks.items():
        if any(has(t, k) for k in tr["title_keywords"]):
            return name
    return None


LEVEL_RE = re.compile(r"(?<![a-z0-9])(?:(?:engineer|developer|sde|scientist|swe|mts)[\s,\-]*(?:ii|iii|iv|v|[2-9])|p[2-9]|l[3-9]|e[4-9]|ic[3-9])(?![a-z0-9])")
TECH_WORDS = ["engineer", "engineering", "developer", "software", "sde", "swe", "ml", "ai", "data science", "machine learning",
              "programming", "web", "frontend", "front end", "backend", "back end", "full stack", "fullstack", "react", "python",
              "research engineer", "technology", "tech", "it", "computer science", "llm", "genai", "cloud"]


def excluded_title(title, profile):
    t = title.lower()
    if LEVEL_RE.search(t):
        return "level"
    for kw in profile.get("exclude_title_keywords", []):
        kw = kw.strip()
        if kw and has(t, kw):
            # "intern" tracks keep "Software Engineer Intern II"-style titles only when clearly intern
            return kw
    return None


def classify_location(loc_text, remote_flag, profile):
    """Return (bucket, points). bucket: india | india-remote | remote-global | remote-unclear | reject."""
    l = (loc_text or "").lower()
    in_india = any(has(l, p) for p in INDIA_PLACES)
    remote = bool(remote_flag) or any(has(l, w) for w in REMOTE_WORDS)
    locs = profile.get("locations", {})
    if in_india:
        if remote:
            return "india-remote", 10
        home = (locs.get("home_city") or "").lower()
        if home and (home in l or (home == "delhi" and any(x in l for x in ["gurugram", "gurgaon", "noida", "ncr"]))):
            return "india", 10
        return "india", 9
    if not locs.get("remote_ok", True):
        return "reject", 0
    foreign = [f for f in FOREIGN_ONLY if has(l, f)]
    if remote and not foreign:
        if any(has(l, w) for w in ["worldwide", "anywhere", "global", "asia", "apac"]):
            return "remote-global", 8
        return "remote-unclear", 5
    if not l.strip() and remote_flag is None:
        return "remote-unclear", 3
    return "reject", 0


_NUM = r"(\d+(?:[.,]\d+)*)"


def _f(x):
    return float(x.replace(",", ""))


def parse_salary_text(text, fx):
    """Best-effort salary extraction. Returns (min_inr_year, max_inr_year, period, raw) or None."""
    if not text:
        return None
    t = text.lower().replace("₹", "inr ").replace("rs.", "inr ").replace("₹", "inr ")
    # Lakhs per annum: "8-12 LPA", "8 to 12 lakhs"
    m = re.search(_NUM + r"\s*(?:-|to|–|—)\s*" + _NUM + r"\s*(?:lpa|lakhs?|lacs?|l\.p\.a)", t)
    if m:
        return _f(m.group(1)) * 1e5, _f(m.group(2)) * 1e5, "year", m.group(0)
    m = re.search(_NUM + r"\s*(?:lpa|lakhs? per annum|lacs? per annum|l\.p\.a)", t)
    if m:
        v = _f(m.group(1)) * 1e5
        return v, v, "year", m.group(0)
    # INR monthly stipend: "INR 30,000/month", "30000 per month"
    m = re.search(r"inr\s*" + _NUM + r"(?:\s*(?:-|to|–)\s*(?:inr\s*)?" + _NUM + r")?\s*(?:/|per)\s*(?:month|mo)", t)
    if m:
        lo = _f(m.group(1)); hi = _f(m.group(2)) if m.group(2) else lo
        return lo * 12, hi * 12, "month", m.group(0)
    m = re.search(r"inr\s*" + _NUM + r"(?:\s*(?:-|to|–)\s*(?:inr\s*)?" + _NUM + r")?", t)
    if m:
        lo = _f(m.group(1)); hi = _f(m.group(2)) if m.group(2) else lo
        if lo >= 100000:
            return lo, hi, "year", m.group(0)
    # Foreign currency: "$60k - $80k", "USD 50,000", "€40k", "$35/hr"
    cur_map = {"$": "USD", "usd": "USD", "€": "EUR", "eur": "EUR", "£": "GBP", "gbp": "GBP"}
    m = re.search(r"(\$|usd|€|eur|£|gbp)\s*" + _NUM + r"\s*(k)?(?:\s*(?:-|to|–|—)\s*(?:\$|usd|€|eur|£|gbp)?\s*" + _NUM + r"\s*(k)?)?\s*(/\s*(?:hr|hour)|per hour|an hour)?", t)
    if m:
        rate = fx.get(cur_map[m.group(1)], 88)
        lo = _f(m.group(2)) * (1000 if m.group(3) else 1)
        hi = _f(m.group(4)) * (1000 if (m.group(5) or m.group(3)) else 1) if m.group(4) else lo
        if m.group(6):
            lo, hi = lo * 2000, hi * 2000
        if hi < 1000:  # "$5" noise
            return None
        return lo * rate, hi * rate, "year", m.group(0)
    return None


def structured_salary(lo, hi, currency, period, fx):
    if not lo and not hi:
        return None
    lo = float(lo or hi); hi = float(hi or lo)
    rate = 1 if (currency or "").upper() == "INR" else fx.get((currency or "USD").upper(), 88)
    mult = {"month": 12, "monthly": 12, "hour": 2000, "hourly": 2000, "week": 52}.get((period or "year").lower(), 1)
    return lo * rate * mult, hi * rate * mult, "year", f"{currency or 'USD'} {int(lo):,}-{int(hi):,}/{period or 'year'}"


def years_required(text):
    """Smallest 'N+ years' / 'N-M years' experience requirement found, or None."""
    t = text.lower()
    found = []
    for m in re.finditer(r"(\d{1,2})\s*(?:\+|plus)?\s*(?:-|to|–)?\s*(\d{1,2})?\s*\+?\s*(?:years?|yrs?)\b(?:\s+of)?(?:\s+\w+){0,4}\s+(?:experience|exp)", t):
        found.append(int(m.group(1)))
    for m in re.finditer(r"(?:minimum|min\.?|at least)\s+(?:of\s+)?(\d{1,2})\s*(?:years?|yrs?)", t):
        found.append(int(m.group(1)))
    for m in re.finditer(r"(\d{1,2})\s*(?:\+|plus|(?:-|to|–)\s*\d{1,2})\s*(?:years?|yrs?)", t[:200]):
        found.append(int(m.group(1)))
    found = [f for f in found if f < 25]
    return min(found) if found else None


def score_job(job, profile):
    """Mutates job with track/fit/reasons/verdict and returns it."""
    title = job.get("title", "")
    desc = job.get("description", "") or ""
    text = (title + "\n" + desc).lower()
    reasons = []
    fx = profile.get("pay", {}).get("fx_to_inr", {"USD": 88})

    for c in profile.get("skip_companies", []):
        if c.lower() == (job.get("company") or "").lower():
            job["verdict"] = "skipped company"; return job

    track = find_track(title, profile)
    if not track:
        job["verdict"] = "not a target role"; return job
    ex = excluded_title(title, profile)
    if ex and not (track == "intern" and ex in ("ii", "iii", "iv")):
        job["verdict"] = f"title: {ex}"; return job
    job["track"] = track

    bucket, loc_pts = classify_location(job.get("location", ""), job.get("remote"), profile)
    if bucket == "reject":
        job["verdict"] = "location"; return job
    job["location_bucket"] = bucket

    # Experience
    yrs = years_required(title + "\n" + desc)
    max_y = profile.get("max_years_required", 2)
    is_junior = any(has(title.lower(), w) for w in JUNIOR_WORDS)
    if yrs is not None and yrs > max_y + 1 and not is_junior:
        job["verdict"] = f"needs {yrs}+ yrs"; return job
    if yrs is None:
        exp_pts = 15 if is_junior else 11
    elif yrs <= max_y:
        exp_pts = 15
        reasons.append(f"asks {yrs} yrs" if yrs else "no experience bar")
    else:
        exp_pts = 5
        reasons.append(f"asks {yrs} yrs (stretch)")
    job["years_required"] = yrs

    # Pay
    pay = profile.get("pay", {})
    sal = job.get("_salary") or parse_salary_text(job.get("salary_text", "") or "", fx) or parse_salary_text(desc[:6000], fx)
    job.pop("_salary", None)
    good_payer = any(g.lower() == (job.get("company") or "").lower() for g in profile.get("good_payers", []))
    if sal:
        lo, hi, _, raw = sal
        job["salary_min_lpa"] = round(lo / 1e5, 1)
        job["salary_max_lpa"] = round(hi / 1e5, 1)
        job["salary_text"] = " ".join((job.get("salary_text") or raw).split())
        if track == "intern":
            monthly_hi = hi / 12
            floor = pay.get("intern_min_monthly_inr", 25000)
            if monthly_hi < floor:
                job["verdict"] = f"stipend below {floor}"; return job
            job["pay_status"] = "ok"; pay_pts = 10
        else:
            if hi / 1e5 < pay.get("min_lpa", 8):
                job["verdict"] = f"pay below {pay.get('min_lpa', 8)} LPA"; return job
            job["pay_status"] = "ok"; pay_pts = 10
            if lo / 1e5 >= 2 * pay.get("min_lpa", 8):
                reasons.append("pays well")
    else:
        job["pay_status"] = "good-payer" if good_payer else "unknown"
        pay_pts = 7 if good_payer else 3

    # Title/track match
    title_pts = 20

    # Skills
    core = [s.lower() for s in profile.get("skills", {}).get("core", [])]
    sec = [s.lower() for s in profile.get("skills", {}).get("secondary", [])]
    hits_core = [s for s in core if has(text, s)]
    hits_sec = [s for s in sec if has(text, s)]
    mine = set(core) | set(sec)
    wanted = [s for s in TECH_VOCAB if has(text, s)]
    missing = [s for s in wanted if s not in mine and not any(s in m or m in s for m in mine)]
    weighted = 2 * len(hits_core) + len(hits_sec)
    breadth = min(1.0, weighted / 10)
    coverage = (len(hits_core) + len(hits_sec)) / max(1, len(hits_core) + len(hits_sec) + len(missing))
    skill_pts = round(40 * (0.55 * breadth + 0.45 * coverage))
    if not desc.strip():
        skill_pts = 18  # no description to judge; neutral
        reasons.append("no description yet")

    fit = title_pts + skill_pts + exp_pts + loc_pts + pay_pts
    if any(has(text[:300], w) for w in ("contract", "freelance", "part-time", "part time", "hourly")) or \
            any(w in (job.get("employment_type") or "").lower() for w in ("contract", "freelance", "part")):
        fit -= 8
        reasons.append("contract / freelance")
        job["contract"] = True
    fit = max(0, min(100, fit + (5 if job.get("posted_days_ago") is not None and job["posted_days_ago"] <= 1 else 0)))
    job["fit"] = int(fit)
    job["matched_skills"] = (hits_core + hits_sec)[:15]
    job["missing_skills"] = missing[:10]
    if hits_core:
        reasons.insert(0, "matches " + ", ".join(hits_core[:4]))
    if missing:
        reasons.append("gaps: " + ", ".join(missing[:3]))
    if bucket == "remote-unclear":
        reasons.append("remote: check country eligibility")
    job["reasons"] = reasons
    job["verdict"] = "keep"
    return job


# ------------------------------------------------------------------ reply chance
# Heuristic odds of hearing back (any reply: assessment, call, interview or rejection
# with a human touch). Transparent on purpose: every point has a reason string.
CHANNEL = {
    "wellfound": (12, "founder-run startup board"), "y combinator": (12, "YC startup, founders often reply"),
    "work at a startup": (12, "YC startup, founders often reply"), "instahyre": (10, "recruiter-curated board"),
    "cutshort": (9, "startup board, quick responses"), "internshala": (8, "intern board with high reply rates"),
    "hirist": (5, "tech-only board"), "linkedin": (0, "LinkedIn: many applicants"),
    "naukri": (-5, "Naukri: very high volume"), "indeed": (-5, "Indeed: very high volume"),
    "foundit": (-6, "Foundit: high volume"), "shine": (-6, "high-volume board"), "glassdoor": (-3, "aggregator"),
}
GLOBAL_BOARDS = {"remoteok", "weworkremotely", "remotive", "jobicy", "working nomads", "himalayas"}
URGENT = ["immediate joiner", "immediate joining", "join immediately", "urgent", "urgently", "actively hiring",
          "hiring now", "immediate start", "early joiners"]


def reply_chance(job, profile, observed=None):
    src = (job.get("source") or "").lower()
    pts, why = 22, []
    if src.endswith(" careers"):
        pts += 6; why.append("+ direct on company careers site")
    else:
        for k, (p, w) in CHANNEL.items():
            if k in src:
                pts += p; why.append(("+ " if p >= 0 else "- ") + w); break
        else:
            if src in GLOBAL_BOARDS:
                if job.get("location_bucket") == "india-remote":
                    pts -= 2; why.append("- remote board, India-only pool")
                else:
                    pts -= 8; why.append("- worldwide remote pool, heavy competition")
    if job.get("easy_apply"):
        pts -= 5; why.append("- one-click apply floods the inbox")
    d = job.get("posted_days_ago")
    if d is None:
        d = days_since(job.get("first_seen"))
    if d is not None:
        if d <= 1: pts += 12; why.append("+ posted in the last 24h (apply early)")
        elif d <= 3: pts += 8; why.append("+ posted in the last 3 days")
        elif d <= 7: pts += 3
        elif d <= 14: pts -= 3; why.append("- over a week old")
        else: pts -= 10; why.append("- 2+ weeks old, likely shortlisted already")
    n = job.get("applicants")
    if isinstance(n, int):
        if n < 25: pts += 8; why.append(f"+ only {n} applicants")
        elif n < 100: pts += 2
        elif n < 200: pts -= 4; why.append(f"- {n} applicants")
        else: pts -= 10; why.append(f"- {n}+ applicants")
    fit = job.get("claude_fit") if job.get("claude_fit") is not None else job.get("fit", 60)
    pts += round((fit - 70) * 0.4)
    if fit >= 85: why.append("+ strong fit for the role")
    elif fit < 60: why.append("- weak fit, likely screened out")
    text = (job.get("description") or "").lower()
    if any(u in text for u in URGENT):
        pts += 5; why.append("+ urgent / immediate joiner")
    if job.get("track") == "intern":
        pts += 4
    if any(g.lower() == (job.get("company") or "").lower() for g in profile.get("good_payers", [])[:12]):
        pts -= 3; why.append("- big brand, huge applicant volume")
    if job.get("referral"):
        pts += 15; why.append("+ referral")
    heuristic = max(5, min(85, pts))
    if observed:
        key = "careers" if src.endswith(" careers") else src
        rate = observed.get(key)
        if rate is not None:
            heuristic = round(0.5 * heuristic + 0.5 * rate)
            why.append(f"~ your own reply rate on this source: {rate}%")
    job["reply"] = int(heuristic)
    job["reply_label"] = "High" if heuristic >= 45 else "Medium" if heuristic >= 28 else "Low"
    job["reply_reasons"] = why[:6]
    return job


def days_since(iso):
    import datetime as _dt
    try:
        return (_dt.date.today() - _dt.date.fromisoformat(iso[:10])).days
    except Exception:
        return None


def observed_reply_rates(jobs, min_apps=5):
    """Per-source reply rate (%) from the user's own tracked applications."""
    apps, replies = {}, {}
    for j in jobs:
        if not j.get("applied_on"):
            continue
        src = (j.get("source") or "").lower()
        key = "careers" if src.endswith(" careers") else src
        apps[key] = apps.get(key, 0) + 1
        if j.get("status") in ("assessment", "interview", "offer", "rejected"):
            replies[key] = replies.get(key, 0) + 1
    return {k: round(100 * replies.get(k, 0) / n) for k, n in apps.items() if n >= min_apps}

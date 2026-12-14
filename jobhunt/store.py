"""jobs.json / runs.json storage with cross-source de-duplication."""
import datetime as dt
import hashlib
import re
import urllib.parse

from .config import JOBS_FILE, RUNS_FILE, load_json, save_json

STATUSES = ["new", "shortlisted", "tailored", "applied", "assessment", "interview", "offer", "rejected", "ghosted", "archived"]


def today():
    return dt.date.today().isoformat()


def norm_url(u):
    try:
        p = urllib.parse.urlsplit(u.strip())
        q = urllib.parse.parse_qsl(p.query)
        q = [(k, v) for k, v in q if not k.lower().startswith(("utm_", "ref", "source", "src", "trk", "gh_src"))]
        return urllib.parse.urlunsplit((p.scheme.lower(), p.netloc.lower().replace("www.", ""), p.path.rstrip("/"), urllib.parse.urlencode(q), ""))
    except Exception:
        return u


def norm_key(company, title):
    c = re.sub(r"[^a-z0-9]", "", (company or "").lower())
    c = re.sub(r"(privatelimited|pvtltd|limited|ltd|inc|llc|technologies|technology|labs)$", "", c)
    t = re.sub(r"\(.*?\)|[^a-z0-9 ]", " ", (title or "").lower())
    t = " ".join(t.split())
    return f"{c}|{t}"


def job_id(job):
    return hashlib.sha1(norm_key(job.get("company"), job.get("title")).encode()).hexdigest()[:10]


def load_jobs():
    return load_json(JOBS_FILE, {}) or {}


def save_jobs(jobs):
    save_json(JOBS_FILE, jobs)


def load_runs():
    return load_json(RUNS_FILE, []) or []


def save_runs(runs):
    save_json(RUNS_FILE, runs[-400:])


def days_ago(iso):
    if not iso:
        return None
    try:
        return (dt.date.today() - dt.date.fromisoformat(iso[:10])).days
    except Exception:
        return None


def merge(jobs, new_jobs):
    """Insert or refresh jobs. Returns list of ids that were newly added."""
    added = []
    by_url = {norm_url(j.get("url", "")): k for k, j in jobs.items() if j.get("url")}
    for j in new_jobs:
        jid = job_id(j)
        existing_id = jid if jid in jobs else by_url.get(norm_url(j.get("url", "")))
        if existing_id:
            old = jobs[existing_id]
            old["last_seen"] = today()
            srcs = set(old.get("sources", [old.get("source")]))
            srcs.add(j.get("source"))
            old["sources"] = sorted(s for s in srcs if s)
            for f in ("description", "salary_text", "salary_min_lpa", "salary_max_lpa", "posted_at"):
                if j.get(f) and not old.get(f):
                    old[f] = j[f]
            continue
        j["id"] = jid
        j["first_seen"] = today()
        j["last_seen"] = today()
        j["status"] = "new"
        j["sources"] = [j.get("source")]
        j["description"] = (j.get("description") or "")[:8000]
        jobs[jid] = j
        by_url[norm_url(j.get("url", ""))] = jid
        added.append(jid)
    return added

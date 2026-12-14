"""Job sources with free, public, no-auth APIs.

Each fetcher returns a list of normalized dicts:
  source, title, company, url, location, remote (bool|None), posted_at (ISO date or ""),
  description (plain text), salary_text, _salary (tuple|None), employment_type

Boards that have no public API (Naukri, LinkedIn, Wellfound, Instahyre, Cutshort, Internshala...)
are searched by Claude in the /job-hunt skill and added with `python -m jobhunt add`.
"""
import concurrent.futures as cf
import datetime as dt
import html
import json
import re
import urllib.parse
import urllib.request

from .score import INDIA_PLACES, strip_html, structured_salary, find_track, excluded_title, classify_location

UA = {"User-Agent": "job-hunt/1.0 (open-source personal job search tool)", "Accept": "application/json"}
TIMEOUT = 30


def _get(url, raw=False):
    headers = dict(UA, Accept="text/html,application/xhtml+xml,application/xml") if raw else UA
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        body = r.read()
    return body.decode("utf-8", "replace") if raw else json.loads(body)


def _iso(v):
    if v in (None, "", 0):
        return ""
    try:
        if isinstance(v, (int, float)) or (isinstance(v, str) and v.isdigit()):
            v = float(v)
            if v > 1e11:
                v /= 1000
            return dt.datetime.fromtimestamp(v, dt.timezone.utc).date().isoformat()
        return dt.datetime.fromisoformat(str(v).replace("Z", "+00:00")).date().isoformat()
    except Exception:
        try:
            from email.utils import parsedate_to_datetime
            return parsedate_to_datetime(v).date().isoformat()
        except Exception:
            return ""


def _pre(title, loc, remote, profile):
    """Cheap prefilter before fetching full details."""
    if not find_track(title, profile):
        return False
    ex = excluded_title(title, profile)
    if ex and ex not in ("ii", "iii", "iv"):
        return False
    return classify_location(loc, remote, profile)[0] != "reject"


# ---------------------------------------------------------------- remote boards

def remotive(profile):
    out = []
    for cat in ("software-dev", "data", "ai-ml"):
        try:
            data = _get(f"https://remotive.com/api/remote-jobs?category={cat}")
        except Exception:
            continue
        for j in data.get("jobs", []):
            out.append(dict(source="Remotive", title=j.get("title", ""), company=j.get("company_name", ""),
                            url=j.get("url", ""), location=j.get("candidate_required_location", "") + " remote",
                            remote=True, posted_at=_iso(j.get("publication_date")),
                            description=strip_html(j.get("description", "")), salary_text=j.get("salary", ""),
                            employment_type=j.get("job_type", "")))
    return out


def remoteok(profile):
    data = _get("https://remoteok.com/api")
    out = []
    for j in data[1:]:
        sal = structured_salary(j.get("salary_min"), j.get("salary_max"), "USD", "year",
                                profile["pay"]["fx_to_inr"]) if j.get("salary_max") else None
        out.append(dict(source="RemoteOK", title=j.get("position", ""), company=j.get("company", ""),
                        url=j.get("url", ""), location=(j.get("location") or "") + " remote", remote=True,
                        posted_at=_iso(j.get("date")), description=strip_html(j.get("description", "")),
                        salary_text="", _salary=sal, employment_type=""))
    return out


def himalayas(profile):
    queries = profile.get("search", {}).get("himalayas_queries", ["software engineer"])
    urls = []
    for q in queries:
        qq = urllib.parse.quote(q)
        urls += [f"https://himalayas.app/jobs/api/search?q={qq}&country=India",
                 f"https://himalayas.app/jobs/api/search?q={qq}&worldwide=true"]
    out, seen = [], set()

    def one(u):
        try:
            return _get(u).get("jobs", [])
        except Exception:
            return []
    with cf.ThreadPoolExecutor(6) as ex:
        for jobs in ex.map(one, urls):
            for j in jobs:
                key = (j.get("companyName"), j.get("title"))
                if key in seen:
                    continue
                seen.add(key)
                restr = j.get("locationRestrictions") or []
                loc = ", ".join(restr) if restr else "Worldwide"
                sal = structured_salary(j.get("minSalary"), j.get("maxSalary"), j.get("currency") or "USD",
                                        {"annual": "year", "monthly": "month", "hourly": "hour"}.get(j.get("salaryPeriod"), "year"),
                                        profile["pay"]["fx_to_inr"]) if j.get("maxSalary") or j.get("minSalary") else None
                out.append(dict(source="Himalayas", title=j.get("title", ""), company=j.get("companyName", ""),
                                url=j.get("applicationLink") or j.get("guid", ""), location=loc + " remote", remote=True,
                                posted_at=_iso(j.get("pubDate")), description=strip_html(j.get("description", "")),
                                salary_text="", _salary=sal, employment_type=j.get("employmentType", "")))
    return out


def jobicy(profile):
    out = []
    for tag in ("python", "react", "javascript", "machine-learning", "ai", "full-stack", "frontend"):
        try:
            data = _get(f"https://jobicy.com/api/jobs?count=50&tag={tag}")
        except Exception:
            continue
        for j in data.get("jobs", []):
            sal = structured_salary(j.get("annualSalaryMin") or j.get("salaryMin"), j.get("annualSalaryMax") or j.get("salaryMax"),
                                    j.get("salaryCurrency") or "USD", "year", profile["pay"]["fx_to_inr"]) \
                if (j.get("annualSalaryMax") or j.get("salaryMax")) else None
            out.append(dict(source="Jobicy", title=html.unescape(j.get("jobTitle", "")), company=j.get("companyName", ""),
                            url=j.get("url", ""), location=(j.get("jobGeo") or "") + " remote", remote=True,
                            posted_at=_iso(j.get("pubDate")), description=strip_html(j.get("jobDescription") or j.get("jobExcerpt", "")),
                            salary_text="", _salary=sal, employment_type=", ".join(j.get("jobType") or [])))
    return out


def weworkremotely(profile):
    x = _get("https://weworkremotely.com/categories/remote-programming-jobs.rss", raw=True)
    out = []
    for item in re.findall(r"<item>(.*?)</item>", x, re.S):
        def tag(n):
            m = re.search(rf"<{n}>(.*?)</{n}>", item, re.S)
            return html.unescape(m.group(1).strip()) if m else ""
        t = tag("title")
        company, _, title = t.partition(": ")
        out.append(dict(source="WeWorkRemotely", title=title or t, company=company if title else "",
                        url=tag("link") or tag("guid"), location=tag("region") + " remote", remote=True,
                        posted_at=_iso(tag("pubDate")), description=strip_html(tag("description")),
                        salary_text="", employment_type=tag("type")))
    return out


def workingnomads(profile):
    data = _get("https://www.workingnomads.com/api/exposed_jobs/")
    out = []
    for j in data:
        if (j.get("category_name") or "").lower() not in ("development", "data science", "data", "machine learning"):
            continue
        out.append(dict(source="Working Nomads", title=j.get("title", ""), company=j.get("company_name", ""),
                        url=j.get("url", ""), location=(j.get("location") or "") + " remote", remote=True,
                        posted_at=_iso(j.get("pub_date")), description=strip_html(j.get("description", "")),
                        salary_text="", employment_type=""))
    return out


def ycombinator(profile):
    """Y Combinator startup jobs (ycombinator.com/jobs is public; robots.txt allows it)."""
    pages = ["role/software-engineer/india", "role/software-engineer/remote", "location/india", "location/remote",
             "role/software-engineer/bengaluru", "role/software-engineer/new-delhi",
             "role/software-engineer/gurugram", "location/bengaluru", "location/gurugram", "location/new-delhi", "location/noida"]
    out, seen = [], set()
    for pg in pages:
        try:
            body = _get(f"https://www.ycombinator.com/jobs/{pg}", raw=True)
            m = re.search(r'data-page="([^"]+)"', body)
            posts = json.loads(html.unescape(m.group(1)))["props"].get("jobPostings", []) if m else []
        except Exception:
            continue
        for j in posts:
            if j.get("id") in seen:
                continue
            seen.add(j.get("id"))
            ago = re.match(r"(\d+)\s*(day|hour|minute|month|week)", j.get("createdAt") or "")
            posted = ""
            if ago:
                n, unit = int(ago.group(1)), ago.group(2)
                days = {"minute": 0, "hour": 0, "day": n, "week": 7 * n, "month": 30 * n}[unit]
                posted = (dt.date.today() - dt.timedelta(days=days)).isoformat()
            desc = (f"{j.get('companyName')} ({j.get('companyBatchName')}): {j.get('companyOneLiner', '')}\n"
                    f"Role: {j.get('prettyRole', '')}. Type: {j.get('type', '')}. Experience: {j.get('minExperience') or 'any'}. "
                    f"Visa: {j.get('visa') or 'n/a'}. Skills: {', '.join(s.get('name', s) if isinstance(s, dict) else str(s) for s in j.get('skills') or [])}")
            loc = j.get("location", "")
            visa = (j.get("visa") or "").lower()
            if "only" in visa and "not" not in visa and not any(c in loc.lower() for c in INDIA_PLACES):
                loc += " (US visa required)"
            out.append(dict(source="Y Combinator", title=j.get("title", ""), company=j.get("companyName", ""),
                            url="https://www.ycombinator.com" + j.get("url", ""), location=loc, remote=None,
                            posted_at=posted, description=desc, salary_text=j.get("salaryRange", ""),
                            employment_type=j.get("type", "")))
    # List pages carry no description: read the full posting for the few that pass the cheap filters.
    picks = [o for o in out if _pre(o["title"], o["location"], None, profile)][:40]

    def detail(o):
        try:
            t = strip_html(_get(o["url"], raw=True))
            i = t.find("About the role")
            o["description"] += "\n" + t[i if i >= 0 else 0:][:6000]
        except Exception:
            pass
    with cf.ThreadPoolExecutor(6) as ex:
        list(ex.map(detail, picks))
    return out


# ---------------------------------------------------------------- company career boards

def greenhouse(company, profile):
    tok = company["token"]
    data = _get(f"https://boards-api.greenhouse.io/v1/boards/{tok}/jobs")
    picks = [j for j in data.get("jobs", []) if _pre(j.get("title", ""), (j.get("location") or {}).get("name", ""), None, profile)]
    out = []
    for j in picks[:40]:
        try:
            d = _get(f"https://boards-api.greenhouse.io/v1/boards/{tok}/jobs/{j['id']}")
            desc = strip_html(html.unescape(d.get("content", "")))
        except Exception:
            desc = ""
        loc = (j.get("location") or {}).get("name", "")
        out.append(dict(source=f"{company['name']} careers", title=j.get("title", ""), company=company["name"],
                        url=j.get("absolute_url", ""), location=loc, remote=None,
                        posted_at=_iso(j.get("first_published") or j.get("updated_at")), description=desc,
                        salary_text="", employment_type=""))
    return out


def lever(company, profile):
    data = _get(f"https://api.lever.co/v0/postings/{company['token']}?mode=json")
    out = []
    for j in data:
        cats = j.get("categories") or {}
        loc = cats.get("location", "") or ", ".join(cats.get("allLocations") or [])
        remote = (j.get("workplaceType") or "").lower() == "remote"
        if not _pre(j.get("text", ""), loc + (" remote" if remote else ""), remote or None, profile):
            continue
        desc = "\n".join([j.get("descriptionPlain", "")] +
                         [l.get("text", "") + "\n" + strip_html(l.get("content", "")) for l in j.get("lists") or []] +
                         [j.get("additionalPlain", "")])
        sr = j.get("salaryRange") or {}
        sal = structured_salary(sr.get("min"), sr.get("max"), sr.get("currency"),
                                {"per-year-salary": "year", "per-month-salary": "month", "per-hour-wage": "hour"}.get(sr.get("interval"), "year"),
                                profile["pay"]["fx_to_inr"]) if sr.get("max") else None
        out.append(dict(source=f"{company['name']} careers", title=j.get("text", ""), company=company["name"],
                        url=j.get("hostedUrl", ""), location=loc + (" (remote)" if remote else ""), remote=remote or None,
                        posted_at=_iso(j.get("createdAt")), description=desc, salary_text="", _salary=sal,
                        employment_type=cats.get("commitment", "")))
    return out


def ashby(company, profile):
    data = _get(f"https://api.ashbyhq.com/posting-api/job-board/{company['token']}?includeCompensation=true")
    out = []
    for j in data.get("jobs", []):
        locs = [j.get("location") or ""] + [s.get("location", "") for s in j.get("secondaryLocations") or []]
        loc = ", ".join(l for l in locs if l)
        addr = ((j.get("address") or {}).get("postalAddress") or {}).get("addressCountry", "")
        if addr and addr.lower() not in loc.lower():
            loc += f", {addr}"
        remote = bool(j.get("isRemote"))
        if not _pre(j.get("title", ""), loc + (" remote" if remote else ""), remote or None, profile):
            continue
        comp = j.get("compensation") or {}
        sal_txt = comp.get("scrapeableCompensationSalarySummary") or comp.get("compensationTierSummary") or ""
        out.append(dict(source=f"{company['name']} careers", title=j.get("title", ""), company=company["name"],
                        url=j.get("jobUrl", ""), location=loc + (" (remote)" if remote else ""), remote=remote or None,
                        posted_at=_iso(j.get("publishedAt")), description=j.get("descriptionPlain", "") or strip_html(j.get("descriptionHtml", "")),
                        salary_text=sal_txt, employment_type=j.get("employmentType", "")))
    return out


BOARDS = {"Remotive": remotive, "RemoteOK": remoteok, "Himalayas": himalayas, "Jobicy": jobicy,
          "WeWorkRemotely": weworkremotely, "Working Nomads": workingnomads,
          "Y Combinator": ycombinator}
ATS = {"greenhouse": greenhouse, "lever": lever, "ashby": ashby}


def fetch_all(profile, companies, only=None, log=print):
    """Run every source in parallel. Returns (jobs, per_source_counts, errors)."""
    tasks = {}
    for name, fn in BOARDS.items():
        if not only or name.lower() in only:
            tasks[name] = (fn, (profile,))
    for c in companies:
        if not only or c["name"].lower() in only or "companies" in only:
            tasks[f"{c['name']} careers"] = (ATS[c["ats"]], (c, profile))
    jobs, counts, errors = [], {}, {}
    with cf.ThreadPoolExecutor(12) as ex:
        futs = {ex.submit(fn, *args): name for name, (fn, args) in tasks.items()}
        for f in cf.as_completed(futs):
            name = futs[f]
            try:
                got = f.result()
                counts[name] = len(got)
                jobs += got
            except Exception as e:
                errors[name] = str(e)[:120]
                log(f"  ! {name}: {str(e)[:80]}")
    return jobs, counts, errors

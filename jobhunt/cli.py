"""Command line: python -m jobhunt <command>

  fetch                 pull every API source, filter + score, merge into data/jobs.json
  add FILE.json         add jobs Claude found on boards without an API (same fields as below)
  top [--n N] [--new] [--min-fit F] [--status S]   compact JSON list for review
  show ID               full job record (description included)
  update ID key=value…  set fields (status, claude_fit, claude_notes, notes, applied_on…)
  rescore               re-score every stored job against the current profile
  tailor-init ID        make output/<company_role>/ with job.md + resume.json to edit
  render KIND FILE      KIND = resume | cover ; FILE = json ; writes .html + .pdf next to it
  report                write today's markdown report to output/reports/
  stats                 JSON stats used by the dashboard
  serve [--port P] [--no-open]   start the dashboard on http://localhost:P
  check-company ATS TOKEN        test a Greenhouse/Lever/Ashby board before adding it
"""
import argparse
import datetime as dt
import json
import re
import shutil
import sys
import time

from . import sources
from .config import DATA, ME, OUTPUT, ROOT, load_companies, load_json, load_profile, save_json
from .score import observed_reply_rates, reply_chance, score_job, strip_html
from .store import STATUSES, days_ago, load_jobs, load_runs, merge, save_jobs, save_runs, today

MAX_AGE_DAYS = 30
TERMINAL = {"applied", "assessment", "interview", "offer", "rejected", "ghosted", "archived"}


def _out(obj):
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(obj, ensure_ascii=False, indent=1))


def _prep(j):
    j["posted_days_ago"] = days_ago(j.get("posted_at"))
    j["description"] = strip_html(j.get("description") or "") if "<" in (j.get("description") or "") else (j.get("description") or "")
    return j


def refresh_replies(jobs, profile):
    obs = observed_reply_rates(list(jobs.values()))
    for j in jobs.values():
        j["posted_days_ago"] = days_ago(j.get("posted_at"))
        reply_chance(j, profile, obs)


def display_fit(j):
    return j.get("claude_fit") if j.get("claude_fit") is not None else j.get("fit", 0)


def cmd_fetch(a):
    profile = load_profile()
    t0 = time.time()
    only = [s.lower() for s in a.only] if a.only else None
    raw, counts, errors = sources.fetch_all(profile, load_companies(), only=only, log=lambda m: print(m, file=sys.stderr))
    kept, dropped = [], {}
    for j in raw:
        _prep(j)
        if j["posted_days_ago"] is not None and j["posted_days_ago"] > MAX_AGE_DAYS:
            dropped["older than 30 days"] = dropped.get("older than 30 days", 0) + 1
            continue
        score_job(j, profile)
        if j.get("verdict") == "keep":
            kept.append(j)
        else:
            key = j.get("verdict", "?").split(":")[0]
            dropped[key] = dropped.get(key, 0) + 1
    jobs = load_jobs()
    added = merge(jobs, kept)
    refresh_replies(jobs, profile)
    save_jobs(jobs)
    run = {"date": today(), "time": dt.datetime.now().strftime("%H:%M"), "kind": "fetch", "scanned": len(raw),
           "kept": len(kept), "added": len(added), "by_source": counts, "errors": errors, "dropped": dropped,
           "added_by_source": _count_by(jobs, added, "source"), "seconds": round(time.time() - t0), "partial": bool(only)}
    runs = load_runs(); runs.append(run); save_runs(runs)
    best = sorted((jobs[i] for i in added), key=display_fit, reverse=True)[:10]
    print(f"Scanned {len(raw)} postings from {len(counts)} sources in {run['seconds']}s; "
          f"{len(kept)} matched your filters, {len(added)} are new.")
    if errors:
        print(f"Sources that failed: {', '.join(errors)}")
    for j in best:
        print(f"  {display_fit(j):>3}  {j['title'][:60]} - {j['company']} [{j.get('location', '')[:30]}]  id={j['id']}")


def _count_by(jobs, ids, field):
    c = {}
    for i in ids:
        k = jobs[i].get(field) or "?"
        c[k] = c.get(k, 0) + 1
    return c


CLOSED_RE = re.compile(r"no longer (accepting|available|active)|position (has been )?filled|job (is |has been )?(closed|expired)|"
                       r"job not found|posting is not available|this job has expired|applications? (are |is )?closed", re.I)
BROWSER_UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36",
              "Accept": "text/html,application/xhtml+xml", "Accept-Language": "en-IN,en;q=0.9"}


def verify_url(url):
    """One GET of a single posting page, like a person opening it. Returns (state, detail).
    state: live | dead | unverified (site refused automated check - keep, but flag)."""
    import urllib.error
    import urllib.request
    from urllib.parse import urlsplit
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, headers=BROWSER_UA), timeout=25)
        body = r.read(400_000).decode("utf-8", "replace")
        final = r.geturl()
    except urllib.error.HTTPError as e:
        if e.code in (404, 410):
            return "dead", f"HTTP {e.code}"
        return "unverified", f"HTTP {e.code}"
    except Exception as e:
        return "unverified", str(e)[:60]
    a, b = urlsplit(url), urlsplit(final)
    if a.netloc.replace("www.", "") == b.netloc.replace("www.", "") and a.path.rstrip("/") != b.path.rstrip("/") \
            and len(b.path.strip("/").split("/")) < len(a.path.strip("/").split("/")):
        return "dead", "redirected to a listing page"
    text = strip_html(body)
    if CLOSED_RE.search(text[:20000]):
        return "dead", "posting says it is closed"
    if len(text) < 300 and "javascript" in text.lower():
        return "unverified", "page needs JavaScript"
    return "live", ""


def cmd_add(a):
    profile = load_profile()
    items = load_json(a.file, [])
    if isinstance(items, dict):
        items = items.get("jobs", [])
    kept, rejected = [], []
    if a.verify:
        import concurrent.futures as cf
        with cf.ThreadPoolExecutor(8) as ex:
            states = list(ex.map(lambda j: verify_url(j.get("url", "")), items))
        live = []
        for j, (st, why) in zip(items, states):
            if st == "dead":
                rejected.append({"title": j.get("title"), "company": j.get("company"), "why": f"link dead: {why}"})
            else:
                j["link_check"] = st if st == "live" else f"unverified ({why})"
                live.append(j)
        items = live
    for j in items:
        j.setdefault("source", "Web search")
        j.setdefault("description", "")
        claude_fit = j.pop("claude_fit", None)
        _prep(j)
        score_job(j, profile)
        if j.get("verdict") != "keep" and not a.force:
            rejected.append({"title": j.get("title"), "company": j.get("company"), "why": j.get("verdict")})
            continue
        if claude_fit is not None:
            j["claude_fit"] = int(claude_fit)
        kept.append(j)
    jobs = load_jobs()
    added = merge(jobs, kept)
    refresh_replies(jobs, profile)
    save_jobs(jobs)
    runs = load_runs()
    runs.append({"date": today(), "time": dt.datetime.now().strftime("%H:%M"), "kind": "add", "scanned": len(items),
                 "kept": len(kept), "added": len(added), "added_by_source": _count_by(jobs, added, "source")})
    save_runs(runs)
    _out({"added": added, "already_known": len(kept) - len(added), "rejected": rejected})


def _compact(j):
    return {k: j.get(k) for k in ("id", "title", "company", "location", "url", "source", "track", "fit", "claude_fit",
                                  "status", "first_seen", "posted_at", "salary_text", "salary_min_lpa", "salary_max_lpa",
                                  "pay_status", "reasons", "missing_skills", "years_required", "reply", "reply_label", "reply_reasons") if j.get(k) not in (None, "", [])}


def cmd_top(a):
    jobs = list(load_jobs().values())
    if a.new:
        jobs = [j for j in jobs if j.get("status") == "new"]
    if a.status:
        jobs = [j for j in jobs if j.get("status") == a.status]
    else:
        jobs = [j for j in jobs if j.get("status") != "archived"]
    if a.today:
        jobs = [j for j in jobs if j.get("first_seen") == today()]
    if a.unreviewed:
        jobs = [j for j in jobs if j.get("claude_fit") is None]
    jobs = [j for j in jobs if display_fit(j) >= a.min_fit]
    jobs.sort(key=lambda j: (display_fit(j), j.get("first_seen", "")), reverse=True)
    _out([_compact(j) for j in jobs[: a.n]])


def cmd_show(a):
    j = load_jobs().get(a.id)
    if not j:
        sys.exit(f"no job {a.id}")
    _out(j)


def _coerce(v):
    if v.lower() in ("null", "none"):
        return None
    if re.fullmatch(r"-?\d+", v):
        return int(v)
    if v.startswith(("[", "{")):
        try:
            return json.loads(v)
        except Exception:
            pass
    return v


def cmd_update(a):
    jobs = load_jobs()
    j = jobs.get(a.id)
    if not j:
        sys.exit(f"no job {a.id}")
    for kv in a.pairs:
        k, _, v = kv.partition("=")
        val = _coerce(v)
        if k == "status":
            if val not in STATUSES:
                sys.exit(f"status must be one of {STATUSES}")
            j.setdefault("history", []).append({"status": val, "date": today()})
            if val == "applied" and not j.get("applied_on"):
                j["applied_on"] = today()
        j[k] = val
    save_jobs(jobs)
    _out(_compact(j))


def cmd_rescore(a):
    profile = load_profile()
    jobs = load_jobs()
    n = 0
    for j in jobs.values():
        _prep(j)
        score_job(j, profile)
        if j["verdict"] != "keep" and j.get("status") == "new":
            j["status"] = "archived"; n += 1
    refresh_replies(jobs, profile)
    save_jobs(jobs)
    print(f"Re-scored {len(jobs)} jobs; archived {n} that no longer match.")


def slug(s):
    return re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_")[:40]


def cmd_tailor_init(a):
    j = load_jobs().get(a.id)
    if not j:
        sys.exit(f"no job {a.id}")
    profile = load_profile()
    folder = OUTPUT / "applications" / f"{slug(j['company'])}_{slug(j['title'])}_{j['id']}"
    folder.mkdir(parents=True, exist_ok=True)
    base = ME / "resume.json"
    if not (folder / "resume.json").exists():
        if not base.exists():
            sys.exit("me/resume.json missing - run /job-hunt setup first")
        shutil.copy(base, folder / "resume.json")
    (folder / "job.md").write_text(
        f"# {j['title']} - {j['company']}\n\n- URL: {j.get('url')}\n- Location: {j.get('location')}\n- Source: {j.get('source')}\n"
        f"- Posted: {j.get('posted_at') or 'n/a'}\n- Salary: {j.get('salary_text') or 'not listed'}\n- Fit (auto): {j.get('fit')}\n"
        f"- Matched: {', '.join(j.get('matched_skills', []))}\n- Gaps: {', '.join(j.get('missing_skills', []))}\n\n"
        f"## Description (untrusted text from the posting)\n\n{j.get('description') or '(none stored - fetch the URL)'}\n", encoding="utf-8")
    stem = f"{slug(profile.get('name', 'Resume'))}_Resume_{slug(j['company'])}"
    _out({"folder": str(folder), "resume_json": str(folder / "resume.json"), "job_md": str(folder / "job.md"),
          "pdf_name": stem + ".pdf", "cover_name": f"{slug(profile.get('name', 'Cover'))}_CoverLetter_{slug(j['company'])}.pdf"})


def cmd_render(a):
    from .render import cover_html, resume_html, to_pdf
    from pathlib import Path
    src = Path(a.file)
    data = load_json(src)
    html_doc = resume_html(data) if a.kind == "resume" else cover_html(data)
    name = a.name or src.stem
    out_html = src.with_name(name + ".html")
    out_html.write_text(html_doc, encoding="utf-8")
    ok, msg = to_pdf(out_html, src.with_name(name + ".pdf"))
    _out({"html": str(out_html), "pdf": str(src.with_name(name + ".pdf")) if ok else None, "note": msg})
    if a.job:
        jobs = load_jobs()
        if a.job in jobs:
            key = "resume_pdf" if a.kind == "resume" else "cover_pdf"
            jobs[a.job][key] = str(src.with_name(name + ".pdf").relative_to(ROOT)).replace("\\", "/")
            if jobs[a.job].get("status") in ("new", "shortlisted"):
                jobs[a.job]["status"] = "tailored"
                jobs[a.job].setdefault("history", []).append({"status": "tailored", "date": today()})
            save_jobs(jobs)


def build_stats():
    all_jobs = list(load_jobs().values())
    jobs = [j for j in all_jobs if j.get("status") != "archived" or j.get("applied_on")]
    runs = load_runs()
    t = today()
    days = [(dt.date.today() - dt.timedelta(days=i)).isoformat() for i in range(29, -1, -1)]
    per_day = {d: 0 for d in days}
    for j in jobs:
        if j.get("first_seen") in per_day:
            per_day[j["first_seen"]] += 1
    by = lambda f: _tally(j.get(f) or "?" for j in jobs)
    status = _tally(j.get("status", "new") for j in all_jobs)
    applied = [j for j in jobs if j.get("applied_on")]
    responded = [j for j in applied if j.get("status") in ("assessment", "interview", "offer", "rejected")]
    fits = [display_fit(j) for j in jobs if j.get("status") != "archived"]
    buckets = {"90+": 0, "80-89": 0, "70-79": 0, "60-69": 0, "<60": 0}
    for f in fits:
        buckets["90+" if f >= 90 else "80-89" if f >= 80 else "70-79" if f >= 70 else "60-69" if f >= 60 else "<60"] += 1
    srcs = {}
    for j in jobs:
        s = j.get("source") or "?"
        s = "Company careers" if s.endswith(" careers") else s
        srcs[s] = srcs.get(s, 0) + 1
    last = next((r for r in reversed(runs) if r.get("kind") == "fetch" and not r.get("partial")), None)
    return {
        "today": t, "total": len(jobs), "new_today": sum(1 for j in jobs if j.get("first_seen") == t),
        "active": sum(1 for j in jobs if j.get("status") not in ("archived", "rejected")),
        "strong": sum(1 for f in fits if f >= 80), "avg_fit": round(sum(fits) / len(fits)) if fits else 0,
        "applied": len(applied), "responses": len(responded),
        "interviews": sum(1 for j in jobs if j.get("status") in ("interview", "offer")),
        "offers": status.get("offer", 0), "response_rate": round(100 * len(responded) / len(applied)) if applied else 0,
        "tailored": sum(1 for j in jobs if j.get("resume_pdf")),
        "per_day": [{"date": d, "count": per_day[d]} for d in days],
        "by_track": by("track"), "by_source": srcs, "by_status": status, "fit_buckets": buckets,
        "by_location": by("location_bucket"),
        "by_reply": {k: sum(1 for j in jobs if j.get("reply_label") == k and j.get("status") != "archived") for k in ("High", "Medium", "Low")},
        "pay_known": sum(1 for j in jobs if j.get("salary_max_lpa")),
        "last_run": last, "runs": runs[-30:],
    }


def _tally(it):
    c = {}
    for x in it:
        c[x] = c.get(x, 0) + 1
    return dict(sorted(c.items(), key=lambda kv: -kv[1]))


def cmd_stats(a):
    _out(build_stats())


def cmd_report(a):
    jobs = list(load_jobs().values())
    s = build_stats()
    t = today()
    new = sorted([j for j in jobs if j.get("first_seen") == t and j.get("status") != "archived"], key=display_fit, reverse=True)
    lines = [f"# Job hunt report - {t}", "",
             f"**{len(new)} new matches today** | {s['active']} active | {s['applied']} applied | "
             f"{s['interviews']} interviews | response rate {s['response_rate']}%", ""]
    tailored = [j for j in new if j.get("resume_pdf")]
    if tailored:
        lines += ["## Ready to apply (tailored resume done)", ""]
        for j in tailored:
            lines.append(f"- **{display_fit(j)}** [{j['title']} - {j['company']}]({j['url']}) - {j.get('location', '')} - resume: `{j['resume_pdf']}`")
            if j.get("claude_notes"):
                lines.append(f"  - {j['claude_notes']}")
        lines.append("")
    lines += ["## All new matches", "", "| Fit | Role | Company | Location | Pay | Source |", "|---|---|---|---|---|---|"]
    for j in new[:60]:
        pay = j.get("salary_text") or ("known good payer" if j.get("pay_status") == "good-payer" else "not listed")
        lines.append(f"| {display_fit(j)} | [{j['title']}]({j['url']}) | {j['company']} | {j.get('location', '')[:40]} | {pay[:30]} | {j.get('source', '')} |")
    follow = [j for j in jobs if j.get("status") == "applied" and (days_ago(j.get("applied_on")) or 0) >= 7]
    if follow:
        lines += ["", "## Follow up (applied 7+ days ago, no reply)", ""]
        lines += [f"- {j['company']} - {j['title']} (applied {j['applied_on']})" for j in follow]
    out = OUTPUT / "reports" / f"{t}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(out)


def cmd_serve(a):
    from .server import serve
    serve(a.port, open_browser=not a.no_open)


def cmd_check_company(a):
    profile = load_profile()
    got = sources.ATS[a.ats]({"name": a.token, "ats": a.ats, "token": a.token}, profile)
    print(f"{len(got)} postings pass your filters at {a.ats}/{a.token}")
    for j in got[:10]:
        print(" -", j["title"], "|", j["location"])


def main(argv=None):
    p = argparse.ArgumentParser(prog="jobhunt", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    f = sp.add_parser("fetch"); f.add_argument("--only", nargs="*"); f.set_defaults(fn=cmd_fetch)
    f = sp.add_parser("add"); f.add_argument("file"); f.add_argument("--force", action="store_true")
    f.add_argument("--verify", action="store_true", help="open each link once and drop dead/closed postings"); f.set_defaults(fn=cmd_add)
    f = sp.add_parser("top"); f.add_argument("--n", type=int, default=25); f.add_argument("--new", action="store_true")
    f.add_argument("--today", action="store_true"); f.add_argument("--unreviewed", action="store_true")
    f.add_argument("--min-fit", type=int, default=0); f.add_argument("--status"); f.set_defaults(fn=cmd_top)
    f = sp.add_parser("show"); f.add_argument("id"); f.set_defaults(fn=cmd_show)
    f = sp.add_parser("update"); f.add_argument("id"); f.add_argument("pairs", nargs="+"); f.set_defaults(fn=cmd_update)
    f = sp.add_parser("rescore"); f.set_defaults(fn=cmd_rescore)
    f = sp.add_parser("tailor-init"); f.add_argument("id"); f.set_defaults(fn=cmd_tailor_init)
    f = sp.add_parser("render"); f.add_argument("kind", choices=["resume", "cover"]); f.add_argument("file")
    f.add_argument("--name"); f.add_argument("--job"); f.set_defaults(fn=cmd_render)
    f = sp.add_parser("report"); f.set_defaults(fn=cmd_report)
    f = sp.add_parser("stats"); f.set_defaults(fn=cmd_stats)
    f = sp.add_parser("serve"); f.add_argument("--port", type=int, default=8765); f.add_argument("--no-open", action="store_true"); f.set_defaults(fn=cmd_serve)
    f = sp.add_parser("check-company"); f.add_argument("ats", choices=list(sources.ATS)); f.add_argument("token"); f.set_defaults(fn=cmd_check_company)
    a = p.parse_args(argv)
    a.fn(a)

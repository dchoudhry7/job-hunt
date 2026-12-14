# job-hunt

**A daily job search that runs itself, built on Claude Code.** It finds fresh roles in India and remote,
scores each one for fit *and* for your chance of hearing back, tailors a one-page ATS resume and cover
letter for the best ones, and tracks everything in a clean dark-mode dashboard.

Type `/job-hunt` once a day, or let it run on a schedule at 8 AM.

```
/job-hunt            full daily run: fetch -> search boards -> review -> tailor -> report
/job-hunt search     ad-hoc search, e.g. /job-hunt search LLM engineer Bengaluru
/job-hunt tailor     tailored resume + cover letter for one job (id or URL)
/job-hunt status     update applications from your inbox (Outlook/Gmail connector, read-only)
/job-hunt review     weekly: what's getting replies, adjust the targeting
/job-hunt interview  prep sheet for a job
/job-hunt dashboard  open the dashboard
/job-hunt setup      first run: builds your profile from your resume
/job-hunt automate   schedule the daily run
```

## What it combines

This project merges two open-source Claude job-search projects and adds the missing pieces:

| From | What it brings |
|---|---|
| [mayankjoshii/claude-job-skill](https://github.com/mayankjoshii/claude-job-skill) | India-first board coverage (Naukri, LinkedIn, Instahyre, Cutshort, Hirist, Foundit…), fit scoring weights, ATS keyword tailoring, nightly automation, Gmail status tracking, weekly self-correction |
| [ai-job-search-dev/ai-job-search](https://github.com/ai-job-search-dev/ai-job-search) | Cross-run de-duplication, an honest drafting rulebook ("echo traps"), untrusted-input safety rules, the evaluate-then-draft workflow, interview prep |
| **New here** | A stdlib-only Python engine pulling **50+ free job APIs and career boards** in ~20 s · a **reply-chance** score that learns from your own outcomes · HTML-to-PDF resume rendering (no LaTeX) · a local **dark-mode dashboard** with stats and one-click status tracking |

## Where jobs come from

**Fetched directly (public APIs, no keys):** Remotive, RemoteOK, Himalayas (India + worldwide search),
Jobicy, WeWorkRemotely, Working Nomads, Y Combinator jobs, and the Greenhouse / Lever / Ashby career
boards of ~40 companies hiring in India (Razorpay, Groww, Meesho, CRED, Paytm, Zeta, Sarvam AI,
Databricks, Stripe, MongoDB, Rubrik, Okta, Zscaler, Atlan, Tekion, OpenAI…). Add your own in
`config/companies.json` (`python -m jobhunt check-company lever <slug>` tests one first).

**Searched by Claude (no public API):** Naukri, LinkedIn, Indeed, Wellfound, Y Combinator's Work at a
Startup, Instahyre, Cutshort, Hirist, Internshala, Foundit, Glassdoor. Claude uses web search, keeps
only links to a single live posting, and adds them through the same filters.

## Scores

- **Fit (0-100)** - role track, skills breadth and coverage, years asked, location, pay. Hard filters
  drop senior titles, foreign-only roles and anything under your pay floor. Claude then reads the
  promising ones in full and sets its own fit with a one-line reason.
- **Reply chance (%)** - how likely a human replies: channel (founder-run boards and careers pages beat
  mass boards), freshness (first 24 h matters most), applicant count, one-click apply, urgency, fit,
  referrals. After 5+ applications from a source, it blends in **your real reply rate** there.

## Quick start

Needs [Claude Code](https://claude.com/claude-code), Python 3.10+, and Chrome or Edge (for PDFs).
No pip installs.

```bash
git clone https://github.com/dchoudhry7/job-hunt && cd job-hunt
# Windows
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
# macOS / Linux
sh scripts/install.sh
```

Then in Claude Code: `/job-hunt setup` (give it your resume), then `/job-hunt`.

Dashboard any time: `python -m jobhunt serve` -> http://localhost:8765

Optional: copy `.claude/settings.example.json` to `.claude/settings.local.json` so scheduled runs
don't pause to ask permission for their own commands.

## Daily schedule

`/job-hunt automate` sets up a daily run at **8:00 AM IST**. That timing catches the previous Indian
working day plus the full US working day of remote postings, so you can apply inside the first 24
hours, when reply odds are highest. Your computer needs to be on.

## Your data stays local

`me/` (profile, resume), `data/` (jobs, tracker) and `output/` (tailored PDFs, reports) are gitignored.
Fork freely: nothing personal is committed. The tool never applies, logs in or sends email for you.

## Layout

```
jobhunt/        Python engine (stdlib only): sources, scoring, storage, rendering, server, CLI
dashboard/      the dark-mode dashboard (vanilla JS, no CDN)
templates/      resume / cover letter print CSS
config/         company career boards to watch
.claude/skills/job-hunt/   the /job-hunt skill + its reference guides
profile.example.json       template for me/profile.json
```

`python -m jobhunt --help` lists every CLI command.

## License

MIT. Credits to the two projects above, both MIT-licensed.

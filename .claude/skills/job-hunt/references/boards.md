# Boards without a public API

These are searched with WebSearch (and WebFetch to read a posting). Do not scrape them with
scripts or log in: their terms forbid automated scraping, and search + reading one public posting
page is what a person does. If a page refuses the fetch, keep the search snippet's facts and the
link; never work around a block.

## Query patterns

Combine one role term from `profile.search.web_queries` with a location (the user's home city,
"Bengaluru", "India", or "remote"). Add a recency hint ("posted today", "1 day ago",
the current month and year) to bias towards fresh postings.

| Source name (use exactly) | Query pattern | A valid posting URL looks like |
|---|---|---|
| Naukri | `site:naukri.com/job-listings "<role>" <city>` | `naukri.com/job-listings-<slug>-<digits>` |
| LinkedIn | `site:linkedin.com/jobs/view "<role>" <city or India>` | `linkedin.com/jobs/view/<slug>-<digits>` |
| Indeed | `site:in.indeed.com "<role>" <city>` (viewjob pages) | `in.indeed.com/viewjob?jk=<key>` or `/rc/clk?jk=` |
| Wellfound | `site:wellfound.com/jobs "<role>" India OR remote` | `wellfound.com/jobs/<digits>-<slug>` |
| Y Combinator | `site:workatastartup.com/jobs "<role>" India OR remote` and `site:ycombinator.com/companies "<role>" jobs India` | `workatastartup.com/jobs/<digits>`, `ycombinator.com/companies/<co>/jobs/<id>` |
| Instahyre | `site:instahyre.com/job- "<role>"` | `instahyre.com/job-<digits>-<slug>` |
| Cutshort | `site:cutshort.io/job "<role>"` | `cutshort.io/job/<slug>` |
| Hirist | `site:hirist.tech/j "<role>"` | `hirist.tech/j/<slug>-<digits>` |
| Internshala | `site:internshala.com/internship/detail "<role>"` and `/job/detail` for fresher jobs | `internshala.com/internship/detail/<slug>` |
| Foundit | `site:foundit.in/job "<role>" <city>` | `foundit.in/job/<slug>-<digits>` |
| Glassdoor | `site:glassdoor.co.in/job-listing "<role>"` | `glassdoor.co.in/job-listing/<slug>` |

Also worth one query each when the role fits: `"careers" "<role>" "<city>" fresher 2026` on
company sites (Razorpay, Zepto, Swiggy, PhonePe, Flipkart, Postman, BrowserStack, Atlassian,
Microsoft, Google, Adobe) - add any hit with source = `<Company> careers`.

Drop: search-result or category pages, postings that say closed / no longer accepting,
postings older than 30 days, anything asking for a fee or contact only via Telegram/WhatsApp.

## JSON for `python -m jobhunt add <file>`

An array of objects. Only `title`, `company`, `url`, `source` are required; fill the rest when
the page or snippet shows them - every extra field sharpens the fit and reply-chance scores.

```json
[
  {
    "title": "AI Engineer - GenAI",
    "company": "Acme Labs",
    "url": "https://www.naukri.com/job-listings-ai-engineer-acme-labs-bengaluru-0-to-2-years-101224000123",
    "source": "Naukri",
    "location": "Bengaluru, India (hybrid)",
    "remote": false,
    "posted_at": "2026-12-13",
    "salary_text": "8-14 LPA",
    "employment_type": "full-time",
    "applicants": 87,
    "easy_apply": false,
    "description": "Plain text of the posting: responsibilities, requirements, experience, stack...",
    "claude_fit": 82
  }
]
```

- `posted_at`: convert "2 days ago" to an ISO date using today's date.
- `applicants`: LinkedIn and Naukri often show a count ("87 applicants", "100+ applicants" -> 100).
- `easy_apply`: true for LinkedIn Easy Apply / Naukri one-click apply (more competition).
- `claude_fit`: optional; set it if you already judged the posting (else step 3 of the pipeline does).
- Use `--force` only when the user explicitly wants a job kept that the filters reject.

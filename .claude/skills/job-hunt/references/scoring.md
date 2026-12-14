# Judging fit and reply chance

## The automatic score (`fit`, from `jobhunt/score.py`)

20 title/track match + 40 skills (breadth and coverage of the posting's tech) + 15 experience
(asked years vs `max_years_required`) + 10 location + 10 pay, +5 if posted in the last day,
-8 for contract/freelance. Hard filters drop: senior/level titles, non-target roles, foreign-only
locations, more than `max_years_required + 1` years asked, pay below the floor when pay is stated.

It is keyword based, so it can be fooled. Your review (`claude_fit`) overrides it in the dashboard.

## Your review (`claude_fit`, 0-100)

Read the whole posting and weigh, roughly:

| Dimension | Weight | Question |
|---|---|---|
| Skills overlap | 3 | What share of the must-have skills does the resume prove? Nice-to-haves count half. |
| Seniority / years | 2 | Does a 2026 graduate with one internship fit what they describe? "0-2 years" yes; "own the platform end to end" no. |
| Work match | 2 | Is the day-to-day work what the resume shows (RAG/LLM apps, React/Next.js frontends, Python APIs)? |
| Project relevance | 1 | Has the user built something close to this product or problem? |
| Education / eligibility | 1 | Degree, graduation year, location, work authorisation (foreign remote roles often need a local entity: look for "India" or "worldwide"). |
| Career value | 1 | Learning, brand, conversion for internships, pay vs the floor. |

Bands: 85+ strong (tailor today), 70-84 worth applying, 55-69 stretch (say why), below 55 archive.
`claude_notes`: one or two plain sentences - why it fits, the biggest gap, one reply tip.
Example: "Their stack is LangChain + FastAPI, which is exactly the RAG work from the internship; no
Kubernetes in the resume, so lead with the agent. Posted yesterday with 30 applicants: apply today."

## Reply chance (`reply`, %)

Estimated odds of any human reply. Starts at 22 and moves with:
- channel: founder-run boards (Wellfound, Y Combinator) +12, Instahyre +10, Cutshort +9,
  Internshala +8, company careers site +6, LinkedIn 0, Naukri/Indeed -5, worldwide remote boards -8
- freshness: last 24 h +12, 3 days +8, 7 days +3, over a week -3, over two weeks -10
- applicants: under 25 +8 ... 200+ -10; one-click/easy apply -5
- fit: +0.4 per point above 70 (minus below); urgent / immediate joiner +5; internships +4;
  big brands -3 (volume); a referral +15
- after 5+ applications from a source, it blends 50/50 with the user's own reply rate there.

High >= 45, Medium 28-44, Low below 28. Raise it in practice by applying within 24 hours,
getting a referral, and messaging the recruiter or hiring manager with a two-line note.

## Weekly review: self-correction rules

- Reply rate under 10% after 15+ applications: check tailoring quality, shift towards higher
  reply-chance channels (startups, Instahyre, Wellfound, referrals), and tighten `min-fit`.
- Rejections arriving within 48 h of applying: ATS keyword problem - mirror hard keywords harder
  (truthfully) and lead with the matching project.
- Rejections after an assessment or interview: not a resume problem - suggest interview prep.
- One track or source far ahead: tell the user and weight searches towards it.
- No clear pattern: say so; never invent a cause.
Always tell the user what you changed and why, in one or two lines.

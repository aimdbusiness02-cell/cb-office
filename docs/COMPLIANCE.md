# CB Office: Compliance and data-source register

Not legal advice. This file records what we verified, from where, and the rules we follow. Re-check each source before relying on it; terms change.

## Standing rules
1. Paper betting only. No real money, no Telegram, no public bet feed until: the four gates pass (see project rules) AND the owner has checked the law for their jurisdiction AND each platform's rules on gambling content.
2. Every data source must have its terms read and recorded in the register below BEFORE its data is stored.
3. Raw provider data is never committed to git (the repo is public). `data/` is git-ignored.
4. No raw provider data is shown to end users unless the source's terms allow display.
5. No NBA or team names/logos in the project name, branding or UI art. Team names appear only as plain factual text, if at all, in private views. Cat characters and art are original.
6. Retention limits in the register are enforced by a purge job, not by memory.
7. Secrets only in `.env` (git-ignored) and GitHub Actions secrets.

## Source register (verified 2026-12-23 unless noted)
| Source | Terms read | Allowed for us | Status |
|---|---|---|---|
| NBA.com / stats.nba.com / cdn.nba.com | NBA.com Terms of Use, section 9 (NBA Statistics) | NOT allowed: stats barred in connection with gambling, and for any regularly updated comprehensive stats database without consent | RETIRED 2026-12-24: collection stopped, tables quarantined (migration 0007). Not deleted yet |
| TheRundown (free plan) | docs.therundown.io licensing-and-attribution | Internal/personal use only; no display to end users; store at most 24 h; history needs a paid tier | RETIRED 2026-12-24: collection stopped, rows quarantined. Rows older than 24 h are still stored, so the retention rule is still breached until they are deleted |
| The Odds API | the-odds-api.com terms (updated 2026-08-31) | Storing and retaining data, display, research allowed; reselling a raw feed is not | IN USE since 2026-12-24 for odds, schedule and results. Free plan 500 credits/month, costs verified (config/limits.yaml) |
| HoopsAPI (free plan) | hoopsapi.com/legal/terms (read 2026-12-26) | Own use allowed; no rule on storing data; reselling, redistributing or sublicensing raw odds banned; do not circumvent rate limits; one API key per account, not shared | IN USE from 2026-12-26 as a SECOND price feed (10 requests/day, config/limits.yaml). Private: raw prices are never committed or shown publicly |
| TeamRankings.com | teamrankings.com/terms-of-service (read 2026-12-26) | Bars copying, storing, selling or commercially exploiting its content without written consent, and access by any means other than its own interface; claims database rights; data is from Sportradar | REJECTED 2026-12-26: not used, not scraped. Not legal advice |
| Sports-Reference family (Basketball-Reference) | sports-reference.com/data_use.html (search snippet, 2026-12-26) | Bars bots, scrapers and spidering that affect site performance without written permission | NOT USED. Would need written permission |
| Schedule-load features (signal lab) | Derived by us from schedule dates in data we may use, plus fixed facts (city coordinates, time zones, altitude) | No third-party terms apply to the facts we typed in | IN USE for research only (scripts/eval_schedule_signals.py). City facts are approximate |
| Mendeley "Bet Better" NBA dataset | CC BY 4.0 | Allowed with credit (Edward Glush / Bet Better) | Candidate for historical results and closing probabilities. Not yet downloaded or inspected |
| ESPN injury JSON | Not verified (unofficial endpoint) | Unknown | RETIRED 2026-12-24 (quarantined). Needs a source with verified terms |
| Statyx, DunkAPI | Not verified | Unknown | Evaluate in Phase 3 |
| Groq (free plan) | Terms NOT yet read. Limits read from the console Limits page 2026-12-24 | Unknown until the terms are read | IN USE from Phase 3 step 1 for LLM calls (config/llm.yaml). Prompts hold only public odds and team numbers |
| Google Gemini API (free tier) | Terms NOT yet read. Limits read from AI Studio 2026-12-24. The pricing page says free-tier content may be used to improve Google products | Unknown until the terms are read | IN USE from Phase 3 step 1. Same rule: no personal data, no keys, no private data in prompts |

## Open items
- Read the Groq and Google Gemini API terms (acceptable use, any rule on automated or scheduled use) and record the result in the register above.
- Prompts to Groq and Gemini contain derived market numbers (fair probabilities, lines, movement) from The Odds API and HoopsAPI, never raw feeds or keys. Check each odds provider's terms on passing derived numbers to third-party AI services before the meetings run on a schedule; Gemini's free tier may use prompts to improve Google products.
- Standing rule for LLM providers: one account per provider. Never create extra accounts or keys to multiply a free quota.
- Replace NBA.com-derived tables (games, game_team_stats) with an allowed source, then purge.
- Add a purge job for TheRundown rows older than 24 h.
- Verify The Odds API free-tier limits and the scores/events endpoints from their own pages.
- Owner: check the law for betting-related software and any future real-money or public posting in your country before Phase 6 or 7.
- Credit the Mendeley dataset in the repo README if it is used.

## Quarantine (migration 0007, 2026-12-24)
Decision (user): quarantine only, delete nothing yet. The retired tables (games, game_team_stats, game_provider_ids,
odds_snapshots, odds_lines, provider_events, injuries) were moved to the `quarantine` schema. It is not exposed to the
browser API, no active code reads it (a test enforces that), and no raw data is in git.
Quarantine lowers the risk but does NOT cure the retention rule for TheRundown data (stored at most 24 hours on the free
plan) or the NBA.com restrictions: only deleting the rows does. Recommended: delete the TheRundown rows older than 24 hours
and the NBA.com-derived tables once nothing needs them. That needs the user's explicit yes.

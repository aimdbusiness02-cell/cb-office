# Intel (scouts and the data_collector)

Scouts collect facts about one game from VERIFIED sources only and the `data_collector` compiles one sourced sheet.

- Sources and collectors: `config/intel.yaml`. A source is used only if listed `allowed: true` with a verified date and terms link.
- Today: **news only** (GDELT headlines and links; article pages are never fetched). Injuries, lineups and stats report
  `no_source` and appear on the sheet as blind spots. Owner chose strictly clean sources on 2026-12-28. Not legal advice.
- News scout: fetch headlines, keep recent ones that name the team, dedupe, then an optional LLM summary (role `intel_news`, with a
  fallback chain). A summary point is accepted only if it cites headline ids that exist and every number appears in the cited
  headlines. Otherwise the sheet keeps the raw headlines. Headlines are treated as untrusted data (prompt-injection rule in the prompt).
- Events: `news_scout` (working) and `data_collector` (compile). Messages never contain prices.
- Try it: `python scripts\run_intel.py --home "Los Angeles Lakers" --away "New York Knicks"` (add `--llm` for the summary).
- Not built yet: storing sheets, scheduling, the LLM bettors that read the sheet, cats and art for the new roles, renaming the
  `stats_collector` cat to `data_collector` in the web roster and sprite sheets.

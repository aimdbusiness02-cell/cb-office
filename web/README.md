# CB Office web (Phase 4)

Login-only dashboard. Vite + TypeScript, no UI framework. See `docs/DASHBOARD.md` for what the database exposes.

    cd web
    copy .env.example .env.local     # then fill the two values (Supabase > Project Settings > API: URL and anon key)
    npm install
    npm run dev                      # http://localhost:5173  (add ?mock=1 for a layout preview with fake numbers)
    npm run build                    # type-checks, then writes web/dist

`python scripts\gen_web_limits.py` refreshes `src/limits.generated.json` (budget caps, gate size) from `config/*.yaml`.

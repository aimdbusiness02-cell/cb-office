# The cat office (Phase 5)

Isometric cutaway office drawn with Phaser (original shapes, no copied art) inside the login-only dashboard.
Code: `web/src/office/` (`model.ts` pure logic with tests, `scene.ts` Phaser drawing, `index.ts` mount, polling, replay, side panel).

## Rules
- Cats act only on REAL events from `v_events` (agent, department, action, state). A cat is busy for 25 s after its event, then idle at its desk.
- State to icon: working = typing (no bubble), waiting_data = ?, debating = ... (walks to the meeting table), sizing = $ (walks to the finance counter), idle = music note, budget_exhausted = Zzz (kept 20 min).
- Badge LIVE = the scheduler ticked in the last 20 min. Otherwise IDLE; the "Replay last events" button replays the last 40 real events, 3.5 s apart, badged REPLAY.
- New agents appear as new cats in the department their events name (a desk is drawn on demand).
- Event messages carry no prices (`src/office/betting/narrate.py`, tested).
- `?mock=1` plays a scripted demo (clearly marked MOCK).

## Run
    cd web
    npm install
    npm run dev       # http://localhost:5173/?mock=1 for the demo, / for live data
    npm test          # model tests (vitest)
    npm run build

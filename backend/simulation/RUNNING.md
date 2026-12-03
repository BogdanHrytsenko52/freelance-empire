# Windows local development

From `C:\FreelanceEmpire-Final\backend`:

```powershell
..\.venv\Scripts\python.exe manage.py migrate
..\.venv\Scripts\python.exe manage.py seed_event_templates
..\.venv\Scripts\python.exe manage.py seed_candidates
..\.venv\Scripts\python.exe manage.py generate_contracts
..\.venv\Scripts\python.exe manage.py runserver
```

In a second terminal in backend:

```powershell
..\.venv\Scripts\python.exe manage.py run_simulation_worker --interval 60 --max-days 7
```

In frontend: `npm run dev`. The worker is an explicit separate process, stopped
with Ctrl+C. The 60-second polling interval does not change the 3600-second day.
For a one-shot scheduled task, use the existing `process_game_tick --max-days 7`
command, followed by `generate_contracts` outside the tick transaction.

The local .env selects integration.sqlite3, leaving any db.sqlite3 untouched.
Groq is disabled unless explicitly configured; automated tests never call it.

## Tick order and rules

SQLite writer lock -> ordered day attempt -> gameplay savepoint -> companies
existing before day end -> recovery -> expire events -> active resolved modifiers
-> task work and retained quality contributions -> project totals/deadline notices
-> release employees -> salary / 30 -> deterministic events -> level updates
-> market -> competitors -> banking -> completed attempt and clock commit.

Only completed real-hour intervals are processed. Company, hire, assignment,
project and event-resolution timestamps prevent applying work before creation.
Mandatory salaries may overdraw. No unspecified operating expense is charged.
Sick workers perform no work; recovery is after the inclusive sick_until_day.
Assignment rows remain for existing rework behavior, but only unfinished tasks
receive work. WorkContribution retains quality evidence independently.

Projects are manually submitted through the existing API. Submission owns the
2%-per-day capped penalty, avoiding a second deduction in the tick.

AI conversation ownership is stored separately from the existing ChatMessage
text. A company-specific proposal changes Contract only during atomic acceptance.
Provider I/O occurs outside DB transactions. Generation refills a configurable
available-contract cap using unique daily slots.

Banking retains its existing schedule and payment rules. The approved common
bridge journals principal separately from interest and penalties; catch-up ticks
pass their processed day through a local execution context, not another clock.

## Known team dependencies

competitors has model/migration drift on specialization. OpenAPI generation has
existing missing serializer descriptions in analytics and market. These are not
fixed without approval. Do not treat successful schema command exit alone as
proof of a complete schema; inspect its warnings/errors.

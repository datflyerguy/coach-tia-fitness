# Running Coach Tia Fitness on Render

The app runs as two pieces on Render:

| Piece | What it is | Roughly |
|---|---|---|
| Web service | the app itself (`gunicorn`, from this repo) | $7/month |
| PostgreSQL | where all the data actually lives | $6/month + storage |

## Why there's a database and not just the app

The web service's filesystem is temporary. Every deploy starts it from a
clean disk. The app originally kept its data in a SQLite file sitting on
that disk, which meant every signup, lead, purchase and completed workout
was wiped the next time code shipped — silently, with no error anywhere.

Data now lives in PostgreSQL, which is a separate service with its own
storage and its own backups, so deploys don't touch it.

## Environment variables on the web service

| Key | Value | Why |
|---|---|---|
| `DATABASE_URL` | the Postgres **Internal Database URL** from its Render page | the app will not start without it |
| `SECRET_KEY` | any long random string | keeps login sessions stable across restarts |
| `GHL_WEBHOOK_URL` | (optional) | set once the GoHighLevel inbound webhook is ready — every funnel event is already wired to fire at it |

Use the **Internal** database URL, not the external one: internal traffic
stays inside Render, is faster, and isn't exposed to the public internet.

## First boot

On startup the app creates any missing tables, then checks whether the
catalog is empty. If it is — a genuinely new database — it loads the ten
programs and their sample workouts and creates the coach login. On every
boot after that it finds data already there and leaves it alone, so
redeploys never duplicate or reset the catalog.

## Still to do before taking real money

- **Payments are not live.** Checkout grants access without charging a card.
  The funnel structure and the database writes around it are real; only the
  charge itself is missing, and it needs a Stripe account.
- **Change the coach password.** The seeded admin login is
  `coach@coachtiafitness.com` with a default password. That was low-risk
  when the database reset constantly; now that data persists, it needs
  changing before the site gets any real traffic.
- **GoHighLevel webhook URL** is not set, so funnel events are logged
  rather than delivered.

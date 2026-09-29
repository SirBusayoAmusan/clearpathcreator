# Clearpath

Clearpath is a women-first, premium product studio for turning experience into a digital product. It is designed with women in mind and open to every creator. The product workflow is **local, template-based, and AI-free**: discovery answers are matched against a preloaded SQLite idea library; nothing is sent to an AI provider.

## What is included

- A five-question discovery flow and personalized idea-match report before registration.
- **300 structured editorial idea hypotheses across 25 areas**, bundled in `opportunity_catalog.json` and seeded into SQLite on startup.
- Rules-based matching on intent/topic, audience, preferred format, goal, and estimated build scope. The match score explains alignment with a user’s answers; it is not a demand score or sales prediction.
- A searchable library that can be browsed without an account, plus a focused next step to validate each idea with real people.
- Editable local frameworks for product outlines/content, sales pages, Pinterest Pin concepts, and a 30-day launch calendar. These use fixed templates and catalog fields; there are no AI APIs or external content-generation calls.
- A product workspace, validation tracker, one active product shelf, editable checkout link, public sales page, launch calendar, XP/achievements, and basic admin catalogue tools.
- Optional Clearpath Pro billing through a configurable Stripe recurring Price ID. Creator product payments remain on checkout links chosen by the creator.

## Local run

Requires Python 3.10+; the application uses only the Python standard library and SQLite.

```bash
python server.py
```

Open `http://localhost:4173`. SQLite is initialized automatically. The default database is `clearpath.db` beside `server.py`; override it with `DATABASE_PATH`.

The starter library can be rebuilt after editing its editorial taxonomy:

```bash
python catalog_builder.py
```

This regenerates `opportunity_catalog.json`. It does not scrape websites or claim that any topic is currently trending.

### Smoke test

```bash
python smoke_test.py
```

Run this only against a development database. The script creates a temporary-looking local account and promotes that test account directly in SQLite so it can exercise Pro routes without making a Stripe charge. Set `DATABASE_PATH` to the same development database used by the local server.

## Data and matching transparency

The catalog consists of reusable product starting points written for women professionals, founders, creators, makers, caregivers, learners, and other audiences. Every row is labeled as a Clearpath editorial hypothesis. It is **not** evidence that people are searching for, buying, or asking for that product. No search-volume, competitor, trend, testimonial, income, or sales data is included.

Matching is deterministic and local. Clearpath compares catalog tags with the answers selected during discovery and shows five components: **intent alignment, audience context, format fit, goal alignment, and time fit**. The score tells users which entries resemble their stated preferences. It does not estimate market size, demand, or likelihood of success. Encourage users to interview potential customers before building.

There is no AI provider setting, model call, or AI rewrite button. Drafting and launch content come from editable templates and the chosen catalog entry. The operator can verify the app does not send discovery or product content to an AI provider; the only optional external service in this build is Stripe for Clearpath Pro billing.

## Deploy

### Render Blueprint

1. Commit the project files to a GitHub repository.
2. In Render, select **New → Blueprint** and connect that repository.
3. Review the service and persistent-disk plan, then deploy.
4. The blueprint mounts storage at `/var/data` and sets `DATABASE_PATH=/var/data/clearpath.db`.
5. Configure only the optional admin and Stripe variables you intend to use.

The blueprint uses a paid web service and persistent disk; check Render’s current prices. SQLite is intended for a single app instance. The app has **not** been migrated to Supabase/Postgres. Move to managed Postgres and a shared session store before horizontally scaling or using a multi-instance deployment.

### Docker

```bash
docker build -t clearpath .
docker run --rm -p 4173:4173 -v clearpath-data:/data clearpath
```

## Clearpath Pro billing

The product displays **$9.99/month USD**. Stripe checkout is optional and stays disabled unless all three secrets/settings are present:

1. Create a recurring $9.99/month Price in Stripe.
2. Set `STRIPE_SECRET_KEY`, `STRIPE_PRICE_ID`, and `STRIPE_WEBHOOK_SECRET` in the hosting environment.
3. Configure `https://YOUR-DOMAIN/api/webhooks/stripe` to receive `checkout.session.completed`, `checkout.session.async_payment_succeeded`, `customer.subscription.updated`, and `customer.subscription.deleted`.
4. Optionally set `APP_BASE_URL`; Render’s external URL is used as a fallback.

Subscription access is updated only from a signed Stripe webhook. This subscription provider/currency assumption is explicit and configurable by keeping checkout disabled until an operator configures a Stripe Price. Creators can separately provide hosted payment links from a provider available in their market; Clearpath does not collect card details or hold creator funds.

Creator sales are recorded manually after the operator confirms them with their payment provider. Product-payment webhooks are not included.

## Environment variables

| Variable | Required | Purpose |
| --- | --- | --- |
| `PORT` | No | HTTP port; defaults to `4173` |
| `DATABASE_PATH` | No | SQLite database; defaults to `clearpath.db` beside `server.py` |
| `ADMIN_EMAIL` | No | Enables admin tools for this account email |
| `STRIPE_SECRET_KEY` | No | Optional Clearpath Pro Checkout and billing portal |
| `STRIPE_PRICE_ID` | No | Configured recurring Stripe Price for Pro |
| `STRIPE_WEBHOOK_SECRET` | No | Signature verification for `/api/webhooks/stripe` |
| `APP_BASE_URL` | No | Public URL used for Stripe return links; falls back to `RENDER_EXTERNAL_URL` |

There are intentionally no AI API keys, models, or AI-related environment variables. Do not commit secrets or a SQLite database. Use HTTPS in production and back up persistent storage.

## Current limits and next production steps

- One active product workspace per account; additional directions can be saved for later.
- SQLite is still the database; Supabase/Postgres is a separate migration.
- No live web/Pinterest research, search-volume feeds, social scheduling, product-payment webhooks, PDF export, Google sign-in, password recovery, email verification, or complete operations console.
- Before a broad public launch, add account recovery and verification, privacy/terms pages, database backup/restore drills, monitoring, and a full security review.

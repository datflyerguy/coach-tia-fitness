import os
import secrets

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

# PostgreSQL connection string. This is the one piece of configuration the
# app cannot run without: data lives in Postgres rather than in a file on the
# web server, because the web server's filesystem is wiped on every deploy.
# On Render, set this to the Postgres instance's INTERNAL Database URL.
DATABASE_URL = os.environ.get("DATABASE_URL", "")

# In production, set SECRET_KEY and JWT_SECRET as real environment variables.
# Falling back to a per-process random secret in dev so sessions still work,
# but this means sessions/tokens won't survive a restart until real secrets
# are configured on whatever host this gets deployed to.
SECRET_KEY = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
JWT_SECRET = os.environ.get("JWT_SECRET") or SECRET_KEY
JWT_ALGORITHM = "HS256"
JWT_EXPIRES_SECONDS = 60 * 60 * 24 * 30  # 30 days, for native-app-style long-lived sessions

BRAND_NAME = "Coach Tia Fitness"

# GHL (GoHighLevel) inbound webhook URL. Every funnel/behavior event in this
# app (lead captured, tripwire purchased, upsell accepted/declined, program
# 50%/100% complete) POSTs a small JSON payload here — that's the hook point
# for the email/SMS sequences from the funnel strategy doc. Leave unset in
# dev: events are logged instead of sent, so nothing breaks with no URL
# configured. Set the real GHL "Inbound Webhook" URL as an env var once
# that's ready.
GHL_WEBHOOK_URL = os.environ.get("GHL_WEBHOOK_URL", "")

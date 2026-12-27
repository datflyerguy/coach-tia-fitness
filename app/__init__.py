import os
from flask import Flask

import config as app_config
from .db import register_db, init_db, database_is_empty


def create_app():
    app = Flask(__name__, static_folder="static", template_folder="templates")
    app.config["SECRET_KEY"] = app_config.SECRET_KEY
    app.config["JWT_SECRET"] = app_config.JWT_SECRET
    app.config["JWT_ALGORITHM"] = app_config.JWT_ALGORITHM
    app.config["JWT_EXPIRES_SECONDS"] = app_config.JWT_EXPIRES_SECONDS
    app.config["DATABASE_URL"] = app_config.DATABASE_URL
    app.config["BRAND_NAME"] = app_config.BRAND_NAME
    app.config["GHL_WEBHOOK_URL"] = app_config.GHL_WEBHOOK_URL

    register_db(app)

    # Make sure the tables exist, then seed the catalog only if this is a
    # genuinely empty database. Unlike the previous SQLite setup, the data
    # now outlives deploys — so "first boot" is decided by querying the
    # database, never by whether a file happens to be on this container.
    try:
        init_db(app)
        if database_is_empty(app):
            with app.app_context():
                import seed
                seed.run()
        # The exercise library and the workouts built from it. Runs every boot
        # on purpose: it matches exercises by name and skips any workout that
        # already has exercises, so it backfills an existing database without
        # touching one that is already populated.
        with app.app_context():
            import seed_exercises
            seed_exercises.run()
    except Exception as exc:  # never let setup/seeding crash boot
        app.logger.warning("Database setup skipped/failed: %s", exc)

    from .blueprints.public.routes import public_bp
    from .blueprints.member.routes import member_bp
    from .blueprints.admin.routes import admin_bp
    from .blueprints.api.routes import api_bp
    from .blueprints.funnel.routes import funnel_bp

    app.register_blueprint(public_bp)
    app.register_blueprint(member_bp, url_prefix="/app")
    app.register_blueprint(admin_bp, url_prefix="/coach")
    app.register_blueprint(api_bp, url_prefix="/api/v1")
    app.register_blueprint(funnel_bp)

    from .auth import current_user

    @app.context_processor
    def inject_globals():
        return {"brand_name": app_config.BRAND_NAME, "logged_in_user": current_user()}

    return app

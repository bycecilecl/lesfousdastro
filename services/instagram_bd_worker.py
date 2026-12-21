"""Minute polling on the existing Railway service, with a cross-worker lock."""
import os
from threading import Event, Thread

from sqlalchemy import create_engine, text

from services.bludit_blog import published_pages, trigger_scheduled_pages
from services.instagram_bd import LOCK_KEY, enabled, synchronize
from services.facebook_bd import enabled as facebook_enabled, synchronize as facebook_synchronize


def any_enabled():
    return enabled() or facebook_enabled()


def database_engine():
    uri = os.getenv("DATABASE_URL", "").replace("postgres://", "postgresql://", 1)
    if not uri.startswith(("postgresql://", "postgresql+psycopg")):
        raise ValueError("Les publications automatiques exigent PostgreSQL")
    return create_engine(uri, hide_parameters=True, pool_pre_ping=True,
                         pool_size=1, max_overflow=0)


def run_once(app, engine):
    with engine.connect() as connection:
        acquired = connection.execute(text("SELECT pg_try_advisory_lock(:key)"), {"key": LOCK_KEY}).scalar_one()
        connection.commit()
        if not acquired:
            return
        try:
            trigger_scheduled_pages()
            pages = published_pages(fresh=True)
            failures = []
            for active, send, platform in [(enabled(), synchronize, "Instagram"),
                                            (facebook_enabled(), facebook_synchronize, "Facebook")]:
                if active:
                    try:
                        send(connection, pages)
                    except Exception:
                        connection.rollback()
                        failures.append(platform)
            if failures:
                raise RuntimeError("Publication indisponible : " + ", ".join(failures))
        finally:
            connection.rollback()
            try:
                connection.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": LOCK_KEY})
                connection.commit()
            except Exception:
                connection.invalidate()


def start_instagram_bd(app):
    if (not any_enabled() or not os.getenv("RAILWAY_ENVIRONMENT_ID")
            or app.extensions.get("instagram_bd_worker")):
        return False
    try:
        engine = database_engine()
    except Exception:
        app.logger.error("[PUBLICATIONS BD] Configuration indisponible ; automatisation arrêtée")
        return False
    stop = Event()

    def loop():
        last_error = None
        while not stop.is_set() and any_enabled():
            try:
                run_once(app, engine)
                last_error = None
            except Exception as error:
                # DB errors can contain credentials. Do not log raw exceptions.
                name = type(error).__name__
                if name != last_error:
                    app.logger.error("[PUBLICATIONS BD] Synchronisation interrompue (%s) ; consulter le statut", name)
                last_error = name
            stop.wait(60)
        engine.dispose()

    thread = Thread(target=loop, name="instagram-bd", daemon=True)
    app.extensions["instagram_bd_worker"] = {"thread": thread, "stop": stop}
    thread.start()
    return True

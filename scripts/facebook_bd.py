"""Préparer et suivre les publications de photos sur la Page Facebook, sans lien."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select, text, update

from services.bludit_blog import published_pages
from services.facebook_bd import (FacebookClient, facebook_data, initialize, metadata,
                                 posts, queue_one, scope_key, synchronize)
from services.instagram_bd import LOCK_KEY
from services.instagram_bd_worker import database_engine


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="Vérifier le jeton de Page et afficher son identifiant, sans publier")
    commands.add_parser("init", help="Initialiser le suivi et ignorer les BD existantes")
    commands.add_parser("status", help="Afficher les statuts Facebook")
    preview = commands.add_parser("preview", help="Prévisualiser le texte sans lien et compter les slides")
    preview.add_argument("slug")
    trial = commands.add_parser("publish-one", help="Publier cette BD uniquement sur Facebook")
    trial.add_argument("slug")
    retry = commands.add_parser("retry", help="Relancer après vérification sur la Page Facebook")
    retry.add_argument("slug")
    retry.add_argument("--after-checking-facebook", action="store_true", required=True)
    args = parser.parse_args()
    if args.command == "check":
        page = FacebookClient().verify()
        print("Page :", page.get("name"), "— Identifiant :", page.get("id"))
        print("Jeton non affiché. Aucune publication.")
        return
    if args.command == "preview":
        page = next((p for p in published_pages(fresh=True) if p.get("slug") == args.slug), None)
        comic = facebook_data(page) if page else None
        if not comic:
            raise ValueError("BD publiée introuvable")
        print(comic["message"])
        print(f"\n{len(comic['sources'])} slides ; exclusion : {comic['excluded']}")
        print("Photos natives et texte, sans lien ajouté. Aucun envoi à Facebook.")
        return
    engine = database_engine()
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT pg_advisory_lock(:key)"), {"key": LOCK_KEY})
            connection.commit()
            try:
                scope = scope_key()
                if args.command == "init":
                    pages = published_pages(fresh=True)
                    metadata.create_all(connection)
                    count = initialize(connection, pages)
                    print(f"Suivi Facebook prêt : {count} anciennes BD ignorées. Aucune publication.")
                elif args.command == "status":
                    for row in connection.execute(select(posts).where(posts.c.scope == scope)
                                                   .order_by(posts.c.updated_at.desc())).mappings():
                        print(row["slug"], row["status"], row["post_id"] or "", row["error"] or "")
                elif args.command == "retry":
                    row = connection.execute(select(posts).where(posts.c.scope == scope,
                        posts.c.slug == args.slug)).mappings().first()
                    if not row or row["status"] not in {"error", "uncertain"}:
                        raise ValueError("Seul un envoi en erreur ou incertain peut être relancé")
                    connection.execute(update(posts).where(posts.c.scope == scope, posts.c.slug == args.slug)
                        .values(status="pending", photos=None, fingerprint=None, attempts=0, error=None,
                                updated_at=datetime.now(timezone.utc)))
                    connection.commit()
                    print("Relance Facebook préparée ; aucun envoi à Instagram.")
                elif args.command == "publish-one":
                    client = FacebookClient()
                    client.verify()
                    pages = published_pages(fresh=True)
                    page = next((p for p in pages if p.get("slug") == args.slug), None)
                    if page is None:
                        raise ValueError("BD publiée introuvable")
                    metadata.create_all(connection)
                    initialize(connection, pages)
                    queue_one(connection, page)
                    synchronize(connection, pages, client, only_slug=args.slug)
                    row = connection.execute(select(posts).where(posts.c.scope == scope,
                        posts.c.slug == args.slug)).mappings().one()
                    print(args.slug, row["status"], row["post_id"] or "", row["error"] or "")
                    if row["post_id"]:
                        print("https://www.facebook.com/" + row["post_id"])
            finally:
                connection.rollback()
                try:
                    connection.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": LOCK_KEY})
                    connection.commit()
                except Exception:
                    connection.invalidate()
    finally:
        engine.dispose()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("Opération interrompue :", str(error) if isinstance(error, ValueError) else type(error).__name__, file=sys.stderr)
        raise SystemExit(1)

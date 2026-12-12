"""Initialisation et suivi Instagram, sans charger paiements, comptes ou moteurs IA."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select, text, update

from services.bludit_blog import published_pages
from services.instagram_bd import (LOCK_KEY, MetaClient, comic_data, initialize, metadata,
                                   posts, queue_one, scope_key, synchronize)
from services.instagram_bd_worker import database_engine


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init", help="Créer le suivi et ignorer toutes les BD déjà publiées")
    commands.add_parser("status", help="Afficher les statuts sans contacter Instagram")
    preview = commands.add_parser("preview", help="Afficher l'ordre et la légende sans publier")
    preview.add_argument("slug")
    trial = commands.add_parser("publish-one", help="Publier uniquement cette BD, même déjà présente sur le site")
    trial.add_argument("slug")
    retry = commands.add_parser("retry", help="Relancer une erreur après vérification sur Instagram")
    retry.add_argument("slug")
    retry.add_argument("--after-checking-instagram", action="store_true", required=True)
    args = parser.parse_args()
    if args.command == "preview":
        comic = next((comic_data(page) for page in published_pages(fresh=True)
                      if page.get("slug") == args.slug), None)
        if not comic:
            raise ValueError("BD publiée introuvable")
        print(comic["caption"])
        print(f"\nLégende : {len(comic['caption'])}/2200 caractères ; source : {comic['caption_source']}")
        if comic["caption_truncated"]:
            print("Article trop long : seul un extrait avec le lien vers la suite sera publié.")
        print(f"\n{len(comic['sources'])} slides ; exclusion : {comic['excluded']}")
        for index, source in enumerate(comic["sources"], 1):
            print(index, "image intégrée" if source.startswith("data:") else source)
        print("Aucun appel à Instagram. Aucune publication.")
        return
    engine = database_engine()
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT pg_advisory_lock(:key)"), {"key": LOCK_KEY})
            connection.commit()
            try:
                scope = scope_key()
                if args.command == "init":
                    # Fetch FIRST so an outage cannot create an empty baseline.
                    pages = published_pages(fresh=True)
                    metadata.create_all(connection)
                    count = initialize(connection, pages)
                    print(f"Suivi prêt : {count} BD existantes ignorées. Aucune publication Instagram.")
                elif args.command == "status":
                    rows = connection.execute(select(posts).where(posts.c.scope == scope)
                                              .order_by(posts.c.updated_at.desc())).mappings()
                    for row in rows:
                        print(row["slug"], row["status"], row["media_id"] or "", row["error"] or "")
                elif args.command == "retry":
                    row = connection.execute(select(posts).where(posts.c.scope == scope,
                        posts.c.slug == args.slug)).mappings().first()
                    if not row or row["status"] not in {"error", "uncertain"}:
                        raise ValueError("Seule une publication en erreur ou incertaine peut être relancée")
                    connection.execute(update(posts).where(posts.c.scope == scope, posts.c.slug == args.slug)
                        .values(status="pending", container_id=None, fingerprint=None, attempts=0,
                                error=None, updated_at=datetime.now(timezone.utc)))
                    connection.commit()
                    print("Relance préparée pour le prochain passage automatique.")
                elif args.command == "publish-one":
                    # This explicit command does not enable the global worker.
                    client = MetaClient()
                    pages = published_pages(fresh=True)
                    page = next((p for p in pages if p.get("slug") == args.slug), None)
                    if page is None:
                        raise ValueError("BD publiée introuvable")
                    comic = comic_data(page)
                    if not comic or comic["excluded"]:
                        raise ValueError("Cette BD est exclue de la publication Instagram")
                    metadata.create_all(connection)
                    initialize(connection, pages)
                    queue_one(connection, page)
                    deadline = time.monotonic() + 90
                    while True:
                        synchronize(connection, pages, client, only_slug=args.slug)
                        row = connection.execute(select(posts).where(posts.c.scope == scope,
                            posts.c.slug == args.slug)).mappings().one()
                        print(args.slug, row["status"], row["media_id"] or "", row["error"] or "", flush=True)
                        if row["status"] in {"published", "error", "uncertain", "excluded"} or time.monotonic() >= deadline:
                            break
                        time.sleep(2)
                        pages = published_pages(fresh=True)
            finally:
                connection.rollback()
                connection.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": LOCK_KEY})
                connection.commit()
    finally:
        engine.dispose()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # Never echo a connection URL, credentials or raw API response.
        print("Opération interrompue :", str(error) if isinstance(error, ValueError) else type(error).__name__, file=sys.stderr)
        raise SystemExit(1)

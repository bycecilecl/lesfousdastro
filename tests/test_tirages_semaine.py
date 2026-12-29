from datetime import date, datetime, timezone
from io import BytesIO
from unittest import TestCase

from flask import Flask
from PIL import Image
from werkzeug.datastructures import FileStorage

from extensions import db
from models.espace_personnel import PreferenceAccueil, TirageSemaine
from utils.tirages_semaine import contenu_formulaire, lire_lundi, lundi_de_la_semaine, preparer_photo, tirage_public


class TiragesSemaine(TestCase):
    def test_le_lundi_commence_a_minuit_a_paris_en_hiver_et_en_ete(self):
        self.assertEqual(lundi_de_la_semaine(datetime(2027, 1, 3, 23, tzinfo=timezone.utc)), date(2027, 1, 4))
        self.assertEqual(lundi_de_la_semaine(datetime(2027, 7, 4, 22, tzinfo=timezone.utc)), date(2027, 7, 5))
        with self.assertRaises(ValueError):
            lire_lundi("2027-01-05")

    def test_un_brouillon_peut_etre_incomplet(self):
        self.assertFalse(contenu_formulaire({"action": "brouillon"})["programme"])
        with self.assertRaises(ValueError):
            contenu_formulaire({"action": "programmer", "titre": "La Force"})

    def test_import_photo_verifie_le_contenu_et_produit_une_image_webp(self):
        source = BytesIO()
        Image.new("RGB", (40, 60), "navy").save(source, format="PNG")
        source.seek(0)
        photo = preparer_photo(FileStorage(source, filename="tirage.png"))
        with Image.open(BytesIO(photo)) as image:
            self.assertEqual(image.format, "WEBP")
            self.assertEqual(image.size, (40, 60))
        with self.assertRaises(ValueError):
            preparer_photo(FileStorage(BytesIO(b"%PDF- faux document"), filename="tirage.jpg"))

    def test_seul_le_tirage_programme_de_la_semaine_apparait_a_l_accueil(self):
        self.assertIs(TirageSemaine.metadata, PreferenceAccueil.metadata)
        bind_key = getattr(PreferenceAccueil, "__bind_key__", None)
        app = Flask(__name__)
        if bind_key is None:
            app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
        else:
            app.config["SQLALCHEMY_BINDS"] = {bind_key: "sqlite:///:memory:"}
        db.init_app(app)
        premier_lundi = date(2027, 1, 4)
        lundi_brouillon = date(2027, 1, 11)
        with app.app_context():
            TirageSemaine.__table__.create(db.engines[bind_key])
            db.session.add_all([
                TirageSemaine(lundi=premier_lundi, titre="La Force", interpretation="Un texte.",
                              question="Quoi ?", programme=True, photo_webp=b"photo"),
                TirageSemaine(lundi=lundi_brouillon, titre="L’Étoile", interpretation="", question="",
                              programme=False, photo_webp=b"photo-brouillon"),
            ])
            db.session.commit()
            avant = datetime(2027, 1, 3, 22, 59, tzinfo=timezone.utc)
            debut = datetime(2027, 1, 3, 23, tzinfo=timezone.utc)
            semaine_suivante = datetime(2027, 1, 10, 23, tzinfo=timezone.utc)
            self.assertIsNone(tirage_public(premier_lundi, instant=avant))
            self.assertEqual(tirage_public(instant=debut).lundi, premier_lundi)
            self.assertIsNone(tirage_public(instant=semaine_suivante))
            self.assertIsNone(tirage_public(lundi_brouillon, instant=semaine_suivante))
            self.assertEqual(tirage_public(premier_lundi, instant=semaine_suivante).question, "Quoi ?")
            self.assertIsNone(tirage_public(premier_lundi, instant=avant, avec_photo=True))
            self.assertIsNone(tirage_public(lundi_brouillon, instant=semaine_suivante, avec_photo=True))
            self.assertEqual(tirage_public(instant=debut, avec_photo=True).photo_webp, b"photo")

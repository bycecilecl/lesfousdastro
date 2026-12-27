"""À lancer par Cécile : validation de dates et données de roue simulées, sans calcul réel."""
from datetime import datetime
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from utils.journal_transits import preparer_transits_journal


class TransitsJournalTest(unittest.TestCase):
    def setUp(self):
        self.profil = SimpleNamespace(theme_natal=json.dumps({"reference": "thème fictif"}),
                                      fuseau_cycles="Europe/Paris", fuseau_horaire="Europe/Paris")

    def test_refuse_dates_heures_incorrectes_avant_tout_calcul(self):
        with patch("utils.journal_transits.preparer_roue") as calcul:
            for jour, heure in ((None, "12:00"), ("2027-02-30", "12:00"),
                                ("1899-12-31", "12:00"), ("2027-02-01", "demain"),
                                ("2027-02-01", "25:00")):
                with self.assertRaises(ValueError):
                    preparer_transits_journal(self.profil, jour, heure)
            calcul.assert_not_called()

    def test_profil_absent_ou_invalide_sans_calcul(self):
        with patch("utils.journal_transits.preparer_roue") as calcul:
            for profil in (None, SimpleNamespace(theme_natal=None), SimpleNamespace(theme_natal="invalide")):
                with self.assertRaises(ValueError):
                    preparer_transits_journal(profil, "2027-02-01")
            calcul.assert_not_called()

    def test_garde_toutes_les_planetes_et_aspects_meme_decoches_sur_la_roue(self):
        noms = ["Soleil", "Lune", "Mercure", "Vénus", "Mars", "Jupiter", "Saturne", "Uranus", "Neptune", "Pluton"]
        roue = {"transits": [{"nom": nom, "maison": 2, "position": {"libelle": "10° Balance"},
                              "retrograde": False, "actif": False} for nom in noms],
                "aspects": [{"source": "Soleil", "libelle": "Soleil en transit · sextile · Saturne (natal)",
                             "orbe_libelle": "0°30′", "actif": False}],
                "fuseau": "Europe/Paris", "instant_formulaire": "2027-02-01T12:00",
                "orbes_transits": [{"nom": "quinconce", "orbe": 2}, {"nom": "sesqui-carré", "orbe": 2}]}
        instant = datetime(2027, 2, 1, 12)
        with patch("utils.journal_transits.instant_de_la_carte", return_value=instant) as choisir, \
             patch("utils.journal_transits.preparer_roue", return_value=roue) as calcul:
            resultat = preparer_transits_journal(self.profil, "2027-02-01")
        choisir.assert_called_once_with(self.profil, "2027-02-01T12:00")
        calcul.assert_called_once_with({"reference": "thème fictif"}, instant_transits=instant)
        self.assertEqual([g["planete"] for g in resultat["groupes"]], noms)
        self.assertEqual(len(resultat["groupes"][0]["aspects"]), 1)
        self.assertEqual(resultat["groupes"][1]["maison"], 2)
        self.assertEqual(resultat["groupes"][1]["aspects"], [])
        self.assertEqual(resultat["nombre_aspects"], 1)
        self.assertEqual(resultat["orbes"], roue["orbes_transits"])


if __name__ == "__main__":
    unittest.main()

from unittest import TestCase

from utils.calculs_astrologiques import NAKSHATRAS
from utils.etoile_lunaire import DESCRIPTIONS, etoile_lunaire, note_astrale_accueil


class EtoileLunaire(TestCase):
    def test_chaque_nakshatra_a_une_description(self):
        self.assertEqual(set(DESCRIPTIONS), set(NAKSHATRAS))
        self.assertTrue(all(DESCRIPTIONS.values()))

    def test_utilise_la_lune_siderale_enregistree(self):
        theme = {
            "planetes": {"Soleil": {"signe": "Balance"}, "Lune": {"signe": "Scorpion"}},
            "ascendant": {"signe": "Vierge"},
            "planetes_vediques": {"Lune": {"signe": "Balance", "nakshatra": "Swati"}},
        }
        etoile = etoile_lunaire(theme)
        self.assertEqual(etoile["nom"], "Swati")
        self.assertEqual(etoile["placements"], "Balance ascendant Vierge · Lune en Scorpion")

    def test_retrouve_le_nom_depuis_une_longitude_siderale(self):
        theme = {"planetes_vediques": {"Lune": {"degre": 42.0}}}
        self.assertEqual(etoile_lunaire(theme)["nom"], "Rohini")
        self.assertIsNone(etoile_lunaire({"planetes": {"Lune": {"longitude": 42.0}}}))

    def test_interpretation_en_plusieurs_paragraphes_depuis_le_profil(self):
        etoile = etoile_lunaire('{"planetes_vediques":{"Lune":{"nakshatra":"Magha"}}}')
        self.assertEqual(etoile["nom"], "Magha")
        self.assertEqual(len(etoile["interpretation"]), 3)
        self.assertEqual(etoile["interpretation"], DESCRIPTIONS["Magha"])
        self.assertIsNone(etoile_lunaire("incomplet"))

    def test_note_accueil_associe_la_synthese_du_trio_au_texte_du_nakshatra(self):
        note = note_astrale_accueil({
            "planetes": {"Soleil": {"signe": "Balance"}, "Lune": {"signe": "Scorpion"}},
            "ascendant": {"signe": "Balance"},
            "planetes_vediques": {"Lune": {"signe": "Balance", "nakshatra": "Swati"}},
        })
        self.assertEqual(note["placements"], "Balance ascendant Balance · Lune en Scorpion")
        self.assertEqual(
            note["synthese"],
            "Tu as le tact pour aborder les sujets qui fâchent, quitte à bousculer un peu l’équilibre "
            "pour retrouver une relation plus sincère.",
        )
        self.assertEqual(note["etoile_lunaire"]["nom"], "Swati")
        self.assertEqual(note["etoile_lunaire"]["interpretation"], DESCRIPTIONS["Swati"])

    def test_note_accueil_reste_disponible_sans_donnees_siderales(self):
        note = note_astrale_accueil({
            "planetes": {
                "Soleil": {"signe": "Capricorne"},
                "Ascendant": {"signe": "Gémeaux"},
                "Lune": {"signe": "Cancer"},
            },
        })
        self.assertEqual(note["placements"], "Capricorne ascendant Gémeaux · Lune en Cancer")
        self.assertEqual(
            note["synthese"],
            "Quand quelqu’un que tu aimes perd pied, tu sais trouver les mots qui détendent l’atmosphère "
            "et prendre les choses en main pour l’aider à retrouver ses repères.",
        )
        self.assertIsNone(note["etoile_lunaire"])

    def test_note_accueil_ne_deduit_pas_le_trio_depuis_la_lune_siderale(self):
        note = note_astrale_accueil({
            "planetes": {"Soleil": {"signe": "Cancer"}, "Ascendant": {"signe": "Balance"}},
            "planetes_vediques": {"Lune": {"signe": "Balance", "nakshatra": "Swati"}},
        })
        self.assertEqual(note["placements"], "Cancer ascendant Balance")
        self.assertIsNone(note["synthese"])
        self.assertEqual(note["etoile_lunaire"]["nom"], "Swati")

    def test_synthese_accueil_pour_un_autre_trio(self):
        note = note_astrale_accueil({
            "planetes": {"Soleil": {"signe": "Vierge"}, "Lune": {"signe": "Gémeaux"}},
            "ascendant": {"signe": "Balance"},
        })
        self.assertEqual(
            note["synthese"],
            "Quand tu entends plusieurs versions de la même histoire, tu cherches un point d’entente "
            "pour distinguer les faits des suppositions.",
        )

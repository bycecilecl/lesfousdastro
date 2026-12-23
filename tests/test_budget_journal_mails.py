"""Contrôles gratuits sur données fictives ; à lancer explicitement par Cécile."""
from copy import deepcopy
import json
import unittest

from utils.budget_journal_mails import adapter_journal_au_budget


def serialiser(valeur):
    return json.dumps(valeur, ensure_ascii=False, separators=(",", ":"), default=str)


def dossier_fictif(nombre=17, longueur=700):
    texte = ('Un texte avec "guillemets", \\ et un retour.\nÉmotion 🌙. ' * 30)[:longueur]
    return {
        "journal_autorise": True,
        "natal": {"reference": "n" * 500},
        "RS": {"reference": "s" * 500},
        "lunaison": {"reference": "l" * 500},
        "journal_30_jours": {
            "source": "données fictives, aucune cliente",
            "nombre_entrees_retenues": nombre,
            "observations": [{
                "date": f"2026-12-{i % 28 + 1:02d}", "periode": None,
                "niveau_energie": i % 10 + 1,
                "declaration": {"emotions": "nuance", "notes_libres": texte},
            } for i in range(nombre)],
        },
    }


class BudgetJournalMailsTest(unittest.TestCase):
    def test_petit_journal_strictement_identique(self):
        dossier = dossier_fictif(2, 100)
        avant = deepcopy(dossier)
        adapte, _ = adapter_journal_au_budget(dossier, "Consignes inchangées\n")
        self.assertEqual(adapte, avant)
        self.assertEqual(dossier, avant)

    def test_dix_sept_notes_conservees_sans_touchers_aux_cartes(self):
        dossier = dossier_fictif()
        avant = deepcopy(dossier)
        consignes = "Consignes fictives\n" + "c" * 28000
        adapte, controle = adapter_journal_au_budget(dossier, consignes)
        self.assertLessEqual(len(consignes + serialiser(adapte)), 36000)
        self.assertLessEqual(len(serialiser(adapte["journal_30_jours"])), 6000)
        self.assertTrue(controle["reduction_effectuee"])
        self.assertEqual(dossier, avant)
        for cle in ("natal", "RS", "lunaison"):
            self.assertEqual(adapte[cle], avant[cle])
        originales = avant["journal_30_jours"]["observations"]
        reduites = adapte["journal_30_jours"]["observations"]
        self.assertEqual(len(reduites), len(originales))
        for originale, reduite in zip(originales, reduites):
            for cle in ("date", "periode", "niveau_energie"):
                self.assertEqual(reduite[cle], originale[cle])
            self.assertEqual(set(reduite["declaration"]), set(originale["declaration"]))
            for champ, texte in reduite["declaration"].items():
                debut = texte[:-1] if champ in reduite.get("champs_abreges_pour_le_mail", []) else texte
                self.assertTrue(originale["declaration"][champ].startswith(debut))

    def test_budget_reduit_selon_la_place_reelle(self):
        consignes = "c" * 29000
        adapte, _ = adapter_journal_au_budget(dossier_fictif(), consignes)
        self.assertLessEqual(len(consignes + serialiser(adapte)), 36000)
        self.assertLess(len(serialiser(adapte["journal_30_jours"])), 6000)

    def test_note_courte_conservee_et_seconde_preparation_identique(self):
        dossier = dossier_fictif()
        dossier["journal_30_jours"]["observations"][0]["declaration"]["notes_libres"] = "Note courte."
        consignes = "c" * 28000
        adapte, _ = adapter_journal_au_budget(dossier, consignes)
        self.assertEqual(adapte["journal_30_jours"]["observations"][0]["declaration"]["notes_libres"], "Note courte.")
        seconde, _ = adapter_journal_au_budget(adapte, consignes)
        self.assertEqual(adapte, seconde)

    def test_blocage_si_les_cartes_seules_depassent_le_plafond(self):
        dossier = dossier_fictif()
        avant = deepcopy(dossier)
        with self.assertRaisesRegex(ValueError, "Aucun appel effectué"):
            adapter_journal_au_budget(dossier, "c" * 36001)
        self.assertEqual(dossier, avant)

    def test_pas_de_suppression_silencieuse_si_trop_de_notes(self):
        dossier = dossier_fictif(300)
        avant = deepcopy(dossier)
        with self.assertRaisesRegex(ValueError, "chaque note"):
            adapter_journal_au_budget(dossier, "Consignes fictives")
        self.assertEqual(dossier, avant)

    def test_journal_non_autorise_inchange(self):
        dossier = {"journal_autorise": False,
                   "journal_30_jours": {"statut": "utilisation_non_autorisee", "observations": []}}
        adapte, _ = adapter_journal_au_budget(dossier, "Consignes fictives")
        self.assertEqual(adapte, dossier)


if __name__ == "__main__":
    unittest.main()

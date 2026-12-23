"""Nature d'une note liée à une lecture, distincte de sa durée calendaire."""
import json


REPONSES = {
    "reponse_rl": {"code": "reponse_rl", "libelle": "Une réponse à ma Révolution Lunaire", "court": "Réponse à ma Révolution Lunaire"},
    "reponse_nouvelle_lune": {"code": "reponse_nouvelle_lune", "libelle": "Une réponse à la Nouvelle Lune", "court": "Réponse à la Nouvelle Lune"},
    "reponse_pleine_lune": {"code": "reponse_pleine_lune", "libelle": "Une réponse à la Pleine Lune", "court": "Réponse à la Pleine Lune"},
}
PAR_NATURE_MAIL = {"rl": "reponse_rl", "nouvelle_lune": "reponse_nouvelle_lune", "pleine_lune": "reponse_pleine_lune"}


def _photo(entree):
    try:
        photo = json.loads(entree.transits_actifs or "{}") if entree is not None else {}
    except (ValueError, TypeError):
        return {}
    return photo if isinstance(photo, dict) else {}


def nature_observation(entree):
    if entree is None or entree.est_periode:
        return None
    code = _photo(entree).get("nature_observation")
    return REPONSES.get(code) if isinstance(code, str) else None


def choix_reponses(mail_source=None, cycle_source=None, entree=None, lunaison_source=None):
    """Les sources sont celles déjà contrôlées par les routes privées du compte."""
    codes = []
    source = mail_source if isinstance(mail_source, dict) and isinstance(mail_source.get("nature"), str) else _photo(entree).get("mail_journal")
    if isinstance(source, dict):
        nature = source.get("nature")
        code = PAR_NATURE_MAIL.get(nature) if isinstance(nature, str) else None
        if code:
            codes.append(code)
    if cycle_source is not None or (entree is not None and entree.cycle_lunaire_id is not None):
        codes.append("reponse_rl")
    lunaison = lunaison_source if isinstance(lunaison_source, dict) else _photo(entree).get("lunaison_journal")
    if isinstance(lunaison, dict) and isinstance(lunaison.get("nature"), str):
        code = PAR_NATURE_MAIL.get(lunaison["nature"]) if lunaison["nature"] in {"nouvelle_lune", "pleine_lune"} else None
        if code:
            codes.append(code)
    conservee = nature_observation(entree)
    if conservee:
        codes.append(conservee["code"])
    return [REPONSES[code] for code in dict.fromkeys(codes)]


def valider_type(type_entree, *, mail_source=None, cycle_source=None, entree=None, lunaison_source=None):
    autorises = {"journee", "periode"} | {
        c["code"] for c in choix_reponses(mail_source, cycle_source, entree, lunaison_source)}
    if type_entree not in autorises:
        raise ValueError("Choisis une journée, une période ou la lecture liée à cette note.")


def conserver_nature(photo_transits, type_entree):
    """Conserve le choix dans les repères existants, sans nouvelle colonne SQL."""
    if not photo_transits and type_entree not in REPONSES:
        return photo_transits
    try:
        photo = json.loads(photo_transits or "{}")
    except (ValueError, TypeError):
        if type_entree not in REPONSES:
            return photo_transits
        raise ValueError("Les repères de cette note sont illisibles. Ton texte est conservé dans le formulaire.") from None
    if not isinstance(photo, dict):
        if type_entree not in REPONSES:
            return photo_transits
        raise ValueError("Les repères de cette note sont illisibles. Ton texte est conservé dans le formulaire.")
    if type_entree in REPONSES:
        photo["nature_observation"] = type_entree
    else:
        photo.pop("nature_observation", None)
    return json.dumps(photo, ensure_ascii=False)

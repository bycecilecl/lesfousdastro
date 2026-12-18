import os
from pathlib import Path
from dotenv import load_dotenv
from anthropic import Anthropic
import logging
import json
from contextlib import contextmanager

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DOTENV_PATH = PROJECT_ROOT / ".env"
load_dotenv(dotenv_path=DOTENV_PATH, override=True)

raw_key = (os.getenv("ANTHROPIC_API_KEY") or "").strip()
CLEAN_API_KEY = raw_key.replace("\r", "").replace("\n", "").strip()

if not CLEAN_API_KEY:
    raise RuntimeError(
        "ANTHROPIC_API_KEY manquant. Vérifie ton .env à la racine.\n"
        f"Chemin lu : {DOTENV_PATH}"
    )

CLIENT = Anthropic(api_key=CLEAN_API_KEY, max_retries=0)
logger = logging.getLogger(__name__)

MODEL = os.getenv("NOUVELLES_OFFRES_ANTHROPIC_MODEL", "claude-sonnet-5-5")


def preparer_parametres_claude(parametres):
    resultat = dict(parametres)
    resultat.setdefault("model", MODEL)
    if str(resultat["model"]).startswith("claude-sonnet-5-5"):
        for nom in ("temperature", "top_p", "top_k"):
            resultat.pop(nom, None)
        if "thinking" not in resultat:
            resultat["thinking"] = {"type": "between_tools"}
        elif resultat["thinking"].get("type") == "disabled":
            resultat["thinking"] = {"type": "between_tools"}
        supplement = dict(resultat.get("extra_body") or {})
        configuration = dict(supplement.get("output_config") or {})
        configuration.update(resultat.pop("output_config", {}) or {})
        configuration.setdefault("effort", "medium")
        supplement["output_config"] = configuration
        resultat["extra_body"] = supplement
    return resultat


def extraire_texte_claude(reponse):
    return "\n".join(
        bloc.text for bloc in reponse.content
        if getattr(bloc, "type", None) == "text"
    ).strip()


def _afficher_requete_claude(parametres):
    print("\n=== CLAUDE : PARAMETRES ET PROMPTS EFFECTIFS ===", flush=True)
    print(json.dumps(parametres, ensure_ascii=False, indent=2), flush=True)


def _afficher_reponse_claude(reponse):
    print("\n=== CLAUDE : REPONSE BRUTE ET TOKENS ===", flush=True)
    print(reponse.model_dump_json(indent=2), flush=True)
    logger.info("Claude model=%s stop_reason=%s input_tokens=%s output_tokens=%s",
                reponse.model, reponse.stop_reason,
                reponse.usage.input_tokens, reponse.usage.output_tokens)


def creer_message_claude(*, client=None, **parametres):
    parametres = preparer_parametres_claude(parametres)
    _afficher_requete_claude(parametres)
    actif = (CLIENT if client is None else client).with_options(max_retries=0)
    reponse = actif.messages.create(**parametres)
    _afficher_reponse_claude(reponse)
    return reponse


class _FluxClaude:
    """Conserve le message final sans declencher deux fois les traces du moteur."""
    def __init__(self, flux):
        self._flux = flux
        self._message = None

    def get_final_message(self):
        if self._message is None:
            self._message = self._flux.get_final_message()
        return self._message

    def __getattr__(self, nom):
        return getattr(self._flux, nom)


@contextmanager
def ouvrir_flux_claude(*, client=None, **parametres):
    parametres = preparer_parametres_claude(parametres)
    _afficher_requete_claude(parametres)
    actif = (CLIENT if client is None else client).with_options(max_retries=0)
    with actif.messages.stream(**parametres) as flux:
        suivi = _FluxClaude(flux)
        try:
            yield suivi
        except BaseException:
            # Afficher un fragment recu sans masquer l'erreur initiale.
            try:
                partiel = flux.current_message_snapshot
                print("=== CLAUDE : REPONSE PARTIELLE ===", flush=True)
                print(partiel.model_dump_json(indent=2), flush=True)
            except Exception:
                pass
            raise
        else:
            _afficher_reponse_claude(suivi.get_final_message())

class BlocTronqueError(RuntimeError):
    def __init__(self, texte_partiel: str, *, apres_relance: bool = False):
        self.texte_partiel = texte_partiel
        detail = " après une seconde tentative" if apres_relance else ""
        super().__init__(f"Réponse Claude tronquée{detail}.")

def ask_claude(
    prompt: str,
    system: str = "",
    max_tokens: int = 1200,
    temperature: float = 0.7,
    stop_sequences: list[str] | None = None,
    single_attempt: bool = False,
    client=None,
) -> str:
    kwargs = {
        "model": MODEL,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "messages": [
            {"role": "user", "content": prompt}
        ],
    }

    if system:
        kwargs["system"] = [
            {"type": "text", "text": system}
        ]

    if stop_sequences:
        kwargs["stop_sequences"] = stop_sequences

    resp = creer_message_claude(client=client, **kwargs)
    logger.info("Claude stop_reason=%s", resp.stop_reason)
    logger.info("Claude input_tokens=%s", resp.usage.input_tokens)
    logger.info("Claude output_tokens=%s", resp.usage.output_tokens)

    if resp.stop_reason == "max_tokens":
        # Les appels RS utilisent une balise de fin. S'ils l'ignorent, ne pas
        # refaire l'appel : l'original est déjà facturé et serait dupliqué.
        if stop_sequences or single_attempt:
            logger.error("Claude tronqué à %s tokens, sans relance RS.", max_tokens)
            raise BlocTronqueError(extraire_texte_claude(resp))

        # Comportement historique des autres analyses Claude, inchangé.
        retry_max_tokens = int(max_tokens * 1.5)
        logger.warning(
            "Claude tronqué à %s tokens → nouvelle tentative avec %s tokens",
            max_tokens,
            retry_max_tokens,
        )
        kwargs["max_tokens"] = retry_max_tokens
        resp = creer_message_claude(client=client, **kwargs)
        logger.info("Claude RETRY stop_reason=%s", resp.stop_reason)
        logger.info("Claude RETRY input_tokens=%s", resp.usage.input_tokens)
        logger.info("Claude RETRY output_tokens=%s", resp.usage.output_tokens)
        if resp.stop_reason == "max_tokens":
            logger.error("Claude toujours tronqué après retry (%s tokens).", retry_max_tokens)
            raise BlocTronqueError(extraire_texte_claude(resp), apres_relance=True)

    if single_attempt and resp.stop_reason not in {"end_turn", "stop_sequence"}:
        raise RuntimeError("Reponse Claude non terminee : aucun rapport a livrer.")
    return extraire_texte_claude(resp)

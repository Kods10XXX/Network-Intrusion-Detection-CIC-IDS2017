"""Interface simple pour lire une décision sans tableau de métriques.

Lancement, depuis la racine du projet :

    streamlit run app.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import joblib
import pandas as pd
import streamlit as st

RACINE = Path(__file__).resolve().parent
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from nom_du_projet import config
from nom_du_projet.decision import annoter, charger_tableau

st.set_page_config(
    page_title="Détection d'intrusions",
    page_icon="◉",
    layout="wide",
)

st.markdown(
    """
    <style>
    .bloc {padding: 0.9rem 1rem; border-radius: 12px; margin: 0 0 0.7rem 0;}
    .normal {background: #e7f6ee; border-left: 6px solid #1f7a4d;}
    .attaque {background: #fdecea; border-left: 6px solid #9b2c2c;}
    .anomalie {background: #fff4e5; border-left: 6px solid #a36232;}
    .muted {color: #5c6b7a; font-size: 0.92rem;}
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_resource
def charger_modele():
    if not config.FICHIER_MODELE_AMELIORE.exists():
        return None
    return joblib.load(config.FICHIER_MODELE_AMELIORE)


def classe_css(decision: str, normal: str) -> str:
    if decision == normal:
        return "normal"
    if decision == "Anomalie non classée":
        return "anomalie"
    return "attaque"


def titre_decision(decision: str, normal: str) -> str:
    if decision == normal:
        return "Trafic normal"
    if decision == "Anomalie non classée":
        return "Alerte sans nom"
    return f"Attaque : {decision}"


def afficher_resultat(resultat: pd.DataFrame, normal: str) -> None:
    n = len(resultat)
    n_normal = int((resultat["decision"] == normal).sum())
    n_anomalie = int((resultat["decision"] == "Anomalie non classée").sum())
    n_nommees = n - n_normal - n_anomalie
    c1, c2, c3 = st.columns(3)
    c1.metric("Trafic normal", n_normal)
    c2.metric("Attaques reconnues", n_nommees)
    c3.metric("Alertes sans nom", n_anomalie)

    st.caption(
        "Une attaque reconnue est une classe déjà vue à l'entraînement. "
        "Une alerte sans nom veut dire : ce flux ne ressemble pas au trafic normal, "
        "mais le modèle ne sait pas le nommer."
    )

    for _, ligne in resultat.iterrows():
        css = classe_css(ligne["decision"], normal)
        titre = titre_decision(ligne["decision"], normal)
        etiquette = ""
        if "etiquette_fichier" in resultat.columns:
            etiquette = (
                f"<div class='muted'>Étiquette dans le fichier "
                f"(non utilisée pour décider) : {ligne['etiquette_fichier']}</div>"
            )
        st.markdown(
            f"<div class='bloc {css}'><strong>{titre}</strong>"
            f"<div>Confiance {ligne['confiance_mot']}</div>"
            f"<div>{ligne['phrase']}</div>{etiquette}</div>",
            unsafe_allow_html=True,
        )
        with st.expander("Détail du calcul, pour une question technique"):
            st.write(
                {
                    "Classe la plus probable": ligne["classe_proposee"],
                    "Confiance chiffrée": float(ligne["confiance"]),
                    "Score d'attaque du classifieur": float(ligne["score_attaque"]),
                    "Score d'isolement": float(ligne["score_isolation"]),
                    "Erreur de reconstruction": float(ligne["erreur_reconstruction"]),
                }
            )


def main() -> None:
    bundle = charger_modele()
    st.title("Détection d'un flux réseau")
    st.write(
        "Chargez des flux déjà résumés (CIC-IDS2017), ou ouvrez l'exemple du projet. "
        "Chaque ligne reçoit une phrase : trafic normal, attaque reconnue, ou alerte sans nom."
    )

    if bundle is None:
        st.error(
            "Le modèle amélioré n'est pas encore enregistré. "
            "Lancez d'abord python scripts/enregistrer_modele_ameliore.py."
        )
        return

    with st.sidebar:
        st.header("Les trois réponses")
        st.markdown("**Trafic normal.** Rien d'inhabituel par rapport aux flux Benign appris.")
        st.markdown("**Attaque reconnue.** Le nom correspond à une classe vue pendant l'entraînement.")
        st.markdown(
            "**Alerte sans nom.** Les deux détecteurs d'écart au normal sont d'accord, "
            "alors que le classifieur disait Benign."
        )
        st.header("Ce qui reste difficile")
        st.markdown(
            "Une brute force ou un bot jamais montrés à l'entraînement ressemblent "
            "encore à du trafic ordinaire. Le système ne les voit presque pas."
        )
        st.markdown(
            "Un DoS jamais vu est souvent signalé, mais sans le mot « DoS ». "
            "Une attaque web jamais vue est souvent rebaptisée PortScan."
        )
        st.markdown("Ce n'est pas une surveillance de réseau en temps réel.")

    colonne_exemple, colonne_fichier = st.columns(2)
    with colonne_exemple:
        essayer = st.button("Essayer l'exemple du projet", type="primary")
    with colonne_fichier:
        fichier = st.file_uploader("Ou déposer un CSV ou un Parquet", type=["csv", "parquet"])

    if essayer:
        if not config.FICHIER_EXEMPLE.exists():
            st.warning("Le fichier d'exemple est absent.")
        else:
            st.session_state["tableau"] = charger_tableau(config.FICHIER_EXEMPLE)
            st.session_state["source"] = "Exemple du jeu de test"
    elif fichier is not None:
        suffixe = Path(fichier.name).suffix.lower()
        temporaire = RACINE / "reports" / "soutenance" / f"_import{suffixe}"
        temporaire.write_bytes(fichier.getvalue())
        st.session_state["tableau"] = charger_tableau(temporaire)
        st.session_state["source"] = fichier.name

    tableau = st.session_state.get("tableau")
    if tableau is None:
        st.info("Aucune analyse pour le moment. L'exemple contient un flux de chaque grande classe.")
        return

    st.subheader(st.session_state.get("source", "Flux"))
    if len(tableau) > 40:
        st.warning("Seuls les 40 premiers flux sont affichés, pour garder l'écran lisible.")
        tableau = tableau.head(40)
    try:
        resultat = annoter(tableau, bundle)
    except ValueError as erreur:
        st.error(str(erreur))
        return
    afficher_resultat(resultat, bundle["label_normal"])

    with st.expander("Ce qui a changé par rapport à la forêt seule"):
        resume = bundle.get("resume", {})
        if resume:
            st.write(
                f"Sur le jeu de test, {resume['rappel_attaque']:.1%} des attaques sont signalées, "
                f"et {resume['fpr']:.1%} du trafic normal déclenche une alerte. "
                "La forêt précédente signalait 99,7 % des attaques, avec 2,2 % de fausses alertes "
                "rien que pour elle, et 9,2 % une fois combinée aux détecteurs."
            )
            st.write(
                "Bot, quand la classe a été vue : le F1 passe de 0,67 à 0,92. "
                "Les attaques web restent le point faible, même après ce changement."
            )
        st.write(
            "Les chiffres détaillés, les matrices et les graphiques restent dans le rapport PDF. "
            "Cet écran sert à montrer une décision, pas à relire toute l'évaluation."
        )


if __name__ == "__main__":
    main()
else:
    main()

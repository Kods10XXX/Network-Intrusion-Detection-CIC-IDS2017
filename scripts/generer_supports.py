"""Génère la présentation et le rapport à partir des sorties déjà calculées.

Les figures viennent de reports/figures. Les chiffres viennent des tableaux
de reports/tables et du modèle enregistré. Rien n'est recalculé.

    python scripts/generer_supports.py
"""

from __future__ import annotations

from pathlib import Path

import joblib
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt
from reportlab.lib.colors import HexColor, white
from reportlab.lib.enums import TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate,
    CondPageBreak,
    Frame,
    KeepTogether,
    ListFlowable,
    ListItem,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.platypus import Image as RLImage

RACINE = Path(__file__).resolve().parents[1]
FIGURES = RACINE / "reports" / "figures"
SORTIE = RACINE / "reports" / "soutenance"
PPTX = SORTIE / "presentation.pptx"
PDF = SORTIE / "rapport.pdf"

NAVY = RGBColor(0x0E, 0x2A, 0x47)
TEAL = RGBColor(0x1A, 0x6B, 0x7A)
SAND = RGBColor(0xA3, 0x62, 0x32)
INK = RGBColor(0x1C, 0x24, 0x30)
MUTED = RGBColor(0x5C, 0x6B, 0x7A)
BG = RGBColor(0xF6, 0xF4, 0xEF)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
CARD_LINE = RGBColor(0xE2, 0xE0, 0xDA)
PALE = RGBColor(0xE7, 0xEE, 0xF2)
CREAM = RGBColor(0xFB, 0xF7, 0xF1)

W = Inches(13.333)
H = Inches(7.5)
TOTAL = 17


def _font(run, size, color, bold=False, italic=False, name="Calibri"):
    run.font.name = name
    run.font.size = Pt(size)
    run.font.color.rgb = color
    run.font.bold = bold
    run.font.italic = italic
    run._r.get_or_add_rPr().set(qn("a:latin"), name)


def _anchor(tf, anchor):
    valeurs = {
        MSO_ANCHOR.TOP: "t",
        MSO_ANCHOR.MIDDLE: "ctr",
        MSO_ANCHOR.BOTTOM: "b",
    }
    tf._txBody.bodyPr.set("anchor", valeurs[anchor])


def fond(slide, couleur):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = couleur


def forme(slide, gauche, haut, largeur, hauteur, remplissage, ligne=None):
    shape = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, gauche, haut, largeur, hauteur
    )
    shape.adjustments[0] = 0.08
    shape.fill.solid()
    shape.fill.fore_color.rgb = remplissage
    if ligne is None:
        shape.line.fill.background()
    else:
        shape.line.color.rgb = ligne
        shape.line.width = Pt(1)
    return shape


def texte(slide, gauche, haut, largeur, hauteur, contenu, taille=18, couleur=INK,
          gras=False, italique=False, align=PP_ALIGN.LEFT, ancre=MSO_ANCHOR.TOP,
          interligne=1.0):
    """contenu : chaîne, ou liste de chaînes, ou liste de listes de runs."""
    box = slide.shapes.add_textbox(gauche, haut, largeur, hauteur)
    tf = box.text_frame
    tf.word_wrap = True
    tf.auto_size = None
    tf.margin_left = Emu(0)
    tf.margin_right = Emu(0)
    tf.margin_top = Emu(0)
    tf.margin_bottom = Emu(0)
    _anchor(tf, ancre)

    if isinstance(contenu, str):
        paragraphes = [[(contenu, taille, couleur, gras, italique)]]
    elif contenu and isinstance(contenu[0], str):
        paragraphes = [[(ligne, taille, couleur, gras, italique)] for ligne in contenu]
    else:
        paragraphes = contenu

    for i, runs in enumerate(paragraphes):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(3)
        p.line_spacing = interligne
        for morceau in runs:
            label, t, c, b = morceau[:4]
            ital = morceau[4] if len(morceau) > 4 else False
            run = p.add_run()
            run.text = label
            _font(run, t, c, b, ital)
    return box


def notes(slide, contenu):
    slide.notes_slide.notes_text_frame.text = contenu.strip()


def chrome(slide, titre, numero, surtitre=None):
    fond(slide, BG)
    bande = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, W, Inches(0.08))
    bande.fill.solid()
    bande.fill.fore_color.rgb = TEAL
    bande.line.fill.background()
    y = Inches(0.22)
    if surtitre:
        texte(slide, Inches(0.48), y, Inches(10), Inches(0.26), surtitre,
              taille=12, couleur=TEAL, gras=True)
        y = Inches(0.46)
    texte(slide, Inches(0.46), y, Inches(12.2), Inches(0.48), titre,
          taille=28, couleur=NAVY, gras=True)
    texte(
        slide, Inches(0.48), Inches(7.15), Inches(9.5), Inches(0.24),
        "CIC-IDS2017   ·   détection d'intrusions   ·   Master 2",
        taille=11, couleur=MUTED,
    )
    texte(
        slide, Inches(11.6), Inches(7.15), Inches(1.25), Inches(0.24),
        f"{numero}  /  {TOTAL}",
        taille=11, couleur=MUTED, align=PP_ALIGN.RIGHT,
    )


def ajuster(chemin, max_w, max_h):
    with Image.open(chemin) as image:
        largeur, hauteur = image.size
    echelle = min(max_w / largeur, max_h / hauteur)
    return int(largeur * echelle), int(hauteur * echelle)


def image(slide, nom, gauche, haut, max_w, max_h):
    chemin = FIGURES / nom
    largeur, hauteur = ajuster(chemin, max_w, max_h)
    pad = Inches(0.06)
    forme(
        slide, gauche, haut, largeur + 2 * pad, hauteur + 2 * pad, WHITE, CARD_LINE
    )
    slide.shapes.add_picture(str(chemin), gauche + pad, haut + pad, largeur, hauteur)
    return largeur + 2 * pad, hauteur + 2 * pad


def cellule(cell, valeur, gras=False, taille=12, couleur=INK, fond_cell=WHITE,
            align=PP_ALIGN.CENTER):
    cell.text = str(valeur)
    tf = cell.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = align
    run = p.runs[0]
    _font(run, taille, couleur, gras)
    cell.vertical_anchor = MSO_ANCHOR.MIDDLE
    cell.margin_left = Inches(0.05)
    cell.margin_right = Inches(0.05)
    cell.margin_top = Inches(0.03)
    cell.margin_bottom = Inches(0.03)
    cell.fill.solid()
    cell.fill.fore_color.rgb = fond_cell


def tableau(slide, gauche, haut, largeur, hauteur, lignes, tailles, taille_police=12):
    shape = slide.shapes.add_table(len(lignes), len(lignes[0]), gauche, haut, largeur, hauteur)
    table = shape.table
    for i, largeur_col in enumerate(tailles):
        table.columns[i].width = largeur_col
    for r, ligne in enumerate(lignes):
        for c, valeur in enumerate(ligne):
            if r == 0:
                cellule(table.cell(r, c), valeur, gras=True, taille=taille_police,
                        couleur=WHITE, fond_cell=NAVY)
            else:
                fond_cell = PALE if r % 2 == 0 else WHITE
                align = PP_ALIGN.LEFT if c == 0 else PP_ALIGN.CENTER
                cellule(table.cell(r, c), valeur, taille=taille_police, fond_cell=fond_cell,
                        align=align)
    return shape


def slide_titre(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    fond(slide, BG)
    panneau = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, Inches(7.15), H)
    panneau.fill.solid()
    panneau.fill.fore_color.rgb = NAVY
    panneau.line.fill.background()
    accent = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(7.15), 0, Inches(0.09), H)
    accent.fill.solid()
    accent.fill.fore_color.rgb = TEAL
    accent.line.fill.background()

    texte(slide, Inches(0.55), Inches(1.35), Inches(6.2), Inches(0.3),
          "PROJET DE MACHINE LEARNING   ·   MASTER 2", taille=13, couleur=RGBColor(0x9F, 0xD0, 0xD6), gras=True)
    texte(slide, Inches(0.55), Inches(1.85), Inches(6.3), Inches(1.8),
          "Détection d'intrusions\nréseau", taille=40, couleur=WHITE, gras=True)
    texte(slide, Inches(0.55), Inches(4.05), Inches(6.1), Inches(1.1),
          "Un système hybride sur les flux CIC-IDS2017 :\nforêt aléatoire, Isolation Forest et autoencodeur.",
          taille=18, couleur=RGBColor(0xD5, 0xE4, 0xEA))
    texte(slide, Inches(0.55), Inches(6.55), Inches(6.1), Inches(0.4),
          "Méthode CRISP-DM    ·    décembre 2026", taille=14, couleur=RGBColor(0x9F, 0xD0, 0xD6))

    texte(slide, Inches(7.7), Inches(1.5), Inches(5.1), Inches(0.4),
          "Ce que le système décide", taille=16, couleur=TEAL, gras=True)
    cartes = [
        ("1", "Une classe", "La forêt nomme une attaque déjà vue pendant l'entraînement."),
        ("2", "Un score d'anomalie", "Deux détecteurs mesurent l'écart au trafic normal, sans le nommer."),
        ("3", "Une décision hybride", "Classe connue, anomalie non classée, ou Benign."),
    ]
    y = Inches(2.15)
    for numero, titre, detail in cartes:
        forme(slide, Inches(7.7), y, Inches(5.05), Inches(1.35), WHITE, CARD_LINE)
        texte(slide, Inches(7.9), y + Inches(0.18), Inches(0.5), Inches(0.4),
              numero, taille=20, couleur=TEAL, gras=True)
        texte(slide, Inches(8.5), y + Inches(0.18), Inches(4.0), Inches(0.36),
              titre, taille=18, couleur=NAVY, gras=True)
        texte(slide, Inches(8.5), y + Inches(0.58), Inches(4.0), Inches(0.6),
              detail, taille=14, couleur=INK)
        y += Inches(1.5)
    notes(slide, """
À dire (40 secondes).
Je travaille sur des flux déjà résumés, pas sur des paquets bruts. La question est double : nommer une attaque que le modèle a déjà vue, et signaler une famille qui a été retirée de l'entraînement supervisé. Le système répond trois choses : un nom de classe, un score d'anomalie, et une décision hybride. Ce n'est pas un IDS branché sur un réseau.
""")


def slide_question(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    chrome(slide, "La question, et ce qu'elle n'est pas", 2, "COMPRÉHENSION MÉTIER")
    blocs = [
        (TEAL, "Question", "Peut-on, à partir des caractéristiques CICFlowMeter, distinguer le trafic normal des attaques connues, et signaler une famille retirée de la forêt ?"),
        (NAVY, "Décision visée", "Pour un flux déjà transformé : la classe proposée par la forêt, un score d'anomalie, puis Benign, un nom connu, ou « Anomalie non classée »."),
        (SAND, "Hors périmètre", "Pas de lecture de PCAP, pas de surveillance en temps réel. L'expérience « famille non vue » est une simulation interne à CIC-IDS2017."),
    ]
    y = Inches(1.25)
    for couleur, titre, corps in blocs:
        forme(slide, Inches(0.48), y, Inches(12.35), Inches(1.7), WHITE, CARD_LINE)
        barre = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.48), y, Inches(0.1), Inches(1.7))
        barre.fill.solid()
        barre.fill.fore_color.rgb = couleur
        barre.line.fill.background()
        texte(slide, Inches(0.85), y + Inches(0.22), Inches(11.6), Inches(0.36),
              titre, taille=18, couleur=couleur, gras=True)
        texte(slide, Inches(0.85), y + Inches(0.66), Inches(11.6), Inches(0.8),
              corps, taille=16, couleur=INK)
        y += Inches(1.88)
    notes(slide, """
À dire (45 secondes).
Une ligne du jeu n'est pas un paquet. C'est un flux : la statistique de tous les paquets d'une même connexion. CICFlowMeter a déjà calculé environ 70 nombres : durées, tailles, intervalles, drapeaux TCP, fenêtres.
Le critère de réussite du projet est de comparer les modèles avec des métriques adaptées au déséquilibre, de documenter la famille non vue sans fuite, et d'énoncer les limites. Il n'y a pas de seuil imposé par un exploitant réseau.
Si on insiste : une alerte sur une famille absente de l'entraînement ne prouve pas qu'une attaque inconnue, hors de ce jeu, serait détectée.
""")


def slide_donnees(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    chrome(slide, "D'où viennent les 436 458 flux", 3, "DONNÉES")
    chiffres = [
        ("8", "journées", "Un fichier Parquet par jour d'attaque, version sans métadonnées."),
        ("15", "classes", "Benign et 14 attaques : DoS, DDoS, brute force, web, scan, bot."),
        ("100 000", "flux Benign", "Toutes les attaques sont gardées. Le normal est sous-échantillonné."),
        ("23 %", "de Benign", "L'échantillon est donc dominé par les attaques. L'accuracy en dépend."),
    ]
    x = Inches(0.48)
    for valeur, legende, detail in chiffres:
        forme(slide, x, Inches(1.25), Inches(3.0), Inches(2.55), WHITE, CARD_LINE)
        texte(slide, x + Inches(0.18), Inches(1.4), Inches(2.65), Inches(0.55),
              valeur, taille=28, couleur=TEAL, gras=True)
        texte(slide, x + Inches(0.18), Inches(2.0), Inches(2.65), Inches(0.35),
              legende, taille=15, couleur=NAVY, gras=True)
        texte(slide, x + Inches(0.18), Inches(2.42), Inches(2.65), Inches(1.15),
              detail, taille=13, couleur=INK)
        x += Inches(3.18)
    forme(slide, Inches(0.48), Inches(4.05), Inches(12.35), Inches(2.85), WHITE, CARD_LINE)
    texte(slide, Inches(0.75), Inches(4.25), Inches(11.8), Inches(0.35),
          "Pourquoi couper le trafic normal", taille=18, couleur=NAVY, gras=True)
    texte(slide, Inches(0.75), Inches(4.75), Inches(11.8), Inches(1.85), [
        "Le jeu complet compte environ 2,2 millions de flux. La machine du projet n'a pas la mémoire pour tout garder.",
        "Le rappel d'attaque est calculé seulement sur les attaques. Le taux de faux positifs est calculé seulement sur le Benign.",
        "L'accuracy et la précision, elles, changent si la part de Benign change. Elles ne se citent pas seules.",
    ], taille=16, couleur=INK)
    notes(slide, """
À dire (70 secondes).
Huit fichiers : lundi seulement Benign, mardi la brute force, mercredi les DoS, jeudi l'infiltration et les attaques web, vendredi le botnet, le port scan et le DDoS.
Je garde toutes les attaques lues et 100 000 flux normaux tirés au hasard. Après nettoyage, il reste 436 458 flux. DoS Hulk et DDoS en font à eux deux près de 70 %. Le Benign n'est plus majoritaire : 23 %. Dans un vrai réseau ce serait l'inverse.
Conséquence directe : une accuracy de 99 % est facile à obtenir en classant bien Hulk et DDoS. Le taux de faux positifs, lui, ne dépend pas de cette proportion, parce qu'il est calculé uniquement sur les flux Benign.
""")


def slide_distribution(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    chrome(slide, "Deux classes portent presque tout l'effectif", 4, "ÉCHANTILLON")
    image(slide, "distribution_classes.png", Inches(0.4), Inches(1.2), Inches(8.5), Inches(5.7))
    forme(slide, Inches(9.15), Inches(1.35), Inches(3.75), Inches(5.4), WHITE, CARD_LINE)
    texte(slide, Inches(9.35), Inches(1.55), Inches(3.4), Inches(0.7),
          "Lecture de la figure", taille=16, couleur=NAVY, gras=True)
    texte(slide, Inches(9.35), Inches(2.3), Inches(3.4), Inches(4.1), [
        "DoS Hulk : 172 833 flux, 40 %.",
        "DDoS : 128 014 flux, 29 %.",
        "Benign : 100 000 flux, 23 %.",
        "GoldenEye, les Patator et les DoS lents : quelques milliers.",
        "Infiltration : 36. Heartbleed : 11. Un score sur ces deux classes ne se généralise pas.",
    ], taille=14, couleur=INK)
    notes(slide, """
À dire (40 secondes), en montrant la figure.
La barre du haut est DoS Hulk, puis DDoS, puis Benign. Tout le reste est petit à côté. C'est pour cela que l'accuracy globale est un mauvais résumé : elle est tirée par les deux premières barres.
Heartbleed et Infiltration sont en bas, presque invisibles. Je les laisserai de côté dans l'expérience de famille non vue, parce qu'en dessous de 500 flux l'estimation n'est pas stable. Ils restent dans l'évaluation multiclasse, avec un support de 2 et 7 flux sur le test : je le dirai comme une limite, pas comme une performance.
""")


def slide_preparation(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    chrome(slide, "Nettoyage, puis une séparation sans copie", 5, "PRÉPARATION")
    forme(slide, Inches(0.45), Inches(1.22), Inches(6.15), Inches(5.65), WHITE, CARD_LINE)
    texte(slide, Inches(0.7), Inches(1.4), Inches(5.7), Inches(0.4),
          "Mêmes règles que le notebook 02", taille=18, couleur=NAVY, gras=True)
    texte(slide, Inches(0.7), Inches(1.95), Inches(5.7), Inches(4.6), [
        "Infinis remplacés, puis valeurs manquantes mises à 0.",
        "Trois longueurs d'en-tête négatives mises à 0.",
        "Les −1 des fenêtres TCP sont conservés : ils marquent une fenêtre absente.",
        "Étiquettes Web Attack réparées (caractère cassé dans le fichier d'origine).",
        "Doublons stricts supprimés.",
        "Un même vecteur avec deux étiquettes différentes est retiré.",
        "8 colonnes constantes retirées. Il reste 69 variables.",
    ], taille=15, couleur=INK)
    forme(slide, Inches(6.8), Inches(1.22), Inches(6.05), Inches(5.65), WHITE, CARD_LINE)
    texte(slide, Inches(7.05), Inches(1.4), Inches(5.6), Inches(0.4),
          "Groupes, pas des lignes au hasard", taille=18, couleur=NAVY, gras=True)
    texte(slide, Inches(7.05), Inches(1.95), Inches(5.6), Inches(2.5), [
        "Des flux ont des caractéristiques identiques. Un tirage ligne par ligne mettrait la copie des deux côtés.",
        "Le split est fait sur le groupe, et il est stratifié.",
        "La validation ne sert qu'à fixer les seuils.",
    ], taille=15, couleur=INK)
    reps = [("279 332", "train"), ("69 834", "validation"), ("87 292", "test")]
    x = Inches(7.05)
    for valeur, legende in reps:
        texte(slide, x, Inches(4.7), Inches(1.8), Inches(0.4), valeur, taille=18, couleur=TEAL, gras=True)
        texte(slide, x, Inches(5.15), Inches(1.8), Inches(0.3), legende, taille=13, couleur=MUTED)
        x += Inches(1.9)
    texte(slide, Inches(7.05), Inches(5.7), Inches(5.5), Inches(0.8),
          "Le test ne sert ni à l'entraînement, ni au choix des seuils, ni au réglage.",
          taille=14, couleur=SAND, gras=True)
    notes(slide, """
À dire (70 secondes).
Le point technique à défendre est le groupe. Si deux lignes ont exactement les mêmes 69 nombres, elles vont ensemble en train, en validation ou en test. Sinon le modèle reconnaît une copie, et le score est gonflé.
Deux compléments par rapport au premier notebook de split. D'abord, si le même vecteur porte deux labels différents, je le retire : il ne peut pas être à la fois normal et une attaque. Ensuite, je réserve une validation. L'ancien GroupShuffleSplit évitait déjà la fuite, mais il ne gardait pas de jeu pour choisir les seuils sans toucher au test.
Les −1 des fenêtres TCP ne sont pas des erreurs. Dans ce jeu, −1 veut dire « pas de fenêtre ». Je ne les mets pas à zéro. Je mets à zéro seulement trois longueurs d'en-tête, qui ne peuvent pas être négatives.
Les huit colonnes retirées sont des taux bulk et deux drapeaux arrière, constants sur l'entraînement. Une colonne sans variation ne coupe aucun arbre.
""")


def slide_modeles(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    chrome(slide, "Trois modèles, une règle lisible", 6, "MODÉLISATION")
    colonnes = [
        ("Forêt aléatoire", "Classes déjà vues", [
            "60 arbres, profondeur 16, feuille d'au moins 5 flux.",
            "class_weight = balanced_subsample.",
            "Plafond de 25 000 flux par classe : 97 792 flux, 21 s.",
            "Score d'attaque = 1 − P(Benign).",
        ]),
        ("Isolation Forest", "Écart au normal", [
            "Entraînée sur 40 000 flux Benign seulement.",
            "100 arbres. Le signe du score sklearn est inversé.",
            "Plus le score est grand, plus le flux est inhabituel.",
            "Seuil fixé à −0,103.",
        ]),
        ("Autoencodeur", "Erreur de reconstruction", [
            "MLP 32 → 8 → 32, pas TensorFlow.",
            "Il apprend à recopier 30 000 flux Benign.",
            "L'erreur est l'écart quadratique moyen.",
            "Seuil fixé à 1,457.",
        ]),
    ]
    x = Inches(0.4)
    for titre, sous, puces in colonnes:
        forme(slide, x, Inches(1.18), Inches(4.15), Inches(3.55), WHITE, CARD_LINE)
        texte(slide, x + Inches(0.18), Inches(1.32), Inches(3.8), Inches(0.36),
              titre, taille=18, couleur=NAVY, gras=True)
        texte(slide, x + Inches(0.18), Inches(1.7), Inches(3.8), Inches(0.3),
              sous, taille=13, couleur=TEAL, gras=True)
        texte(slide, x + Inches(0.18), Inches(2.15), Inches(3.8), Inches(2.4),
              puces, taille=13, couleur=INK)
        x += Inches(4.3)
    forme(slide, Inches(0.4), Inches(4.9), Inches(12.55), Inches(2.0), NAVY)
    texte(slide, Inches(0.65), Inches(5.05), Inches(12.1), Inches(0.32),
          "Règle hybride, sans stacking", taille=16, couleur=RGBColor(0x9F, 0xD0, 0xD6), gras=True)
    texte(slide, Inches(0.65), Inches(5.45), Inches(12.1), Inches(1.25),
          "1. Si la forêt annonce une attaque, on garde ce nom.\n"
          "2. Sinon, si l'Isolation Forest dépasse −0,103 ou si l'erreur dépasse 1,457 : Anomalie non classée.\n"
          "3. Sinon : Benign.    Les deux seuils sont le quantile 95 % du Benign de validation.",
          taille=15, couleur=WHITE)
    notes(slide, """
À dire (2 minutes). C'est la slide à maîtriser.
La forêt est le seul modèle qui donne un nom. Elle voit toutes les classes, avec un plafond pour que Hulk n'occupe pas tout l'entraînement, et un poids par classe pour que Bot et XSS ne disparaissent pas. Le score d'attaque est un moins la probabilité Benign. Il sert à la courbe précision-rappel. La décision, elle, est la classe gagnante.
L'Isolation Forest et l'autoencodeur ne voient que du Benign. Le scaler aussi : il est ajusté sur le trafic normal d'entraînement, pour que les variables soient en écarts-types du normal.
Détail qu'on peut me demander : scikit-learn renvoie un score d'Isolation Forest positif quand le point est normal. J'inverse le signe. Le seuil n'est pas zéro. Il vaut −0,103. Un flux à −0,20 est encore du côté normal. Un flux à +0,08 est au-dessus du seuil.
L'autoencodeur est un MLPRegressor de scikit-learn, couches 32, 8, 32. Le goulot de 8 compresse les 69 variables. Il est entraîné à recopier le Benign. Seuil d'erreur : 1,457, soit le quantile 95 % des erreurs sur le Benign de validation. Objectif affiché avant le test : environ 5 % de faux positifs par détecteur.
La règle est un ou logique, pas un deuxième modèle. L'union augmente le rappel et le taux de faux positifs. Je montre les deux.
contamination = 0,01 dans l'Isolation Forest ne choisit pas l'alerte. Il décale un peu l'échelle du score. L'alerte, c'est le quantile.
""")


def slide_comparaison_figure(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    chrome(slide, "Sur les attaques vues, la forêt porte le résultat", 7, "JEU DE TEST")
    image(slide, "comparaison_modeles.png", Inches(0.35), Inches(1.2), Inches(8.3), Inches(5.7))
    forme(slide, Inches(8.9), Inches(1.35), Inches(4.0), Inches(5.4), WHITE, CARD_LINE)
    texte(slide, Inches(9.1), Inches(1.55), Inches(3.65), Inches(0.6),
          "Ce que les barres disent", taille=16, couleur=NAVY, gras=True)
    texte(slide, Inches(9.1), Inches(2.25), Inches(3.65), Inches(4.2), [
        "Orange : rappel d'attaque. La forêt et l'hybride sont au plafond.",
        "Bleu : macro-F1. Vide pour les deux détecteurs, qui ne nomment pas de classe.",
        "Rouge : PR-AUC, proche de 1 pour la forêt.",
        "Vert : taux de faux positifs. Il reste bas pour la forêt et monte pour l'hybride.",
        "L'Isolation Forest a le rappel le plus bas : 52 %.",
    ], taille=14, couleur=INK)
    notes(slide, """
À dire (50 secondes).
Quatre métriques, quatre modèles, uniquement sur le test. Le test n'a servi à rien d'autre.
La barre orange est le rappel : parmi les vrais flux d'attaque, quelle part déclenche une alerte. Forêt 99,7 %, hybride 99,8 %. L'autoencodeur 77 %, l'Isolation Forest 52 %.
La barre bleue, le macro-F1, moyenne les classes à parts égales. Elle manque pour les détecteurs d'anomalies : ils n'ont pas de nom de classe à comparer à l'étiquette.
La barre verte est le prix : la part du Benign qui sonne quand même. Elle est petite pour la forêt, visible pour l'hybride. C'est le compromis de l'union des deux seuils.
La légende du graphique se place dans la zone vide de l'Isolation Forest, là où le macro-F1 n'existe pas. Les valeurs exactes sont sur la slide suivante.
""")


def slide_chiffres(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    chrome(slide, "Les quatre chiffres à citer", 8, "JEU DE TEST  ·  87 292 FLUX")
    lignes = [
        ["Modèle", "Rappel attaque", "FPR", "Macro-F1", "PR-AUC"],
        ["Random Forest", "99,7 %", "2,2 %", "0,84", "1,00"],
        ["Isolation Forest", "52,2 %", "4,8 %", "—", "0,96"],
        ["Autoencodeur", "77,1 %", "4,9 %", "—", "0,96"],
        ["Hybride", "99,8 %", "9,2 %", "0,78", "1,00"],
    ]
    largeur = Inches(12.3)
    cols = [Inches(3.1), Inches(2.3), Inches(2.3), Inches(2.3), Inches(2.3)]
    tableau(slide, Inches(0.5), Inches(1.3), largeur, Inches(3.15), lignes, cols, taille_police=15)
    forme(slide, Inches(0.5), Inches(4.7), Inches(6.0), Inches(2.15), WHITE, CARD_LINE)
    texte(slide, Inches(0.7), Inches(4.88), Inches(5.6), Inches(0.35),
          "Accuracy forêt : 98,9 %", taille=16, couleur=NAVY, gras=True)
    texte(slide, Inches(0.7), Inches(5.35), Inches(5.6), Inches(1.3),
          "Elle dépend de la part de Benign. Ici les attaques sont majoritaires. Avec 1 % d'attaques et le même FPR de 2,2 %, la précision tomberait vers 30 %.",
          taille=14, couleur=INK)
    forme(slide, Inches(6.7), Inches(4.7), Inches(6.1), Inches(2.15), WHITE, CARD_LINE)
    texte(slide, Inches(6.9), Inches(4.88), Inches(5.7), Inches(0.35),
          "Macro-F1 hybride : 0,78", taille=16, couleur=NAVY, gras=True)
    texte(slide, Inches(6.9), Inches(5.35), Inches(5.7), Inches(1.3),
          "« Anomalie non classée » n'est le nom d'aucune étiquette. Le F1 multiclasse compte donc un échec. Le rappel et le FPR décrivent l'alerte.",
          taille=14, couleur=INK)
    notes(slide, """
À dire (70 secondes). Apprendre ces quatre lignes.
Forêt : je détecte 99,7 % des attaques du test, et 2,2 % du trafic normal sonne. Macro-F1 0,84, plus bas que l'accuracy, parce que Bot et les attaques web pèsent autant que Hulk.
Isolation Forest : au seuil choisi, 52 % des attaques et 4,8 % de faux positifs. C'est cohérent avec la cible de 5 % sur la validation.
Autoencodeur : 77 % de rappel, 4,9 % de faux positifs. Meilleur détecteur non supervisé des deux, sur ce jeu.
Hybride : le rappel ne bouge presque plus, 99,8 %. Le FPR passe à 9,2 %. On paie les faux positifs des deux détecteurs en plus de ceux de la forêt. Le macro-F1 baisse à 0,78 à cause du libellé « Anomalie non classée ».
Phrase sur l'accuracy, si on me la renvoie : à prévalence réelle de 1 % d'attaques, précision ≈ rappel × 0,01 / (rappel × 0,01 + FPR × 0,99). Pour la forêt, cela donne environ 32 %. Le chiffre 99 % de précision du tableau est celui de cet échantillon, où l'attaque est majoritaire.
PR-AUC : aire sous la courbe précision-rappel du score continu. Proche de 1, les attaques se rangent avant le Benign quand on trie par score. Elle ne dépend pas d'un seul seuil.
""")


def slide_matrice_rf(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    chrome(slide, "La forêt nomme bien les classes nombreuses", 9, "MATRICE DE CONFUSION")
    image(slide, "matrice_random_forest.png", Inches(0.3), Inches(1.15), Inches(7.3), Inches(5.85))
    forme(slide, Inches(7.85), Inches(1.3), Inches(5.0), Inches(5.55), WHITE, CARD_LINE)
    texte(slide, Inches(8.05), Inches(1.48), Inches(4.65), Inches(0.4),
          "Où regarder dans la matrice", taille=16, couleur=NAVY, gras=True)
    texte(slide, Inches(8.05), Inches(2.05), Inches(4.65), Inches(4.5), [
        "Lignes : étiquette réelle. Colonnes : prédiction.",
        "DDoS, Hulk, GoldenEye, Slowhttptest, Slowloris, FTP et SSH : F1 entre 0,98 et 1,00.",
        "Bot : rappel 0,99, précision 0,50. La forêt le trouve et le nomme trop souvent.",
        "Web Attack Brute Force : F1 0,62. XSS : 0,44. SQL injection : 4 flux.",
        "Heartbleed : 2 flux au test. Infiltration : 7. Pas une conclusion.",
    ], taille=14, couleur=INK)
    notes(slide, """
À dire (50 secondes).
La diagonale est pleine pour les attaques volumineuses et pour les Patator. C'est le régime où la forêt a eu assez d'exemples.
Bot, support 287 au test : elle en rate très peu, mais la moitié de ses prédictions « Bot » sont autre chose. F1 0,67. Je ne dis pas que Bot est résolu.
Les trois attaques web sont le point faible des classes quand même assez présentes : Brute Force F1 0,62 sur 294 flux, XSS 0,44 sur 130, SQL 0,29 sur 4 flux. Elles ressemblent à du trafic web normal, et elles sont rares.
Benign : précision 0,99, rappel 0,98. Le rappel Benign de 0,98 est le complémentaire du FPR : environ 2 % du normal est classé comme une attaque.
""")


def slide_matrice_hybride(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    chrome(slide, "Une alerte sans nom n'est pas une classe", 10, "MATRICE DU SYSTÈME HYBRIDE")
    image(slide, "matrice_hybride.png", Inches(0.3), Inches(1.15), Inches(7.3), Inches(5.85))
    forme(slide, Inches(7.85), Inches(1.3), Inches(5.0), Inches(5.55), WHITE, CARD_LINE)
    texte(slide, Inches(8.05), Inches(1.48), Inches(4.65), Inches(0.7),
          "Colonne « Anomalie non classée »", taille=16, couleur=NAVY, gras=True)
    texte(slide, Inches(8.05), Inches(2.3), Inches(4.65), Inches(4.2), [
        "La forêt avait répondu Benign.",
        "L'Isolation Forest ou l'autoencodeur a dépassé son seuil.",
        "Le vrai label n'est presque jamais ce libellé : il n'existe pas dans le jeu.",
        "D'où le macro-F1 à 0,78, alors que le rappel d'alerte est à 99,8 %.",
        "Le FPR de 9,2 % se voit sur la ligne Benign, hors de la diagonale.",
    ], taille=15, couleur=INK)
    notes(slide, """
À dire (40 secondes).
Cette matrice ajoute une colonne qui n'existe pas dans les données. Chaque case de cette colonne est un flux que la forêt a appelé Benign et qu'un des deux détecteurs a repris.
Si le flux était vraiment une attaque, l'alerte est utile, mais le nom est faux au sens du F1 multiclasse. Si le flux était Benign, c'est un faux positif de plus.
Je ne présente donc pas 0,78 comme « l'hybride est moins bon ». Je dis : il alerte un peu plus, il se trompe de nom dès qu'il sort du vocabulaire de la forêt, et il sonne sur 9 % du normal au lieu de 2 %.
""")


def slide_variables(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    chrome(slide, "Quelles variables le calcul utilise", 11, "IMPORTANCE ET SHAP")
    image(slide, "importance_random_forest.png", Inches(0.35), Inches(1.15), Inches(6.35), Inches(4.55))
    image(slide, "shap_random_forest.png", Inches(6.7), Inches(1.15), Inches(6.35), Inches(4.55))
    forme(slide, Inches(0.45), Inches(5.9), Inches(12.45), Inches(1.05), WHITE, CARD_LINE)
    texte(slide, Inches(0.65), Inches(6.05), Inches(12.1), Inches(0.8),
          "À gauche, les coupes qui réduisent l'impureté des arbres. À droite, l'amplitude SHAP moyenne sur 80 flux de test. L'ordre change. Les deux décrivent le modèle. Aucun des deux n'établit qu'une variable cause l'attaque.",
          taille=14, couleur=INK)
    notes(slide, """
À dire (45 secondes).
À gauche, l'importance par impureté. En tête : Init Bwd Win Bytes, la fenêtre TCP initiale annoncée par le destinataire. Puis la taille max des paquets dans le sens émetteur, la taille min de segment, la durée du flux, la longueur d'en-tête.
À droite, SHAP sur 80 flux de test seulement. La variable en tête devient Fwd Seg Size Min, puis les dispersions de taille de paquets. L'ordre n'est pas le même. C'est normal : ce n'est pas le même calcul, ni le même ensemble de flux.
Phrase obligatoire : ces graphiques disent de quoi le modèle se sert. Ils ne disent pas la cause de l'attaque. SHAP est une contribution au score, calculée à l'intérieur du modèle.
Si on insiste sur une variable : la fenêtre TCP initiale et les tailles de paquets séparent, dans ce jeu, un flux volumineux d'un flux ordinaire. C'est une description statistique, pas un mécanisme prouvé.
""")


def slide_scores(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    chrome(slide, "Le seuil est fixé avant de voir le test", 12, "DISTRIBUTIONS DE SCORES")
    image(slide, "scores_isolation_forest.png", Inches(0.35), Inches(1.15), Inches(6.4), Inches(4.15))
    image(slide, "scores_autoencodeur.png", Inches(6.7), Inches(1.15), Inches(6.2), Inches(4.15))
    forme(slide, Inches(0.45), Inches(5.5), Inches(6.2), Inches(1.45), WHITE, CARD_LINE)
    texte(slide, Inches(0.65), Inches(5.65), Inches(5.85), Inches(1.15),
          "Isolation Forest. Seuil = −0,103.\nUn score négatif peut encore être une alerte. Le zéro n'est pas la frontière.",
          taille=14, couleur=INK)
    forme(slide, Inches(6.8), Inches(5.5), Inches(6.05), Inches(1.45), WHITE, CARD_LINE)
    texte(slide, Inches(7.0), Inches(5.65), Inches(5.7), Inches(1.15),
          "Autoencodeur. Seuil = 1,457, contre le pic de gauche. Quelques erreurs extrêmes étirent l'axe jusqu'à 600 : le seuil et le Benign sont écrasés à l'origine.",
          taille=14, couleur=INK)
    notes(slide, """
À dire (50 secondes).
Chaque figure superpose le Benign et les attaques du test. Le trait vertical est le seuil calculé sur le Benign de validation, au quantile 95 %. Je ne l'ai pas déplacé après avoir vu ces histogrammes.
Pour l'Isolation Forest, beaucoup de scores sont négatifs, y compris des attaques. Le seuil est à −0,103. Tout ce qui est à droite du trait sonne. Comme les deux histogrammes se recouvrent, le rappel plafonne à 52 % : une grosse part des attaques de ce jeu a un profil statistique proche du normal.
Pour l'autoencodeur, le seuil est 1,457. Même lecture : ce qui est à droite du trait est déclaré inhabituel. Le rappel de 77 % veut dire que 23 % des attaques se reconstruisent encore assez bien.
Le FPR observé au test, 4,8 % et 4,9 %, est proche des 5 % visés sur la validation. Le seuil n'a pas été triché sur le test.
""")


def slide_reconstruction(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    chrome(slide, "L'erreur se concentre sur la taille des paquets", 13, "AUTOENCODEUR")
    image(slide, "erreur_reconstruction_variables.png", Inches(0.35), Inches(1.18), Inches(8.15), Inches(5.7))
    forme(slide, Inches(8.75), Inches(1.35), Inches(4.15), Inches(5.4), WHITE, CARD_LINE)
    texte(slide, Inches(8.95), Inches(1.55), Inches(3.8), Inches(0.7),
          "Écart attaque moins normal", taille=16, couleur=NAVY, gras=True)
    texte(slide, Inches(8.95), Inches(2.35), Inches(3.8), Inches(4.1), [
        "Bwd Packet Length Std arrive en tête.",
        "Puis la variance des tailles, le maximum et la moyenne arrière.",
        "Les flux volumineux s'écartent du profil que le réseau a appris à recopier.",
        "Brute force, bot et scan produisent peu cet écart : leurs barres de rappel seront basses.",
        "C'est une erreur de reconstruction, pas une signature nommée.",
    ], taille=14, couleur=INK)
    notes(slide, """
À dire (40 secondes).
Je prends 8 000 flux de test. Pour chaque variable, déjà standardisée sur le Benign, je calcule l'erreur absolue moyenne sur les attaques, moins celle sur le Benign. La barre mesure cet écart.
Les premières variables parlent toutes de taille de paquets, surtout dans le sens retour. DoS Hulk, GoldenEye, Heartbleed ont des tailles que le modèle, habitué au trafic normal, ne sait pas recopier. Une tentative FTP ou un bot, avec des paquets courts et ordinaires, reste sous le seuil 1,457. On le verra dans l'expérience suivante.
Je ne dis pas « la cause du DoS est l'écart-type des paquets arrière ». Je dis « c'est là que la reconstruction échoue ».
""")


def slide_lofo_figure(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    chrome(slide, "Retirer une famille n'est pas un zero-day", 14, "LEAVE-ONE-FAMILY-OUT")
    image(slide, "lofo_rappel_hybride.png", Inches(0.35), Inches(1.18), Inches(8.15), Inches(5.7))
    forme(slide, Inches(8.75), Inches(1.35), Inches(4.15), Inches(5.4), WHITE, CARD_LINE)
    texte(slide, Inches(8.95), Inches(1.55), Inches(3.8), Inches(0.7),
          "Ce que la barre mesure", taille=16, couleur=NAVY, gras=True)
    texte(slide, Inches(8.95), Inches(2.35), Inches(3.8), Inches(4.1), [
        "Part des flux de la famille absente pour lesquels l'hybride lève une alerte.",
        "L'alerte peut être un mauvais nom, ou « Anomalie non classée ».",
        "DoS : 94 %. Brute force : 0,5 %.",
        "Heartbleed et Infiltration sont écartées : moins de 500 flux.",
        "Les autres familles restent dans l'entraînement de la forêt.",
    ], taille=14, couleur=INK)
    notes(slide, """
À dire (40 secondes), avant le tableau.
Pour chaque barre, j'ai réentraîné la forêt sans cette famille. L'Isolation Forest, l'autoencodeur et les deux seuils ne bougent pas : ils n'ont jamais vu les attaques, seulement le Benign. Je ne recalcule pas le seuil sur la famille retirée.
La barre n'est pas « le bon nom a été trouvé ». La famille n'est plus dans le vocabulaire. C'est « quelque chose a sonné ».
DoS sonne. La brute force non. Entre les deux, DDoS, le web, le port scan et le bot. Le FPR sur le Benign de test reste autour de 8 à 9 % pour toutes ces lignes : c'est le coût fixe de l'union, pas un effet de la famille.
""")


def slide_lofo_table(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    chrome(slide, "Qui sonne, et quel nom la forêt propose", 15, "FAMILLE ABSENTE DE LA FORÊT")
    lignes = [
        ["Famille", "Effectif", "Forêt", "Isol. Forest", "Autoenc.", "Hybride", "Nom le plus proposé"],
        ["DoS", "193 717", "3 %", "79 %", "92 %", "94 %", "Benign, 97 %"],
        ["DDoS", "128 014", "63 %", "18 %", "64 %", "64 %", "PortScan, 47 %"],
        ["Web", "2 143", "19 %", "4 %", "1 %", "23 %", "Benign, 81 %"],
        ["PortScan", "1 953", "10 %", "6 %", "6 %", "14 %", "Benign, 90 %"],
        ["Bot", "1 434", "0 %", "3 %", "4 %", "4 %", "Benign, 100 %"],
        ["Brute Force", "9 150", "0,4 %", "0 %", "0,1 %", "0,5 %", "Benign, 99,6 %"],
    ]
    cols = [Inches(1.7), Inches(1.5), Inches(1.2), Inches(1.55), Inches(1.4), Inches(1.35), Inches(3.15)]
    tableau(slide, Inches(0.45), Inches(1.22), Inches(12.4), Inches(3.7), lignes, cols, taille_police=13)
    texte(slide, Inches(0.5), Inches(5.1), Inches(12.3), Inches(1.8), [
        "DoS retiré : la forêt répond Benign. L'autoencodeur, qui n'a pas besoin du nom, alerte 92 % des flux. L'hybride passe de 3 % à 94 % sans savoir dire « DoS ».",
        "DDoS retiré : la forêt alerte encore souvent, mais le nom le plus fréquent est PortScan. Les familles proches sont restées dans l'entraînement.",
        "Brute force et Bot restent sous le seuil. Leurs flux ressemblent au trafic sur lequel les détecteurs ont été calibrés.",
    ], taille=14, couleur=INK)
    notes(slide, """
À dire (90 secondes). C'est le résultat central.
Colonne Forêt : part des flux que la forêt a mis dans n'importe quelle classe d'attaque. Pour le DoS, 3 % seulement. Elle répond Benign 97 % du temps. Elle n'a pas transféré le DDoS, qui était resté dans l'entraînement, vers le DoS.
Colonne Autoencodeur sur ce même DoS : 92 %. L'hybride récupère donc l'alerte. Il écrit « Anomalie non classée », pas « DoS ». C'est exactement le service rendu par la règle.
DDoS retiré : la forêt en marque 63 % comme une attaque, et le nom le plus fréquent est PortScan, 47 %. Je ne dis pas qu'elle a reconnu le DDoS. Je dis qu'elle l'a rabattu sur une classe vue, souvent le scan. L'Isolation Forest, seule, n'en voit que 18 %.
Web : l'hybride monte un peu, de 19 % à 23 %, surtout par la forêt. Les détecteurs d'anomalies sont à 4 % et 1 %.
Brute force : 9 150 flux, rappel hybride 0,5 %. Isolation Forest : 0 %. Le quantile 95 % du Benign est trop haut pour ces tentatives. Bot : 4 %. Même mécanisme.
Limite à dire dans la même phrase : pendant le test DoS, le DDoS est toujours là, et inversement. Ce n'est pas une attaque apparue dans un monde où aucune attaque voisine n'a été vue.
""")


def slide_prototype(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    chrome(slide, "Cinq flux du test, lus avec les seuils", 16, "SORTIE DU PROTOTYPE")
    lignes = [
        ["Flux réel", "Forêt", "Confiance", "Score IF", "Erreur AE", "Décision"],
        ["DoS GoldenEye", "DoS GoldenEye", "1,00", "−0,10", "5,14", "DoS GoldenEye"],
        ["DoS Hulk", "DoS Hulk", "0,98", "−0,13", "2,12", "DoS Hulk"],
        ["Bot", "Benign", "0,73", "−0,24", "0,19", "Benign"],
        ["PortScan", "Benign", "0,30", "−0,26", "0,15", "Benign"],
        ["FTP-Patator", "Web Attack BF", "0,33", "−0,28", "0,11", "Web Attack BF"],
    ]
    cols = [Inches(2.3), Inches(2.3), Inches(1.7), Inches(1.6), Inches(1.7), Inches(2.4)]
    tableau(slide, Inches(0.48), Inches(1.2), Inches(12.35), Inches(3.55), lignes, cols, taille_police=13)
    texte(slide, Inches(0.5), Inches(4.95), Inches(12.3), Inches(1.95), [
        "Seuils : Isolation Forest ≥ −0,103, autoencodeur ≥ 1,457. Les scores du tableau sont arrondis.",
        "Hulk : l'erreur 2,12 dépasse 1,457, mais la forêt a déjà donné le bon nom. La règle garde le nom.",
        "PortScan : le score d'attaque de la forêt vaut 0,70, mais la classe gagnante reste Benign, et les deux détecteurs restent sous le seuil. La règle ne regarde pas la somme des probabilités.",
        "FTP-Patator : mauvais nom, confiance 0,33. Dès que la forêt sort de Benign, l'hybride lui fait confiance.",
    ], taille=14, couleur=INK)
    notes(slide, """
À dire (70 secondes). Prendre GoldenEye, PortScan et FTP.
Le prototype recharge le fichier joblib. Il n'utilise pas la colonne Label pour prédire. Il l'affiche à côté.
GoldenEye : confiance 1, les arbres sont d'accord. Erreur d'autoencodeur 5,14, très au-dessus de 1,457. Les variables les plus écartées sur cette ligne sont Bwd Packet Length Std, Bwd Packet Length Max et Packet Length Variance. Ça recoupe le graphique précédent. La décision reste le nom de la forêt.
Hulk : score d'Isolation Forest −0,13, donc sous le seuil −0,103. Ce détecteur ne sonnerait pas. L'autoencodeur, si. Comme la forêt a déjà dit Hulk, la décision hybride est Hulk.
PortScan : confiance affichée 0,30, c'est P(Benign). Le score d'attaque vaut 0,70, réparti sur plusieurs classes, sans qu'aucune ne dépasse Benign. L'Isolation Forest est à −0,26, l'erreur à 0,15. Rien ne franchit le seuil. Décision Benign. Le flux est manqué. La règle ne convertit pas un score d'attaque de 0,70 en alerte tant que la classe gagnante est Benign.
FTP-Patator : la forêt dit Web Attack Brute Force avec une confiance de 0,33 seulement. Les détecteurs ne corrigent pas, parce que la règle s'arrête au premier cran dès qu'il y a un nom d'attaque. C'est une erreur assumée.
Les cinq variables « RF » écrites par le prototype sont les mêmes pour toutes les lignes : c'est l'importance globale, pas une explication de ce flux.
""")


def slide_limites(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    chrome(slide, "Ce que je peux conclure", 17, "LIMITES")
    limites = [
        ("Nommer", "La forêt reconnaît des classes vues. Elle n'a pas de classe « inconnue ». Une famille absente est forcée vers Benign ou vers un nom proche."),
        ("Signaler", "Les deux détecteurs mesurent un écart au Benign. Ils ne disent pas de quelle attaque il s'agit. L'union coûte 9 % de faux positifs."),
        ("Expliquer", "L'importance, SHAP et l'erreur de reconstruction décrivent le calcul. Ils ne montrent pas une cause."),
        ("Généraliser", "Une famille voisine peut rester dans l'entraînement. Rien n'est mesuré hors de CIC-IDS2017, ni sur un réseau réel."),
    ]
    positions = [(Inches(0.45), Inches(1.22)), (Inches(6.9), Inches(1.22)),
                 (Inches(0.45), Inches(3.55)), (Inches(6.9), Inches(3.55))]
    for (titre, corps), (x, y) in zip(limites, positions):
        forme(slide, x, y, Inches(6.0), Inches(2.15), WHITE, CARD_LINE)
        texte(slide, x + Inches(0.22), y + Inches(0.16), Inches(5.55), Inches(0.36),
              titre, taille=16, couleur=TEAL, gras=True)
        texte(slide, x + Inches(0.22), y + Inches(0.58), Inches(5.55), Inches(1.4),
              corps, taille=14, couleur=INK)
    texte(slide, Inches(0.5), Inches(5.9), Inches(12.3), Inches(1.0),
          "Le projet tient s'il compare les modèles avec le rappel, le macro-F1, le taux de faux positifs et la PR-AUC, s'il mesure une famille non vue sans fuite, et s'il énonce ces limites.",
          taille=16, couleur=NAVY, gras=True)
    notes(slide, """
À dire (45 secondes), puis s'arrêter.
Je retiens trois résultats, pas une promesse opérationnelle.
Un : sur les attaques présentes à l'entraînement, la forêt a un rappel de 99,7 % et un taux de faux positifs de 2,2 %. Le macro-F1 de 0,84 rappelle que Bot et le web ne suivent pas Hulk.
Deux : si j'enlève le DoS, la forêt tombe à 3 % et l'autoencodeur reste à 92 %. L'hybride alerte sans nommer. Si j'enlève la brute force ou le bot, plus personne n'alerte.
Trois : le prix de cette union est un FPR d'environ 9 %. Et le DDoS retiré est souvent appelé PortScan, parce que les familles proches sont restées visibles.
Je ne déploie pas cela sur un réseau. Je ne lis pas de PCAP. Je ne présente pas SHAP comme une cause.
""")


def construire_presentation():
    prs = Presentation()
    prs.slide_width = W
    prs.slide_height = H
    prs.core_properties.title = "Détection d'intrusions réseau — CIC-IDS2017"
    prs.core_properties.subject = "Soutenance Master 2"
    slide_titre(prs)
    slide_question(prs)
    slide_donnees(prs)
    slide_distribution(prs)
    slide_preparation(prs)
    slide_modeles(prs)
    slide_comparaison_figure(prs)
    slide_chiffres(prs)
    slide_matrice_rf(prs)
    slide_matrice_hybride(prs)
    slide_variables(prs)
    slide_scores(prs)
    slide_reconstruction(prs)
    slide_lofo_figure(prs)
    slide_lofo_table(prs)
    slide_prototype(prs)
    slide_limites(prs)
    prs.save(PPTX)


def _polices():
    dossier = Path(r"C:\Windows\Fonts")
    pdfmetrics.registerFont(TTFont("Calibri", str(dossier / "calibri.ttf")))
    pdfmetrics.registerFont(TTFont("Calibri-Bold", str(dossier / "calibrib.ttf")))
    pdfmetrics.registerFont(TTFont("Calibri-Italic", str(dossier / "calibrii.ttf")))
    pdfmetrics.registerFont(TTFont("Calibri-BoldItalic", str(dossier / "calibriz.ttf")))
    pdfmetrics.registerFontFamily(
        "Calibri",
        normal="Calibri",
        bold="Calibri-Bold",
        italic="Calibri-Italic",
        boldItalic="Calibri-BoldItalic",
    )


def _styles():
    encre = HexColor("#1C2430")
    marine = HexColor("#0E2A47")
    teal = HexColor("#1A6B7A")
    sable = HexColor("#5C6B7A")
    return {
        "h1": ParagraphStyle(
            "h1", fontName="Calibri-Bold", fontSize=16, leading=20,
            textColor=marine, spaceBefore=12, spaceAfter=6,
        ),
        "h2": ParagraphStyle(
            "h2", fontName="Calibri-Bold", fontSize=13, leading=16,
            textColor=teal, spaceBefore=10, spaceAfter=4,
        ),
        "corps": ParagraphStyle(
            "corps", fontName="Calibri", fontSize=10.5, leading=14.5,
            textColor=encre, alignment=TA_JUSTIFY, spaceAfter=6,
        ),
        "puce": ParagraphStyle(
            "puce", fontName="Calibri", fontSize=10.5, leading=14,
            textColor=encre, leftIndent=8, spaceAfter=2,
        ),
        "legende": ParagraphStyle(
            "legende", fontName="Calibri-Italic", fontSize=9, leading=12,
            textColor=sable, spaceBefore=2, spaceAfter=8,
        ),
        "th": ParagraphStyle(
            "th", fontName="Calibri-Bold", fontSize=8, leading=10,
            textColor=white, alignment=1,
        ),
        "td": ParagraphStyle(
            "td", fontName="Calibri", fontSize=8, leading=10,
            textColor=encre, alignment=1,
        ),
        "tdg": ParagraphStyle(
            "tdg", fontName="Calibri", fontSize=8, leading=10,
            textColor=encre, alignment=TA_LEFT,
        ),
    }


def xml(valeur):
    return (
        str(valeur)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def P(valeur, style):
    return Paragraph(xml(valeur), style)


def puces(style, lignes):
    return ListFlowable(
        [ListItem(P(ligne, style), leftIndent=12) for ligne in lignes],
        bulletType="bullet",
        start="•",
        leftIndent=14,
        bulletFontName="Calibri",
        bulletFontSize=10,
        spaceBefore=2,
        spaceAfter=6,
    )


def figure(nom, legende, largeur, style):
    chemin = FIGURES / nom
    with Image.open(chemin) as image_pil:
        ratio = image_pil.size[1] / image_pil.size[0]
    hauteur = largeur * ratio
    plafond = 115 * mm
    if hauteur > plafond:
        hauteur = plafond
        largeur = hauteur / ratio
    return KeepTogether([
        RLImage(str(chemin), width=largeur, height=hauteur),
        Spacer(1, 1.5 * mm),
        P(legende, style),
    ])


def grille(entetes, lignes, largeurs, styles):
    tete = [P(c, styles["th"]) for c in entetes]
    corps = []
    for ligne in lignes:
        corps.append(
            [P(ligne[0], styles["tdg"])] + [P(c, styles["td"]) for c in ligne[1:]]
        )
    table = Table([tete, *corps], colWidths=largeurs, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), HexColor("#0E2A47")),
        ("TEXTCOLOR", (0, 0), (-1, 0), white),
        ("FONTNAME", (0, 0), (-1, -1), "Calibri"),
        ("BACKGROUND", (0, 1), (-1, 1), HexColor("#E7EEF2")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [white, HexColor("#F7F5F1")]),
        ("GRID", (0, 0), (-1, -1), 0.3, HexColor("#D5DBE3")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return table


def dessiner_couverture(canvas, doc):
    canvas.saveState()
    largeur, hauteur = A4
    canvas.setFillColor(HexColor("#0E2A47"))
    canvas.rect(0, 0, largeur, hauteur, fill=1, stroke=0)
    canvas.setFillColor(HexColor("#1A6B7A"))
    canvas.rect(0, 0, 8 * mm, hauteur, fill=1, stroke=0)
    canvas.setFillColor(HexColor("#9FD0D6"))
    canvas.setFont("Calibri", 11)
    canvas.drawString(22 * mm, hauteur - 28 * mm, "PROJET DE MACHINE LEARNING   ·   MASTER 2   ·   CRISP-DM")
    canvas.setFillColor(white)
    canvas.setFont("Calibri-Bold", 28)
    canvas.drawString(22 * mm, hauteur - 58 * mm, "Détection d'intrusions")
    canvas.drawString(22 * mm, hauteur - 72 * mm, "réseau")
    canvas.setFont("Calibri", 13)
    canvas.setFillColor(HexColor("#D5E4EA"))
    texte_obj = canvas.beginText(22 * mm, hauteur - 92 * mm)
    texte_obj.setFont("Calibri", 13)
    texte_obj.setFillColor(HexColor("#D5E4EA"))
    texte_obj.setLeading(18)
    texte_obj.textLine("Système hybride sur les flux CIC-IDS2017")
    texte_obj.textLine("Forêt aléatoire, Isolation Forest, autoencodeur")
    canvas.drawText(texte_obj)
    canvas.setStrokeColor(HexColor("#1A6B7A"))
    canvas.setLineWidth(1.2)
    canvas.line(22 * mm, 78 * mm, largeur - 22 * mm, 78 * mm)
    canvas.setFillColor(HexColor("#9FD0D6"))
    canvas.setFont("Calibri", 10)
    canvas.drawString(22 * mm, 66 * mm, "Rapport des résultats")
    canvas.drawString(22 * mm, 58 * mm, "Les figures et les chiffres sont ceux produits par le pipeline d'évaluation.")
    canvas.drawString(22 * mm, 50 * mm, "Décembre 2026")
    canvas.restoreState()


def dessiner_page(canvas, doc):
    canvas.saveState()
    largeur, hauteur = A4
    canvas.setFillColor(HexColor("#1A6B7A"))
    canvas.rect(0, hauteur - 4 * mm, largeur, 4 * mm, fill=1, stroke=0)
    canvas.setFillColor(HexColor("#5C6B7A"))
    canvas.setFont("Calibri", 8.5)
    canvas.drawString(18 * mm, 10 * mm, "CIC-IDS2017  ·  détection d'intrusions  ·  rapport de résultats")
    canvas.drawRightString(largeur - 18 * mm, 10 * mm, str(doc.page - 1))
    canvas.setStrokeColor(HexColor("#E2E0DA"))
    canvas.line(18 * mm, 15 * mm, largeur - 18 * mm, 15 * mm)
    canvas.restoreState()


def construire_rapport():
    _polices()
    styles = _styles()
    largeur_utile = A4[0] - 36 * mm

    def corps(valeur):
        return P(valeur, styles["corps"])

    story = [
        NextPageTemplate("corps"),
        PageBreak(),
        P("1. Question", styles["h1"]),
        corps("Peut-on, à partir des flux CIC-IDS2017 déjà résumés par CICFlowMeter, distinguer le trafic normal des attaques connues, et signaler une famille d'attaques retirée de l'entraînement supervisé ?"),
        corps("Pour un flux, le prototype répond trois choses : la classe proposée par la forêt aléatoire, un score d'anomalie, et une décision hybride. Cette décision vaut un nom d'attaque connu, « Anomalie non classée », ou Benign."),
        corps("Le projet suit CRISP-DM. Le critère de réussite est de comparer les modèles avec des métriques adaptées au déséquilibre, de documenter l'expérience de famille non vue sans fuite de données, et d'énoncer les limites. Il n'y a pas de seuil de détection imposé par un exploitant. Le système ne lit pas de PCAP et ne surveille pas un réseau en temps réel."),
        P("2. Données utilisées", styles["h1"]),
        corps("Le jeu est la version Parquet sans métadonnées publiée par Laurens D'hooge, huit fichiers, un par journée du scénario CIC-IDS2017. Une ligne est un flux : le résumé statistique d'une connexion, pas un paquet. Après retrait des colonnes constantes, 69 variables numériques restent."),
        corps("Le jeu complet compte environ 2,2 millions de flux. L'échantillon de travail en garde 436 458 : toutes les attaques lues, et 100 000 flux Benign tirés au hasard, pour tenir en mémoire. Le Benign représente alors 23 % de l'échantillon. DoS Hulk (40 %) et DDoS (29 %) dominent. Le rappel d'attaque et le taux de faux positifs ne dépendent pas de cette proportion. L'accuracy et la précision en dépendent."),
        figure(
            "distribution_classes.png",
            "Figure 1. Répartition des classes dans l'échantillon de modélisation. Infiltration (36 flux) et Heartbleed (11) ne portent pas une conclusion.",
            largeur_utile,
            styles["legende"],
        ),
        P("Répartition et séparation", styles["h2"]),
        corps("Le nettoyage reprend le notebook de prétraitement. Les infinis deviennent des valeurs manquantes, puis 0. Trois longueurs d'en-tête négatives sont mises à 0. Les valeurs −1 des fenêtres TCP sont conservées : elles marquent une fenêtre absente. Les étiquettes Web Attack, cassées par un caractère mal encodé, sont réparées. Les doublons stricts sont supprimés. Un vecteur de caractéristiques associé à deux étiquettes différentes est retiré. Huit colonnes constantes sur l'entraînement sont retirées : les taux et volumes bulk, Bwd PSH Flags et Bwd URG Flags."),
        corps("La séparation entraînement / validation / test est faite sur des groupes de caractéristiques identiques, puis stratifiée. Un vecteur dupliqué ne peut pas être des deux côtés. Effectifs : 279 332 train, 69 834 validation, 87 292 test. La validation sert à fixer les seuils. Le test ne sert ni à l'entraînement, ni au choix des seuils, ni au réglage des hyperparamètres. Ces réglages sont fixés dans la configuration avant l'évaluation."),
        P("3. Modèles", styles["h1"]),
        P("Forêt aléatoire", styles["h2"]),
        corps("Classifieur multiclasse. 60 arbres, profondeur maximale 16, au moins 5 flux par feuille, class_weight = balanced_subsample. L'entraînement est plafonné à 25 000 flux par classe, soit 97 792 flux, en 21,4 s. Le score d'attaque d'un flux vaut 1 − P(Benign). La décision est la classe de plus forte probabilité."),
        P("Isolation Forest", styles["h2"]),
        corps("Entraînée seulement sur 40 000 flux Benign, après une standardisation ajustée elle aussi sur le seul Benign d'entraînement. 100 arbres, max_samples = 256, 1,1 s. Le score renvoyé par scikit-learn est positif pour un point normal : le signe est inversé, donc un score plus grand est plus inhabituel. Le paramètre contamination = 0,01 décale l'échelle. Il ne choisit pas l'alerte."),
        P("Autoencodeur", styles["h2"]),
        corps("Réseau MLPRegressor de scikit-learn, couches 32, 8 et 32, activation ReLU, 15 itérations au plus, early stopping. Il est entraîné sur 30 000 flux Benign à reconstruire son entrée, en 1,2 s. TensorFlow n'est pas utilisé. L'erreur d'un flux est l'écart quadratique moyen entre le vecteur standardisé et sa reconstruction. Le goulot de 8 dimensions compresse les 69 variables."),
        P("Seuils et règle hybride", styles["h2"]),
        corps("Chaque seuil est le quantile 95 % du score sur le Benign de validation. Cela vise environ 5 % de faux positifs par détecteur, choix fait avant le test. Dans le modèle enregistré, le seuil d'Isolation Forest vaut −0,103 et le seuil de l'autoencodeur vaut 1,457. Un score d'Isolation Forest négatif peut donc déjà être une alerte : la frontière n'est pas zéro."),
        corps("La règle ne réentraîne pas de modèle. Si la forêt annonce une classe d'attaque, ce nom est gardé. Sinon, si l'un des deux scores atteint son seuil, la décision devient « Anomalie non classée ». Sinon, le flux est Benign. L'union augmente le rappel des écarts au normal et le taux de faux positifs. Les deux sont mesurés."),
        P("4. Résultats sur le jeu de test", styles["h1"]),
        corps("Les 87 292 flux de test n'ont servi ni à l'entraînement, ni aux seuils. Pour l'Isolation Forest et l'autoencodeur, les métriques multiclasses sont vides : ces modèles ne produisent pas de nom."),
        Spacer(1, 2 * mm),
        grille(
            ["Modèle", "Rappel", "Précision", "F1 attaque", "FPR", "Macro-F1", "PR-AUC", "Accuracy"],
            [
                ["Random Forest", "99,7 %", "99,4 %", "99,5 %", "2,2 %", "0,84", "1,00", "98,9 %"],
                ["Isolation Forest", "52,2 %", "97,4 %", "68,0 %", "4,8 %", "—", "0,96", "—"],
                ["Autoencodeur", "77,1 %", "98,1 %", "86,4 %", "4,9 %", "—", "0,96", "—"],
                ["Hybride", "99,8 %", "97,3 %", "98,5 %", "9,2 %", "0,78", "1,00", "97,3 %"],
            ],
            [32 * mm, 18 * mm, 20 * mm, 22 * mm, 16 * mm, 20 * mm, 18 * mm, 20 * mm],
            styles,
        ),
        Spacer(1, 2 * mm),
        P("Tableau 1. Détection binaire attaque / Benign, et métriques multiclasses quand un nom est produit. Précision et F1 attaque dépendent de la part d'attaques dans l'échantillon.", styles["legende"]),
        figure(
            "comparaison_modeles.png",
            "Figure 2. Comparaison sur le test. Le macro-F1 est absent pour les deux détecteurs d'anomalies. La barre verte est le taux de faux positifs.",
            largeur_utile * 0.92,
            styles["legende"],
        ),
        corps("L'accuracy de 98,9 % est portée par DoS Hulk et DDoS, majoritaires dans l'échantillon. Avec une prévalence d'attaque de 1 % et le même taux de faux positifs de 2,2 %, la précision de la forêt tomberait aux environs de 30 % : rappel × 0,01 / (rappel × 0,01 + FPR × 0,99). Le FPR hybride de 9,2 % donnerait une précision encore plus basse. C'est pour cela que le rappel, le macro-F1, le FPR et la PR-AUC sont les chiffres cités en priorité."),
        corps("Le macro-F1 de l'hybride (0,78) est inférieur à celui de la forêt (0,84) pour une raison mécanique. Quand la décision vaut « Anomalie non classée », ce libellé ne correspond à aucune étiquette du jeu. Le rappel d'alerte, 99,8 %, dit si quelque chose a sonné. Il ne dit pas si le nom est le bon."),
        corps("Les FPR des deux détecteurs au test, 4,8 % et 4,9 %, restent proches des 5 % visés sur la validation. Le FPR hybride est plus haut parce que la règle fait l'union des deux alertes et y ajoute les faux positifs de la forêt."),
        P("Résultats par classe, forêt aléatoire", styles["h2"]),
        corps("Le rapport de classification du test donne les effectifs suivants. DDoS (25 603), DoS Hulk (34 567), GoldenEye (2 056), Slowhttptest (1 046), Slowloris (1 075), FTP-Patator (1 186) et SSH-Patator (644) ont un F1 entre 0,98 et 1,00. Benign : précision 0,99, rappel 0,98, sur 20 000 flux. PortScan : F1 0,92 sur 391 flux."),
        corps("Bot : rappel 0,99 et précision 0,50, F1 0,67, sur 287 flux. La forêt trouve ces flux et les nomme trop souvent. Web Attack Brute Force : F1 0,62 sur 294 flux. XSS : F1 0,44 sur 130. SQL injection : F1 0,29 sur 4 flux. Heartbleed : 2 flux. Infiltration : 7 flux. Ces deux derniers supports ne soutiennent pas une conclusion."),
        figure(
            "matrice_random_forest.png",
            "Figure 3. Matrice de confusion de la forêt aléatoire sur le test. Lignes : étiquette réelle. Colonnes : prédiction.",
            150 * mm,
            styles["legende"],
        ),
        figure(
            "matrice_hybride.png",
            "Figure 4. Matrice du système hybride. La colonne « Anomalie non classée » correspond aux flux que la forêt a appelés Benign et qu'un détecteur a repris.",
            150 * mm,
            styles["legende"],
        ),
        P("5. Variables utilisées par le calcul", styles["h1"]),
        corps("L'importance de la forêt est la réduction moyenne d'impureté. Les premières variables sont Init Bwd Win Bytes (fenêtre TCP initiale annoncée par le destinataire), Fwd Packet Length Max, Fwd Seg Size Min, Flow Duration et Fwd Header Length. C'est un classement global, le même pour tous les flux."),
        corps("SHAP est calculé sur 80 flux de test. L'amplitude moyenne met Fwd Seg Size Min en tête, puis Bwd Packet Length Std et Packet Length Std. L'ordre diffère de l'importance par impureté. Les deux décrivent des contributions internes au modèle. Ils n'établissent pas un lien de cause à effet."),
        figure(
            "importance_random_forest.png",
            "Figure 5. Quinze variables les plus utilisées par la forêt, importance par impureté.",
            largeur_utile * 0.92,
            styles["legende"],
        ),
        figure(
            "shap_random_forest.png",
            "Figure 6. Amplitude SHAP moyenne sur 80 flux de test.",
            largeur_utile * 0.92,
            styles["legende"],
        ),
        P("6. Scores d'anomalie", styles["h1"]),
        corps("Les histogrammes superposent le Benign et les attaques du test. Le trait vertical est le seuil de validation. À droite du trait, le flux est déclaré inhabituel. Le recouvrement des deux distributions explique le rappel de 52 % de l'Isolation Forest et de 77 % de l'autoencodeur : une part des attaques de ce jeu reste dans la zone du trafic normal."),
        figure(
            "scores_isolation_forest.png",
            "Figure 7. Scores d'Isolation Forest sur le test. Seuil de validation : −0,103.",
            largeur_utile * 0.92,
            styles["legende"],
        ),
        figure(
            "scores_autoencodeur.png",
            "Figure 8. Erreur de reconstruction sur le test. Seuil de validation : 1,457.",
            largeur_utile * 0.92,
            styles["legende"],
        ),
        corps("L'écart de reconstruction par variable est la différence entre l'erreur absolue moyenne sur les attaques et celle sur le Benign, dans l'espace standardisé, sur 8 000 flux de test. Les plus grands écarts portent sur Bwd Packet Length Std, Packet Length Variance, Bwd Packet Length Max et Bwd Packet Length Mean. Les attaques volumineuses s'écartent du profil que le réseau a appris à recopier. Une tentative de login ou un bot, aux paquets courts, produisent peu cet écart."),
        figure(
            "erreur_reconstruction_variables.png",
            "Figure 9. Écart d'erreur de reconstruction, attaques moins Benign. Ce n'est pas une signature nommée.",
            largeur_utile * 0.92,
            styles["legende"],
        ),
        P("7. Famille retirée de la forêt", styles["h1"]),
        corps("Pour chaque famille d'au moins 500 flux, la forêt est réentraînée sans elle. L'Isolation Forest, l'autoencodeur, le scaler et les deux seuils restent ceux du modèle principal : ils n'ont été ajustés que sur le Benign, et les seuils ne sont pas recalculés sur la famille tenue à l'écart. Heartbleed et Infiltration sont laissées de côté, effectif trop faible."),
        corps("Le rappel de la forêt, dans ce tableau, est la part des flux placés dans n'importe quelle classe d'attaque. La bonne classe a été retirée. Le rappel hybride ajoute les anomalies signalées alors que la forêt a répondu Benign. Le FPR est mesuré sur le Benign du test."),
        Spacer(1, 2 * mm),
        grille(
            ["Famille", "Effectif", "Forêt", "IF", "AE", "Hybride", "FPR", "Nom le plus proposé"],
            [
                ["DoS", "193 717", "3,0 %", "78,8 %", "92,0 %", "94,2 %", "8,8 %", "Benign, 97 %"],
                ["DDoS", "128 014", "63,4 %", "18,0 %", "63,6 %", "63,6 %", "9,0 %", "PortScan, 47 %"],
                ["Web", "2 143", "18,8 %", "4,1 %", "1,1 %", "23,1 %", "8,6 %", "Benign, 81 %"],
                ["PortScan", "1 953", "9,8 %", "5,8 %", "5,6 %", "14,0 %", "9,0 %", "Benign, 90 %"],
                ["Bot", "1 434", "0 %", "3,1 %", "3,8 %", "3,8 %", "7,8 %", "Benign, 100 %"],
                ["Brute Force", "9 150", "0,4 %", "0 %", "0,1 %", "0,5 %", "8,9 %", "Benign, 99,6 %"],
            ],
            [24 * mm, 20 * mm, 16 * mm, 16 * mm, 16 * mm, 18 * mm, 14 * mm, 40 * mm],
            styles,
        ),
        Spacer(1, 2 * mm),
        P("Tableau 2. Famille absente de l'entraînement supervisé. Le rappel n'est pas un taux de bon nommage.", styles["legende"]),
        figure(
            "lofo_rappel_hybride.png",
            "Figure 10. Part de la famille non vue pour laquelle le système hybride lève une alerte, avec ou sans le bon nom.",
            largeur_utile * 0.92,
            styles["legende"],
        ),
        corps("DoS retiré : la forêt répond Benign pour 97 % des flux. L'autoencodeur en signale 92 %. L'hybride passe de 3 % à 94 % et écrit une anomalie non classée, pas le mot DoS. Le DDoS était resté dans l'entraînement : la forêt ne l'a pas transféré vers ces flux DoS."),
        corps("DDoS retiré : la forêt en marque encore 63 % comme une attaque, et le nom le plus fréquent est PortScan (47 %). Les autres familles, dont le DoS, étaient visibles. Ce transfert vers une classe proche n'est pas la reconnaissance du DDoS, ni la détection d'une attaque apparue sans aucune famille voisine à l'entraînement. L'Isolation Forest, seule, n'en voit que 18 %."),
        corps("Web, PortScan, Bot et brute force restent en grande partie sous les seuils. La brute force, 9 150 flux, a un rappel hybride de 0,5 % et un rappel d'Isolation Forest de 0 %. Ces flux restent dans la variation acceptée du Benign de validation. Le FPR hybride reste entre 7,8 % et 9,0 % sur toutes les lignes : c'est le coût de l'union, stable d'une famille à l'autre."),
        P("8. Lecture d'une sortie du prototype", styles["h1"]),
        corps("Le prototype recharge le modèle enregistré et annote des flux du test, un par classe présente dans l'extrait. La colonne Label est affichée. Elle n'entre pas dans le calcul. Les scores ci-dessous sont arrondis à deux décimales. On les compare aux seuils −0,103 et 1,457."),
        Spacer(1, 2 * mm),
        grille(
            ["Étiquette", "Forêt", "Confiance", "Score IF", "Erreur AE", "Décision"],
            [
                ["Benign", "Benign", "0,93", "−0,24", "0,35", "Benign"],
                ["DoS GoldenEye", "DoS GoldenEye", "1,00", "−0,10", "5,14", "DoS GoldenEye"],
                ["DoS Hulk", "DoS Hulk", "0,98", "−0,13", "2,12", "DoS Hulk"],
                ["Bot", "Benign", "0,73", "−0,24", "0,19", "Benign"],
                ["PortScan", "Benign", "0,30", "−0,26", "0,15", "Benign"],
                ["FTP-Patator", "Web Attack BF", "0,33", "−0,28", "0,11", "Web Attack BF"],
                ["Heartbleed", "Heartbleed", "0,96", "0,08", "11,53", "Heartbleed"],
                ["Infiltration", "Infiltration", "0,87", "0,07", "652", "Infiltration"],
            ],
            [32 * mm, 34 * mm, 22 * mm, 22 * mm, 24 * mm, 36 * mm],
            styles,
        ),
        Spacer(1, 2 * mm),
        P("Tableau 3. Extrait de reports/prototype_predictions.csv. Confiance = probabilité de la classe gagnante.", styles["legende"]),
        corps("DoS Hulk illustre la priorité de la règle. Le score d'Isolation Forest (−0,13) reste sous −0,103 : ce détecteur ne sonnerait pas. L'erreur 2,12 dépasse 1,457 : l'autoencodeur sonnerait. La forêt a déjà donné le bon nom, donc la décision hybride garde DoS Hulk."),
        corps("PortScan illustre un trou de la règle. La confiance Benign n'est que de 0,30, et le score d'attaque vaut 0,70 : la masse de probabilité est du côté des attaques, mais aucune classe d'attaque ne dépasse Benign. Les deux détecteurs restent sous leur seuil. La décision est Benign. La règle regarde la classe gagnante, pas la somme des probabilités d'attaque."),
        corps("FTP-Patator est nommé Web Attack Brute Force avec une confiance de 0,33. Les détecteurs ne corrigent pas ce nom, parce que le premier cran de la règle s'arrête dès que la forêt sort de Benign. Heartbleed et Infiltration ont des erreurs très élevées (11,5 et 652) sur 2 et 7 flux de test : ce sont des illustrations du score, pas des performances stables."),
        corps("Les variables de forêt écrites par le prototype sont l'importance globale du modèle, répétée sur chaque ligne. Les variables de l'autoencodeur sont les trois plus grands écarts de reconstruction de la ligne. Sur le GoldenEye de l'extrait, ce sont Bwd Packet Length Std, Bwd Packet Length Max et Packet Length Variance, en accord avec la figure 9. Aucune des deux listes n'est une cause."),
        P("9. Limites", styles["h1"]),
        puces(styles["puce"], [
            "La forêt ne nomme pas une attaque absente de son entraînement. Elle la force vers Benign ou vers une classe restante.",
            "L'Isolation Forest et l'autoencodeur ne donnent pas le nom de l'attaque. Ils signalent un écart au trafic normal.",
            "L'importance, SHAP et les erreurs de reconstruction décrivent le calcul. Ils n'établissent pas une cause.",
            "Pendant le test d'une famille, les familles voisines restent visibles. Le résultat ne se transporte pas hors de CIC-IDS2017.",
            "L'accuracy et la précision d'attaque dépendent de la part de Benign, ici réduite à 100 000 flux.",
            "Le système n'est pas un IDS opérationnel.",
        ]),
        corps("Trois résultats se retiennent. Sur les attaques vues, la forêt atteint un rappel de 99,7 % et un FPR de 2,2 %, avec un macro-F1 de 0,84 tiré vers le bas par Bot et les attaques web. Sur le DoS retiré, l'autoencodeur maintient un rappel de 92 % là où la forêt tombe à 3 %, sans pouvoir nommer la famille. Sur la brute force et le bot, le même dispositif reste sous 5 % de rappel : l'écart au trafic normal ne voit pas une attaque qui lui ressemble."),
    ]

    doc = BaseDocTemplate(
        str(PDF),
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=18 * mm,
        title="Détection d'intrusions réseau — CIC-IDS2017",
        author="Projet Master 2",
    )
    cadre_couverture = Frame(0, 0, A4[0], A4[1], leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
    cadre = Frame(18 * mm, 18 * mm, A4[0] - 36 * mm, A4[1] - 34 * mm, showBoundary=0)
    doc.addPageTemplates([
        PageTemplate(id="couverture", frames=[cadre_couverture], onPage=dessiner_couverture),
        PageTemplate(id="corps", frames=[cadre], onPage=dessiner_page),
    ])
    doc.build(story)


def main():
    manquantes = [nom for nom in (
        "distribution_classes.png",
        "comparaison_modeles.png",
        "matrice_random_forest.png",
        "matrice_hybride.png",
        "importance_random_forest.png",
        "shap_random_forest.png",
        "scores_isolation_forest.png",
        "scores_autoencodeur.png",
        "erreur_reconstruction_variables.png",
        "lofo_rappel_hybride.png",
    ) if not (FIGURES / nom).exists()]
    if manquantes:
        raise FileNotFoundError("Figures absentes : " + ", ".join(manquantes))
    joblib.load(RACINE / "models" / "systeme_hybride.joblib")
    SORTIE.mkdir(parents=True, exist_ok=True)
    construire_presentation()
    construire_rapport()
    print(PPTX)
    print(PDF)


if __name__ == "__main__":
    main()

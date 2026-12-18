# Network Intrusion Detection: CIC-IDS2017

Machine Learning project (Master 2) built following CRISP-DM.
The system combines a supervised classifier, an Isolation Forest trained
on normal traffic, and a reconstruction autoencoder.

This is not an operational IDS. The experiment that removes one attack
family measures a simulation, not the detection of a real zero-day.



## Installation

```bash
pip install -r requirements.txt
```

Alternatively, create the conda environment:

```bash
conda env create -f environment.yml
```

The autoencoder uses scikit-learn. TensorFlow is not required.

The raw data is not stored in Git. Place the eight
`*-no-metadata.parquet` files from the dataset published by Laurens D'hooge
(Kaggle, `dhoogla/cicids2017`) in:

```text
data/raw/cicids2017/
```

An archive `data/raw/cicids2017.zip` is also accepted: the script
extracts it on first run.

## Running

From the project root, in this order:

```bash
python scripts/01_inspect_data.py
python scripts/run_pipeline.py
python scripts/comparer_regles.py
python scripts/enregistrer_modele_ameliore.py
python scripts/mesurer_familles.py
python scripts/prototype.py
streamlit run app.py
python scripts/generer_supports.py
```

| Script | Role |
|---|---|
| `01_inspect_data.py` | Checks that the eight Parquet files are readable and prints the class counts per file. Extracts the zip archive if needed. Does not modify anything. |
| `run_pipeline.py` | Trains the baseline system (Random Forest, Isolation Forest, autoencoder). Writes tables to `reports/tables`, figures to `reports/figures`, the summary to `reports/synthese_resultats.md`, and the model to `models/systeme_hybride.joblib`. Options: `--reconstruire` (rebuild the sample), `--sans-lofo` (skip the leave-one-family-out experiment), `--sans-shap` (skip SHAP). |
| `comparer_regles.py` | Compares decision rules on the validation set, then measures the test set once. Also trains a HistGradientBoosting classifier and saves it to `models/boosting_candidat.joblib` only if it is at least as good as the forest on validation. |
| `enregistrer_modele_ameliore.py` | Loads that classifier, applies the detector thresholds, measures the test set once, and saves the improved model bundle. |
| `mesurer_familles.py` | Retrains the boosting classifier without one attack family at a time and measures what the classifier and the detectors still catch. Writes `reports/soutenance/lofo_boosting.csv`. |
| `prototype.py` | Annotates network flows from a CSV or Parquet file with the baseline model. |
| `app.py` | Streamlit demo application. |
| `generer_supports.py` | Builds `presentation.pptx` and `rapport.pdf` in `reports/soutenance/` from the figures and tables already computed. |

The prototype reloads the saved baseline model and annotates
`data/processed/exemple_flux.csv`, a real excerpt from the test set.
You can pass it another file:

```bash
python scripts/prototype.py --fichier mon_fichier.csv
```

The `Label` column is optional. If present, it is displayed next to the
prediction but is never used by the models.

## Modeling choices

Two versions of the system are in the repository.

**Baseline** (`run_pipeline.py`)

- Random Forest: known classes, `class_weight="balanced_subsample"`.
- Isolation Forest and autoencoder: thresholds at the 95th percentile
  of the validation Benign set.
- Hybrid, without stacking: the forest gives the class if it predicts an
  attack; otherwise, an unclassified anomaly is flagged if either of the
  two detectors exceeds its threshold.

**Improved** (`comparer_regles.py`, then `enregistrer_modele_ameliore.py`)

- HistGradientBoosting (`class_weight="balanced"`, early stopping),
  kept only if it matches the forest on validation (attack recall within
  0.002, false positive rate within 1 point).
- Detector thresholds at the 97th percentile of the validation Benign set.
- Decision rule selection: among the rules whose validation false positive
  rate is at most 5.5 %, keep the one with the best attack recall.
- The test set was used neither to choose the classifier nor the thresholds.

**Common to both versions**

- Isolation Forest: trained only on Benign traffic.
- Autoencoder: a network that reconstructs normal traffic.
- Unseen family: the family is absent from the supervised training set.
  The thresholds are not recomputed on this family.

The train / validation / test split is done by groups of identical
features, so that a duplicated vector is not in both the training set
and the test set. Identical vectors carrying two different labels
are removed.

Benign traffic is undersampled (100,000 flows) because the full
dataset, around 2.2 million rows, does not fit in the memory of the
machine used. All attacks that were read are kept. Accuracy depends on
this proportion. The false positive rate is computed only on Benign flows.

## Limitations to defend as they are

- The classifier cannot name an attack that is absent from its training data.
  It forces it toward Benign or toward a remaining class.
- The Isolation Forest and the autoencoder do not give the name of the attack.
- Feature importance, SHAP and reconstruction errors describe the
  computation. They are not causes.
- A related family may remain in the training set during the
  "unseen attack" test. The result does not generalize beyond CIC-IDS2017.
- The report and presentation generated by `generer_supports.py` contain
  figures written in the script. They describe the baseline system, not
  the improved one.

## Structure

```text
.github/            repository automation
notebooks/          exploration, cleaning, modeling and evaluation
nom_du_projet/      preparation, model, decision and evaluation code
scripts/            inspection, pipeline, rule comparison, improved model,
                    family analysis, prototype, report generation
app.py              Streamlit demo application
reports/            figures, tables, summary, defense material
models/             models saved after execution
data/raw/           original Parquet files, not versioned
data/processed/     working sample, not versioned
environment.yml     conda environment
requirements.txt    pip dependencies
```
# Crypto Backtest 272

Prototype de travail pour le projet de POO du M2 272. On change de scénario avec un dictionnaire et on ajoute une règle en écrivant une classe. La simulation long-only tourne sur un calendrier quotidien UTC.

**État de la version 0.1** — Le moteur, les règles, les quatre exports et les tests fonctionnent sur des CSV **fictifs**. Le connecteur direct CoinGecko + Binance est à développer. La version actuelle ne satisfait donc pas encore tout le sujet. Elle ne contient aucune performance de marché.

**Première lecture** • [Note illustrée de 8 pages](docs/Architecture_POO_272.pdf) · [Plan de travail du binôme](docs/plan.md) · [Installation et Git](docs/git.md) · [Conception](docs/architecture.md) · [Collecte à développer](docs/collecte.md)

## Démarrer avec Git Bash sous Windows

Depuis la racine du projet, au niveau de `pyproject.toml`, avec Python 3.10 ou plus récent.

```bash
python -m venv .venv
source .venv/Scripts/activate
python -m pip install -e .
python -m unittest discover -s tests -v
python -m crypto_backtest
```

Sous Linux ou macOS, activer avec `source .venv/bin/activate`. Pour utiliser pytest, installer `python -m pip install -e ".[dev]"` puis lancer `python -m pytest -q`. Dans VS Code, choisir l’interpréteur Python de `.venv`.

Le cas témoin doit commencer à **100**, puis passer à **105** et **99,50**. Les trois allocations ont lieu les 1er, 8 et 15 mars. Le dernier niveau est **102,071429**. Les CSV sont écrits dans `outputs/demo/`.

## Point d’entrée et scénarios reproductibles

Par exemple, dans une session Python lancée à la racine, on peut simuler un indice de marché avec un plafond de 50 %.

```python
from crypto_backtest import run_backtest

config = {
    "start": "2026-03-01",
    "end": "2026-03-15",
    "source": "csv",
    "directory": "examples/data",
    "universe": {"coins": ["coin_a", "coin_b", "coin_c", "coin_d"]},
    "frequency": "weekly",
    "initial_value": 100,
    "risk_free_rate": 0.0,
    "min_history": 3,
    "strategy": {
        "signal": {"name": "market_cap"},
        "top_n": 3,
        "weighting": {"name": "market_cap"},
        "constraints": [{"name": "max_weight", "limit": 0.50}],
    },
}

# 1. Indice de marché plafonné
market = run_backtest(config)
print(market)
market.to_csv("outputs/market")
```

### Comparer quatre scénarios

Le script [examples/compare.py](examples/compare.py) utilise les mêmes dates, la même fréquence et les mêmes CSV pour quatre configurations du moteur. Lancer `python examples/compare.py` à la racine pour afficher les résultats et produire quatre dossiers dans `outputs/`.

| Dossier | Univers | Classement | Pondération | Base 100 finale |
|---|---|---|---|---:|
| market | Liste | Top 3 en capitalisation | Capitalisation, plafond 50 % | 102,07 |
| thematic | Thème fictif | Top 3 en capitalisation | Égale | 100,67 |
| quant | Liste | Top 2 en momentum sur 3 jours | Inverse de la volatilité sur 3 jours | 99,00 |
| combined | Thème fictif | 2 volatilités les plus faibles sur 3 jours | Égale, plafond 60 % | 101,50 |

Ces chiffres servent à vérifier l’installation. Plusieurs paramètres varient simultanément entre les lignes. Pour attribuer un écart de performance à une règle précise, garder tous les autres paramètres identiques.

### Dictionnaire de configuration

| Clé | Contrat |
|---|---|
| `start`, `end` | Dates ISO incluses. Au moins 3 dates pour obtenir 2 rendements et estimer une volatilité empirique. |
| `source`, `directory` | `"csv"` et un chemin vers les données. Le chemin relatif dépend du répertoire d’exécution. `"api"` reste à ajouter. |
| `universe` | Une liste `coins` d’identifiants CoinGecko sans doublons **ou** un `theme`. `demo_defi` est une catégorie synthétique. |
| `frequency` | `daily`, `weekly` tous les 7 jours depuis le début, ou `monthly` le premier jour du mois. La première date est toujours investie. |
| `initial_value` | Valeur de départ positive, 100 par défaut. La courbe normalisée commence à 100 quelle que soit cette valeur. |
| `min_history` | Minimum de clôtures consécutives, 30 par défaut, 3 pour la démonstration courte. |
| `risk_free_rate` | Taux annuel effectif en décimal, 0 par défaut. |
| `strategy.signal` | `market_cap`, `momentum` ou `low_vol`. Pour les deux derniers, `days` vaut 30 par défaut. |
| `strategy.top_n` | Entier positif. Si moins de N actifs sont éligibles, retenir tous les éligibles et revérifier la faisabilité du plafond. |
| `strategy.weighting` | `market_cap`, `equal` ou `inverse_vol` avec `days` optionnel, 30 par défaut. |
| `strategy.constraints` | Liste facultative, dans l’ordre d’application. Le plafond `max_weight` demande `limit` en fraction. |

### Lire les quatre sorties

- `track_record.csv` regroupe la valeur brute `value` et la courbe `base_100`.
- `target_weights.csv` contient les allocations aux seules dates de transaction.
- `effective_weights.csv` suit les poids tous les jours, après une éventuelle transaction. Un poids nul indique un actif non détenu. Seuls les actifs sélectionnés au moins une fois sont représentés.
- `metrics.csv` fournit rendement total, rendement annualisé géométrique, volatilité annualisée, Sharpe et maximum drawdown signé. Les rendements sont des fractions. Une volatilité nulle rend le Sharpe indéfini (`NaN`).

## Lire le code

1. Commencer par [la simulation](src/crypto_backtest/backtest.py). La boucle valorise les anciennes positions, puis applique la nouvelle cible les jours prévus.
2. Lire [Portfolio](src/crypto_backtest/portfolio.py), puis [Strategy](src/crypto_backtest/strategy.py) et [ses règles](src/crypto_backtest/rules.py).
3. Examiner [les données](src/crypto_backtest/data.py) et [la source CSV](src/crypto_backtest/csv_source.py). La stratégie reçoit seulement une fenêtre d’observations disponibles.
4. Regarder [la configuration](src/crypto_backtest/config.py), [le résultat](src/crypto_backtest/result.py) et [les tests](tests/).

La [note de conception](docs/architecture.md) explique les conventions et la répartition des responsabilités. Le [plan de collecte](docs/collecte.md) décrit le développement restant pour les API et les limites des données. Le [guide Git Bash](docs/git.md) détaille les premières commandes à deux.

## Ajouter une règle

Dans `rules.py`, une nouvelle classe enregistre son nom à l’import du module, sur le modèle de l’exercice EOD de S4. Pour sélectionner les plus faibles rendements de la veille, on peut écrire la classe suivante.

```python
@register(SIGNALS, "reversal_1d")
class Reversal(Signal):
    days = 1

    def score(self, history):
        prices = history.prices
        return 1 - prices.iloc[-1] / prices.iloc[-2]
```

La configuration devient `"signal": {"name": "reversal_1d"}`. Un score élevé est toujours prioritaire. L’algorithme de simulation reste identique. Une règle qui utilise des capitalisations déclare `needs_caps = True`. Une nouvelle pondération implémente `Weighting.compute`, une contrainte implémente `Constraint.apply`. Les colonnes de scores et les poids rendus sont contrôlés par `Strategy`.

## Références de l’enseignement

- [Sujet du projet, p. 1 à 5](https://github.com/BenjaminMat/Dauphine_2026_OOP_272/blob/f329d126b14dc2a935497eff80e46d92c2a40f55/_exam/projet_POO_2026.pdf) et [helper fourni](https://github.com/BenjaminMat/Dauphine_2026_OOP_272/blob/f329d126b14dc2a935497eff80e46d92c2a40f55/_exam/project_helper.py).
- [TP de backtest corrigé en S3](https://github.com/BenjaminMat/Dauphine_2026_OOP_272/blob/main/exercise/s3/corrected_version/s3_implementing_object_for_backtesting_corrected.py), [registre de S4](https://github.com/BenjaminMat/Dauphine_2026_OOP_272/blob/main/exercise/s4/eod-exercise-corrected/instrument/instruments.py) et [démo de package de S5](https://github.com/BenjaminMat/Dauphine_2026_OOP_272/blob/main/theory/s5_demo_project.py).


# Crypto Backtest

[![Python](https://img.shields.io/badge/python-3.10%2B-blue?logo=python&logoColor=white)](https://www.python.org/)
[![uv](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/uv/main/assets/badge/v0.json)](https://github.com/astral-sh/uv)

Package Python qui teste des stratégies d'investissement crypto sur des données passées. Une seule commande ouvre une application web pour télécharger les données, lancer des backtests et les comparer.

Les stratégies sont *long-only* : on achète des cryptos, sans vente à découvert ni levier.

**Auteurs :** Lilian Fages et Noé Phalier. Projet de programmation orientée objet, Université Paris-Dauphine, 2026.

## Sommaire

- [Installation](#installation)
- [Utilisation](#utilisation)
- [Données](#données)
- [Utilisation en Python](#utilisation-en-python)
- [Configuration](#configuration)
- [Architecture](#architecture)
- [Ajouter une règle](#ajouter-une-règle)
- [Limites](#limites)

## Installation

**1. Installer [uv](https://docs.astral.sh/uv/)**, qui gère Python et les dépendances (à ignorer s'il est déjà installé) :

```bash
# macOS et Linux
curl -LsSf https://astral.sh/uv/install.sh | sh
```

```powershell
# Windows (PowerShell)
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Ouvrir ensuite un nouveau terminal.

**2. Installer le package :**

```bash
uv tool install git+https://github.com/LilianFages/crypto-backtest-272
```

## Utilisation

```bash
crypto-backtest
```

L'application s'ouvre dans le navigateur. Pour l'arrêter, faire `Ctrl + C` dans le terminal.

1. **Données :** télécharger une liste de cryptos, un thème ou toutes les cryptos de Binance. C'est la première étape, car aucune donnée n'est fournie avec le package.
2. **Backtest :** choisir la période, la stratégie, la fréquence de rebalancement et les frais dans le menu de gauche, puis lancer le calcul.
3. **Comparaison :** retrouver tous les backtests lancés sur un même graphique et dans un même tableau.

Chaque graphique s'enregistre en PNG avec l'icône d'appareil photo. Le bouton *Excel* enregistre les chiffres d'un graphique ou d'un tableau.

## Données

Les prix viennent de Binance et les capitalisations de CoinGecko. Chaque téléchargement couvre les 12 derniers mois et est enregistré dans le dossier personnel de l'utilisateur, `~/crypto-backtest`. La page *Données* permet de l'actualiser ou de le supprimer.

Aucune clé n'est nécessaire. Une [clé CoinGecko gratuite](https://www.coingecko.com/en/api) rend seulement le téléchargement plus rapide. L'application indique en vert ou en rouge si une clé est détectée. Pour en ajouter une, l'enregistrer dans un fichier texte, puis lancer :

```bash
export COINGECKO_API_KEY="$(cat /chemin/vers/coingecko.txt)"
crypto-backtest
```

Deux règles à connaître :

- CoinGecko ne donne que 365 jours de capitalisations. Une période plus ancienne est refusée.
- Une donnée manquante provoque une erreur. Dans un thème ou sur Binance, la crypto concernée est écartée et notée dans `excluded.csv`.

## Utilisation en Python

L'application remplit un dictionnaire de configuration, puis appelle la fonction `run_backtest`. On peut faire la même chose dans un script, après avoir récupéré le projet :

```bash
git clone https://github.com/LilianFages/crypto-backtest-272
cd crypto-backtest-272
uv sync --extra dev
uv run pytest            # lancer les tests
uv run crypto-backtest   # lancer l'application
```

```python
from crypto_backtest import run_backtest

config = {
    "start": "2026-09-01",
    "end": "2026-11-30",
    "source": "api",              # télécharge les données dans "directory"
    "directory": "data/exemple",
    "universe": {"coins": ["bitcoin", "ethereum", "solana", "ripple", "dogecoin"]},
    "frequency": "weekly",
    "transaction_cost_bps": 20,
    "strategy": {
        "signal": {"name": "momentum", "days": 30},
        "top_n": 3,
        "weighting": {"name": "equal"},
    },
}

result = run_backtest(config)
print(result)
result.to_csv("outputs/exemple")
```

Cette stratégie achète chaque semaine, à parts égales, les 3 cryptos qui ont le plus monté sur 30 jours. Pour relancer un calcul sur les mêmes données, remplacer `"api"` par `"csv"`. Le notebook [`notebooks/demo.ipynb`](notebooks/demo.ipynb) présente un exemple avec des graphiques.

## Configuration

| Paramètre | Signification |
|---|---|
| `start`, `end` | Dates de début et de fin |
| `source` | `csv` pour lire des données existantes, `api` pour les télécharger |
| `directory` | Dossier des données |
| `universe` | Cryptos parmi lesquelles choisir |
| `strategy` | Règles pour choisir les cryptos et leurs poids |
| `frequency` | Rebalancement `daily`, `weekly` ou `monthly` |
| `transaction_cost_bps` | Frais en points de base. `20` = 0,10 % à la vente et 0,10 % à l'achat (défaut : 0) |
| `initial_value` | Valeur de départ (défaut : 100) |
| `risk_free_rate` | Taux sans risque annuel du ratio de Sharpe (défaut : 0) |
| `min_history` | Nombre de prix quotidiens nécessaires avant de pouvoir acheter une crypto (défaut : 31, soit 30 rendements). La règle est la même pour toutes les cryptos |

**L'univers** se définit de trois façons :

```python
{"coins": ["bitcoin", "ethereum"]}    # une liste, avec les identifiants CoinGecko
{"theme": "layer-1"}                  # un thème CoinGecko
{"exchange": "binance"}               # toutes les cryptos de Binance
```

Avec un thème ou Binance, les stablecoins, les copies d'une autre crypto et les actions tokenisées sont écartés. `"exclude": [...]` permet de donner une autre liste.

**La stratégie** combine plusieurs règles :

| Règle | Choix possibles |
|---|---|
| `signal` : quelles cryptos préférer | `market_cap` (les plus grosses), `momentum` (les plus fortes hausses), `low_vol` (les moins volatiles) |
| `top_n` : combien en garder | un nombre |
| `weighting` : combien investir sur chacune | `equal` (parts égales), `market_cap` (selon la taille), `inverse_vol` (plus sur les moins volatiles) |
| `constraints` : limites, facultatif | `[{"name": "max_weight", "limit": 0.30}]` limite chaque crypto à 30 % |
| `pool` : facultatif | ne choisir que parmi les plus grosses cryptos, par exemple `50` |

`momentum`, `low_vol` et `inverse_vol` acceptent `days`, le nombre de jours observés (défaut : 30).

**Exemples** pour les trois familles de stratégies. Seuls `universe` et `strategy` changent :

```python
# Indice de marché : les 10 plus grosses cryptos, 30 % maximum chacune
"universe": {"exchange": "binance"},
"strategy": {
    "signal": {"name": "market_cap"},
    "top_n": 10,
    "weighting": {"name": "market_cap"},
    "constraints": [{"name": "max_weight", "limit": 0.30}],
}

# Indice thématique équipondéré
"universe": {"theme": "layer-1"},
"strategy": {"signal": {"name": "market_cap"}, "top_n": 10, "weighting": {"name": "equal"}}

# Stratégie quantitative : les moins volatiles, parmi les 50 plus grosses
"universe": {"exchange": "binance"},
"strategy": {
    "signal": {"name": "low_vol", "days": 30},
    "top_n": 10,
    "weighting": {"name": "inverse_vol", "days": 30},
    "pool": 50,
}
```

## Architecture

```text
src/crypto_backtest/
├── __main__.py         commande crypto-backtest, qui ouvre l'application
├── app/                application web (Streamlit) : une page par fichier
├── config.py           lecture et vérification de la configuration
├── exceptions.py       erreurs du package
├── data/               univers, téléchargement, lecture et bibliothèque de données
├── strategies/         signaux, pondérations et contraintes
└── backtest/           moteur, portefeuille et résultat
notebooks/              démonstration en Python
tests/                  tests unitaires
```

À chaque rebalancement, le moteur donne à la stratégie les données connues **la veille**. Elle choisit les poids, puis le portefeuille achète et vend au prix de clôture du jour.

Principaux choix de conception :

- **Séparation du calcul et de l'affichage :** l'application lit les réglages et montre les résultats. Tous les calculs sont dans le package, utilisable sans elle.
- **Composition :** une stratégie est formée d'un signal, d'une pondération et de contraintes. On combine les règles sans écrire une classe par combinaison.
- **Classes abstraites :** `Signal`, `Weighting`, `Constraint`, `Universe` et `DataSource` définissent ce que chaque règle ou source doit fournir. Le moteur n'a pas besoin d'en savoir plus.
- **Décorateurs :** `@register` relie un nom de la configuration à une classe. `@retry` relance une requête refusée par une API.
- **Pas de triche avec le futur :** la stratégie reçoit un objet `History` qui s'arrête à la veille.

## Ajouter une règle

Il suffit d'écrire une classe. Ni le moteur ni l'application ne changent. Par exemple, dans `strategies/signals.py`, un signal qui préfère les cryptos les moins chères :

```python
@register(SIGNALS, "cheapest")
class Cheapest(Signal):
    """Prefer the coins with the lowest price."""

    def score(self, history: History) -> pd.Series:
        """Return minus the last price."""
        return -history.prices.iloc[-1]
```

On l'utilise avec `"signal": {"name": "cheapest"}`, et il apparaît dans le menu de l'application. Une pondération (`Weighting`) s'ajoute de la même façon. Une contrainte (`Constraint`) aussi, mais elle s'utilise en Python.

## Limites

- Les compositions passées des thèmes et de Binance ne sont pas disponibles. Le package utilise celles du jour du téléchargement : les cryptos disparues avant sont absentes, ce qui peut embellir les résultats (biais de survie).
- La liste des stablecoins exclus est écrite à la main dans `data/universe.py`. Un stablecoin récent peut y manquer, et la stratégie `low_vol` risque alors de le choisir.
- Le portefeuille est toujours investi à 100 %.
- Les frais sont proportionnels aux montants échangés, sans écart entre prix d'achat et de vente.

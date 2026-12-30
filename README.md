# Crypto Backtest

Package Python qui teste des stratégies d'investissement crypto sur des données passées. On décrit une stratégie dans une configuration, et le package calcule sa performance jour par jour.

Les stratégies sont *long-only* : on achète des cryptos, sans vente à découvert ni levier.

**Auteurs :** Lilian Fages et Noé Phalier. Projet de programmation orientée objet, Université Paris-Dauphine, 2026.

## Sommaire

- [Installation](#installation)
- [Utilisation](#utilisation)
- [Configuration](#configuration)
- [Télécharger des données](#télécharger-des-données)
- [Études](#études)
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

Ouvrir ensuite un nouveau terminal, puis vérifier avec `uv --version`.

**2. Installer le projet**, depuis son dossier :

```bash
uv sync --extra dev
```

**3. Vérifier que tout fonctionne :**

```bash
uv run crypto-backtest      # démonstration sur des données fictives
uv run pytest               # tests
```

## Utilisation

Une stratégie est décrite dans un fichier JSON. Quatre exemples sont prêts dans `configs/`, avec leurs données :

```bash
uv run crypto-backtest configs/market_index.json      # indice de marché
uv run crypto-backtest configs/layer1_index.json      # indice thématique
uv run crypto-backtest configs/momentum.json          # stratégie momentum
uv run crypto-backtest configs/low_volatility.json    # stratégie faible volatilité
```

Le résultat s'affiche dans le terminal. Pour l'enregistrer en CSV :

```bash
uv run crypto-backtest configs/momentum.json --output outputs/momentum
```

Le dossier contient la performance quotidienne en base 100 (`track_record.csv`), les poids cibles et effectifs, les frais de chaque rebalancement et les métriques.

Le package s'utilise aussi en Python, avec un dictionnaire :

```python
from crypto_backtest import run_backtest

config = {
    "start": "2026-02-01",
    "end": "2026-11-30",
    "source": "csv",
    "directory": "data/market_2026",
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

Cette stratégie achète chaque semaine, à parts égales, les 3 cryptos qui ont le plus monté sur 30 jours.

Le notebook [`notebooks/demo.ipynb`](notebooks/demo.ipynb) reprend cet exemple avec un graphique et une comparaison de stratégies. Il est déjà exécuté, et peut être relancé dans VS Code ou PyCharm, ou avec :

```bash
uv run --with jupyterlab jupyter lab notebooks/demo.ipynb
```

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
| `min_history` | Jours de prix nécessaires avant de pouvoir acheter une crypto (défaut : 30) |

**L'univers** se définit de trois façons :

```python
{"coins": ["bitcoin", "ethereum"]}    # une liste, avec les identifiants CoinGecko
{"theme": "layer-1"}                  # un thème CoinGecko
{"exchange": "binance"}               # toutes les cryptos de Binance
```

Avec un thème ou Binance, `"exclude": ["tether", "usd-coin"]` retire des cryptos.

**La stratégie** combine plusieurs règles :

| Règle | Choix possibles |
|---|---|
| `signal` : quelles cryptos préférer | `market_cap` (les plus grosses), `momentum` (les plus fortes hausses), `low_vol` (les moins volatiles) |
| `top_n` : combien en garder | un nombre |
| `weighting` : combien investir sur chacune | `equal` (parts égales), `market_cap` (selon la taille), `inverse_vol` (plus sur les moins volatiles) |
| `constraints` : limites, facultatif | `max_weight` (poids maximal par crypto) |
| `pool` : facultatif | ne choisir que parmi les plus grosses cryptos, par exemple `50` |

`momentum`, `low_vol` et `inverse_vol` acceptent `days`, le nombre de jours observés (défaut : 30).

Pour modifier une stratégie, il suffit de changer une ligne :

| Objectif | Configuration |
|---|---|
| Rebalancer chaque mois | `"frequency": "monthly"` |
| Limiter chaque crypto à 30 % | `"constraints": [{"name": "max_weight", "limit": 0.30}]` |
| Choisir les cryptos les moins volatiles | `"signal": {"name": "low_vol", "days": 30}` |
| Pondérer par la capitalisation | `"weighting": {"name": "market_cap"}` |

## Télécharger des données

Avec `"source": "api"`, le package télécharge les prix sur Binance et les capitalisations sur CoinGecko, puis les enregistre dans `directory`. Il suffit ensuite de remettre `"source": "csv"` pour les réutiliser.

```bash
uv run python -m examples.live      # test de connexion avec 3 cryptos
```

Aucune clé n'est nécessaire. Une clé CoinGecko gratuite accélère seulement le téléchargement. Pour l'utiliser, l'enregistrer dans un fichier hors du projet, puis :

```bash
export COINGECKO_API_KEY="$(cat /chemin/vers/coingecko.txt)"
```

Deux règles à connaître :

- CoinGecko ne donne que 365 jours de capitalisations. Une période plus ancienne est refusée si la stratégie en a besoin.
- Une donnée manquante provoque une erreur. Dans un thème ou sur Binance, la crypto concernée est écartée et notée dans `excluded.csv`.

## Études

Trois études comparent les stratégies de février à novembre 2026 :

```bash
uv run python -m examples.quant                              # indice de marché, momentum et faible volatilité
uv run python -m examples.theme_backtest --theme layer-1     # indice thématique
uv run python -m examples.sensitivity                        # effet de la fréquence et du nombre de jours
```

Pour créer les graphiques d'une étude :

```bash
uv run python -m examples.plots outputs/quant_2026
```

## Architecture

```text
src/crypto_backtest/
├── cli.py              commande crypto-backtest
├── config.py           lecture et vérification de la configuration
├── exceptions.py       erreurs du package
├── data/               univers, téléchargement et lecture des données
├── strategies/         signaux, pondérations et contraintes
└── backtest/           moteur, portefeuille et résultat
configs/                exemples de configuration
examples/               études et graphiques
notebooks/              démonstration dans un notebook
tests/                  tests unitaires
```

À chaque rebalancement, le moteur donne à la stratégie les données connues **la veille**. Elle choisit les poids, puis le portefeuille achète et vend au prix de clôture du jour.

Principaux choix de conception :

- **Composition :** une stratégie est formée d'un signal, d'une pondération et de contraintes. On combine les règles sans écrire une classe par combinaison.
- **Classes abstraites :** `Signal`, `Weighting`, `Constraint`, `Universe` et `DataSource` définissent ce que chaque règle ou source doit fournir. Le moteur n'a pas besoin d'en savoir plus.
- **Décorateurs :** `@register` relie un nom de la configuration à une classe. `@retry` relance une requête refusée par une API.
- **Pas de triche avec le futur :** la stratégie reçoit un objet `History` qui s'arrête à la veille.

## Ajouter une règle

Il suffit d'écrire une classe. Le moteur ne change pas. Par exemple, dans `strategies/signals.py`, un signal qui préfère les cryptos les moins chères :

```python
@register(SIGNALS, "cheapest")
class Cheapest(Signal):
    """Prefer the coins with the lowest price."""

    def score(self, history: History) -> pd.Series:
        """Return minus the last price."""
        return -history.prices.iloc[-1]
```

On l'utilise avec `"signal": {"name": "cheapest"}`. Une pondération (`Weighting`) ou une contrainte (`Constraint`) s'ajoute de la même façon.

## Limites

- Les compositions passées des thèmes et de Binance ne sont pas disponibles. Le package utilise celles du jour du téléchargement : les cryptos disparues avant sont absentes, ce qui peut embellir les résultats (biais de survie).
- Le portefeuille est toujours investi à 100 %.
- Les frais sont proportionnels aux montants échangés, sans écart entre prix d'achat et de vente.

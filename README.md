# Crypto Backtest 272

Simulation quotidienne de portefeuilles crypto long-only. Une même fonction calcule un indice de marché, un indice thématique ou une stratégie quantitative à partir d’un dictionnaire de configuration.

## Installation et exécution

Depuis la racine du dépôt, avec Python 3.10 ou plus récent et un environnement virtuel actif.

```bash
uv sync --locked --extra dev
uv run --locked python -m unittest discover -s tests
uv run --locked python -m src
uv run --locked python -m examples.compare
```

La démonstration utilise des CSV fictifs et fonctionne hors ligne. Les trois premiers niveaux sont 100, 105 et 99,50. Le script de comparaison exécute quatre configurations avec les mêmes dates, les mêmes fichiers et la même fréquence.

## Exemple

```python
from src import run_backtest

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

result = run_backtest(config)
print(result)
result.to_csv("outputs/market")
```

| Paramètre | Valeurs et conventions |
|---|---|
| `start`, `end` | Dates UTC incluses au format AAAA-MM-JJ. Trois niveaux au minimum pour estimer la volatilité. |
| `source`, `directory` | `csv` pour lire un dossier local ou `api` pour y enregistrer une nouvelle collecte. |
| `universe` | Liste d’identifiants CoinGecko sous `coins` ou thème avec compositions datées, par exemple `{"theme": "demo_defi"}`. Les deux formats fonctionnent en CSV et en API. |
| `frequency` | Première date investie, puis `daily`, `weekly` tous les sept jours ou `monthly` le premier jour du mois. |
| `initial_value`, `risk_free_rate` | Valeur initiale positive, 100 par défaut. Taux annuel effectif en décimal, 0 par défaut. |
| `min_history` | 30 clôtures consécutives par défaut. Une fenêtre de L rendements exige au moins L+1 prix. |
| `signal`, `top_n` | Les N meilleurs scores parmi les actifs éligibles. Classement par `market_cap`, `momentum` ou `low_vol`. |
| `weighting` | `market_cap`, `equal` ou `inverse_vol`. Pour les règles qui utilisent des rendements, `days` vaut 30 par défaut. |
| `constraints` | Liste facultative. `max_weight` redistribue l’excédent au prorata des autres poids. Un plafond incompatible avec un investissement intégral lève `ConfigError`. |

Le fichier [examples/compare.py](examples/compare.py) illustre la sélection par thème, la pondération inverse à la volatilité et les combinaisons de règles.

## Comparer les stratégies quantitatives

Le script [examples/quant.py](examples/quant.py) compare quatre stratégies long-only à un indice de marché. À signal donné, les deux pondérations portent sur les mêmes actifs. Seule la répartition des poids change.

```bash
# Démo hors ligne sur les quatre actifs fictifs du dépôt
uv run --locked python -m examples.quant

# Étude sur six paires Binance en USDT
uv run --locked python -m examples.quant --real
```

La démo retient deux actifs avec une fenêtre de trois rendements. L’étude réelle couvre le 1er février au 30 novembre 2026. Chaque semaine, les cinq scénarios retiennent trois actifs parmi BTC, ETH, SOL, XRP, BNB et DOGE. Les 31 clôtures de janvier permettent de calculer 30 rendements avant la première transaction. Le taux sans risque et les frais sont nuls.

| Sélection | Pondération |
|---|---|
| Trois plus grandes capitalisations historiques | Proportionnelle à la capitalisation, plafonnée à 50 % par actif |
| Trois meilleurs rendements cumulés sur 30 jours | Poids égaux ou proportionnels à l’inverse de la volatilité sur 30 jours |
| Trois volatilités les plus faibles sur 30 jours | Poids égaux ou proportionnels à l’inverse de la volatilité sur 30 jours |

En mode `--real`, le script lit `assets.csv`, `prices.csv` et `caps.csv` dans `data/quant_2026/`. Sans CSV dans ce dossier, l’indice de marché lance la collecte et les quatre autres stratégies réutilisent ces données. Un dossier incomplet déclenche une erreur. La fenêtre de 365 jours de CoinGecko limite la possibilité de refaire cette collecte. Pour reproduire exactement l’étude sur un autre poste, copier les trois CSV dans le même dossier local, ignoré par Git.

Les résultats sont enregistrés dans `outputs/quant_demo/` ou `outputs/quant_2026/`. Le fichier `summary.csv` regroupe les cinq indicateurs et `track_records.csv` aligne les courbes en base 100. Chaque sous-dossier contient aussi les poids cibles et les poids effectifs.

L’univers de six actifs est fixé pour cette comparaison. Ce choix peut introduire un biais de survie et limite la portée des résultats à cet échantillon et à cette période.

### Visualiser les résultats

Après avoir exécuté un ou plusieurs backtests, le script de visualisation lit les CSV de résultats. Il accepte un dossier contenant les exports d'un scénario, ou un dossier dont chaque sous-dossier contient un scénario sur les mêmes dates.

```bash
uv sync --locked --extra dev
uv run --locked python -m examples.quant --real
uv run --locked python -m examples.plots outputs/quant_2026
```

Les quatre PNG sont enregistrés dans le sous-dossier `figures/`.

| Fichier | Contenu |
|---|---|
| `performance.png` | Séries quotidiennes en base 100 |
| `drawdowns.png` | Perte relative au plus haut atteint à chaque date |
| `risk_return.png` | Rendement et volatilité annualisés |
| `weights.png` | Poids effectifs quotidiens, y compris entre les transactions |

Matplotlib génère les graphiques sans interface graphique ni requête réseau. Les scénarios comparés doivent avoir exactement le même calendrier de valorisation. Les résultats restent dans `outputs/`, ignoré par Git. Pour la démo fictive, utiliser `uv run --locked python -m examples.quant` puis `uv run --locked python -m examples.plots`. Pour les deux variantes thématiques, lancer `examples.theme_backtest` puis passer `outputs/demo_defi` au script de visualisation.

## Données de marché

```bash
uv run --locked python -m examples.live
```

L’exemple télécharge les données de Bitcoin, Ethereum et Solana sur les 30 derniers jours UTC terminés, avec un historique de préparation. Il espace les appels CoinGecko, enregistre les données dans `data/<horodatage>/`, puis vérifie que la relecture CSV reproduit les courbes, les poids et les indicateurs. Compter au moins 38 secondes de collecte. Les fichiers déjà enregistrés sont conservés.

Pour rejouer une collecte depuis la racine, sans requête réseau, on peut lire la dernière configuration enregistrée.

```python
import json
from pathlib import Path
from src import run_backtest

path = max(Path("data").glob("*/replay.json"))
config = json.loads(path.read_text(encoding="utf-8"))
print(run_backtest(config))
```

| Table | Colonnes requises |
|---|---|
| `assets.csv` | `coin_id, pair, first_close` |
| `prices.csv` | `date, coin_id, close` |
| `caps.csv` | `available_date, coin_id, cap_usd` si la sélection ou la pondération utilise les capitalisations |
| `themes.csv` | `as_of, theme, coin_id` pour un thème. Chaque relevé contient sa composition complète. |

Les [paires Binance référencées par CoinGecko](https://docs.coingecko.com/reference/exchanges-id-tickers) sont filtrées sur USDT. Les [clôtures spot](https://developers.binance.com/docs/binance-spot-api-docs/rest-api/market-data-endpoints) proviennent de Binance. Pour les [capitalisations historiques](https://docs.coingecko.com/demo/reference/coins-id-market-chart), la collecte demande 365 jours, conserve les observations à minuit UTC et ajoute par prudence un jour à la date de mesure `observed_date` pour obtenir `available_date`. Une information nécessaire absente provoque une `DataError`.

Si une décision nécessite des capitalisations hors de cette fenêtre, le mode API refuse la période avant la collecte. Les stratégies purement fondées sur les prix et les fichiers CSV historiques ne sont pas soumis à cette limite. Si la colonne facultative `observed_date` figure dans les CSV de capitalisations, sa date doit précéder `available_date`.

La collecte évite les requêtes de capitalisation des actifs trop récemment cotés pour être éligibles à un quelconque rebalancement du scénario. Leurs prix et leurs métadonnées restent enregistrés. Pour rejouer une configuration différente, vérifier que les CSV couvrent aussi son univers, ses dates de décision et ses besoins en historique.

La résolution des paires actuelles peut exclure les actifs radiés. Quand un relevé thématique précise la colonne `pair`, la collecte réutilise les paires USDT enregistrées. Une paire ambiguë ou un changement de paire sur la période provoque une `DataError`.

### Observer la composition d’un thème

```bash
uv run --locked python -m examples.theme
```

Le script vérifie la catégorie `layer-1`, parcourt toutes les pages de membres et conserve uniquement les actifs du panier Bitcoin, Ethereum, Solana et USDC disposant d’une paire Binance en USDT. Les quatre paires demandées doivent être identifiables. La collecte prend environ 40 secondes avec le délai prévu entre les appels.

Le fichier `data/theme_demo/themes.csv` conserve le premier relevé de chaque journée UTC. Chaque ligne indique la date, le thème, l’identifiant CoinGecko et la paire Binance. Le relevé représente le thème à l’intérieur du panier étudié, à la date de collecte. Les capitalisations courantes sont ignorées.

### Tester un indice thématique

```bash
uv run --locked python -m examples.theme_backtest
```

Cette démo hors ligne compare les trois plus grosses capitalisations du thème fictif `demo_defi` avec deux pondérations, par capitalisation plafonnée à 60 % et à poids égaux. Le relevé du 7 mars remplace `coin_a` par `coin_d` pour la transaction du 8 mars. Les résultats se trouvent dans `outputs/demo_defi/`.

Pour utiliser les observations de `examples.theme`, attendre trois journées UTC complètes après le premier relevé, puis lancer la commande suivante.

```bash
uv run --locked python -m examples.theme_backtest --layer-1
```

La période va du lendemain du premier relevé à la dernière journée UTC terminée. Les prix et les capitalisations sont téléchargés une fois par période dans `data/layer-1/`, puis relus en CSV pour la seconde pondération. La composition reste celle du dernier relevé disponible. Relancer `examples.theme` les jours où l’on souhaite observer une évolution du thème.

Pour sa propre configuration, placer `themes.csv` dans un dossier de collecte sans données de marché, choisir `"source": "api"` et `"universe": {"theme": "layer-1"}`. À chaque transaction J, le moteur retient le dernier relevé connu à J−1. Si aucun relevé ne couvre la première décision, il s’arrête avant tout téléchargement. Seuls les actifs des relevés utiles sont demandés. Pour rejouer la période, garder le même dossier et passer à `"source": "csv"`.

## Méthode et résultats

À la clôture J, les positions de la veille reçoivent le rendement du jour. Aux dates de transaction, la stratégie exploite les données disponibles jusqu’à J−1 et applique sa cible à la clôture J. Le premier rendement de cette cible est celui de J à J+1. Les quantités sont fractionnaires, sans frais. Les poids dérivent entre deux transactions.

- `track_record.csv` contient la valeur du portefeuille et la série en base 100.
- `target_weights.csv` contient les cibles aux dates de transaction.
- `effective_weights.csv` contient les poids quotidiens après transaction éventuelle.
- `metrics.csv` regroupe le rendement total, le rendement annualisé géométrique, la volatilité annualisée, le Sharpe et le maximum drawdown signé. L’annualisation repose sur 365 jours. Le Sharpe est indéfini en cas de volatilité nulle.

## Organisation

- [data](src/data) charge et valide les séries historiques.
- [strategies](src/strategies) compose un signal, une sélection, une pondération et des contraintes.
- [backtest](src/backtest) gère le calendrier, le portefeuille et les résultats.

Pour ajouter un signal, créer une sous-classe de `Signal` dans [signals.py](src/strategies/signals.py), définir `score(history)` et l’enregistrer avec `@register(SIGNALS, "nom")`. Un score plus élevé est prioritaire. La règle précise son besoin en prix avec `days` et en capitalisations avec `needs_caps`. Le moteur reste inchangé.

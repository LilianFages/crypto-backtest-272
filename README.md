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
    "transaction_cost_bps": 0.0,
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
| `transaction_cost_bps` | Coût global par unité de turnover, en points de base, 0 par défaut. 10 correspond à 0,10 % pour une rotation intégrale. |
| `min_history` | 30 clôtures consécutives par défaut. Une fenêtre de L rendements exige au moins L+1 prix. |
| `signal`, `top_n` | Les N meilleurs scores parmi les actifs éligibles. Classement par `market_cap`, `momentum` ou `low_vol`. |
| `weighting` | `market_cap`, `equal` ou `inverse_vol`. Pour les règles qui utilisent des rendements, `days` vaut 30 par défaut. |
| `constraints` | Liste facultative. `max_weight` redistribue l’excédent au prorata des autres poids. La redistribution reste limitée aux poids positifs. Un plafond incompatible avec un investissement intégral lève `ConfigError`. |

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

Conserver ce jeu de CSV et le transmettre avec le projet aux personnes qui doivent reproduire l'étude. Un clone seul suffit pour exécuter les tests et les exemples fictifs, mais une nouvelle collecte API ne garantit pas de retrouver exactement les mêmes observations historiques.

Les résultats sont enregistrés dans `outputs/quant_demo/` ou `outputs/quant_2026/`. Le fichier `summary.csv` regroupe les cinq indicateurs et `track_records.csv` aligne les courbes en base 100. Chaque sous-dossier contient aussi les poids cibles et les poids effectifs.

L’univers de six actifs est fixé pour cette comparaison. Ce choix peut introduire un biais de survie et limite la portée des résultats à cet échantillon et à cette période.

### Étudier les coûts de transaction

```bash
uv run --locked python -m examples.quant --real --cost-bps 10
```

Cette option conserve la comparaison brute et exécute les cinq stratégies une seconde fois avec une hypothèse de coût de 10 points de base, sans nouvelle collecte. Les courbes nettes sont enregistrées dans `outputs/quant_2026_net_10bps/`. Le tableau `cost_impact.csv` compare le rendement brut, le rendement net, leur écart en points de pourcentage, le turnover annualisé et les coûts cumulés en unités de valeur du portefeuille. Pour tracer les performances nettes, passer ce dossier à `examples.plots`.

Le turnover à une transaction J est la moitié de la somme des écarts absolus entre les poids cibles et les poids effectivement détenus juste avant la transaction, sur l'union des actifs vendus et achetés. Une rotation totale vaut 1. Le coût est la valeur avant transaction multipliée par ce turnover et par `transaction_cost_bps / 10000`. Il est déduit de la valeur, puis le portefeuille adopte les poids cibles. Le turnover annualisé vaut la somme des turnovers multipliée par 365 et divisée par le nombre de jours écoulés.

Il s'agit d'un modèle proportionnel simplifié, où le taux représente le coût global d'une rotation, sans prix d'exécution distincts, spread explicite, impact de marché ni glissement. L'investissement initial est exempt de coût et de turnover pour conserver une convention de départ commune en base 100. Les frais réels d'une plateforme et les frais sur chaque ordre peuvent différer.

### Sensibilité aux paramètres

```bash
# Démonstration hors ligne
uv run --locked python -m examples.sensitivity

# Même univers et mêmes dates que l'étude quantitative de 2026
uv run --locked python -m examples.sensitivity --real
uv run --locked python -m examples.sensitivity --real --cost-bps 10
```

L'étude utilise exclusivement les CSV déjà conservés. Les quatre stratégies sont comparées pour trois fenêtres de rendements (7, 14 et 30 jours) et deux fréquences (hebdomadaire et mensuelle). Pour chaque combinaison, la même fenêtre est utilisée par le signal et, le cas échéant, la pondération inverse à la volatilité. L'historique minimum reste fixé à 31 clôtures pour tous les scénarios, y compris les indices de référence. Cela évite de changer le critère d'éligibilité des actifs lorsque la fenêtre d'estimation varie.

Les 24 variantes quantitatives sont comparées à deux indices de marché (un par fréquence). Les autres paramètres sont inchangés : six actifs en entrée, trois retenus, dates du 1er février au 30 novembre 2026, taux sans risque nul, coût constant pour une exécution donnée. Les fenêtres de la démo fictive sont de 2, 3 et 7 rendements, sur la période du 28 février au 15 mars, pour couvrir au moins une échéance mensuelle.

Le dossier `outputs/sensitivity_2026_0bps/` (ou `outputs/sensitivity_2026_10bps/`) contient :

- `summary.csv` : 26 scénarios avec leurs paramètres, les cinq indicateurs, l'écart de rendement total au marché de même fréquence (`excess_return`, en décimal), le turnover annualisé, les coûts cumulés et le nombre de rééquilibrages programmés hors allocation initiale. La fenêtre 0 désigne un indice de marché sans estimation sur les rendements.
- `track_records.csv` : les 26 courbes alignées en base 100.
- `sensitivity.png` : sensibilité de l'écart au marché (points de pourcentage) et du turnover annualisé, avec la même échelle entre fréquences.

Il s'agit d'une analyse de sensibilité sur un échantillon unique, pas d'une optimisation de paramètres ni d'une preuve de robustesse hors échantillon. Tous les scénarios sont conservés, sans sélection du meilleur résultat a posteriori.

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

Les [paires Binance référencées par CoinGecko](https://docs.coingecko.com/reference/exchanges-id-tickers) sont filtrées sur USDT. Les [clôtures spot](https://developers.binance.com/docs/binance-spot-api-docs/rest-api/market-data-endpoints) proviennent de Binance. Pour les [capitalisations historiques](https://docs.coingecko.com/demo/reference/coins-id-market-chart), la collecte demande 365 jours, conserve les observations à minuit UTC et ajoute par prudence un jour à la date de mesure `observed_date` pour obtenir `available_date`. Une information nécessaire absente ou une réponse API mal formée provoque une `DataError`.

Si une décision nécessite des capitalisations hors de cette fenêtre, le mode API refuse la période avant la collecte. Les stratégies purement fondées sur les prix et les fichiers CSV historiques ne sont pas soumis à cette limite. Si la colonne facultative `observed_date` figure dans les CSV de capitalisations, sa date doit précéder `available_date`.

La collecte évite les requêtes de capitalisation des actifs trop récemment cotés pour être éligibles à un quelconque rebalancement du scénario. Leurs prix et leurs métadonnées restent enregistrés. Pour rejouer une configuration différente, vérifier que les CSV couvrent aussi son univers, ses dates de décision et ses besoins en historique.

La résolution des paires actuelles peut exclure les actifs radiés. Quand un relevé thématique précise la colonne `pair`, la collecte réutilise les paires USDT enregistrées. La résolution recherche les paires par pages jusqu'à avoir trouvé les actifs demandés. Une ambiguïté rencontrée dans les pages consultées ou un changement de paire dans les relevés utilisés provoque une `DataError`.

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

#### Étude rétrospective complémentaire

```bash
uv run --locked python -m examples.quant --real
uv run --locked python -m examples.theme_backtest --fixed-basket
```

Cette option étudie les prix et les capitalisations du panier Layer 1 observé au premier relevé conservé, entre le 1er février et le 30 novembre 2026. La date effective du relevé et les actifs sont affichés. L'univers est transmis en tant que liste fixe `coins`, jamais sous forme de compositions antidatées. Le panier est plafonné à 50 % par actif dans la variante pondérée par capitalisation pour rester comparable à l'indice de marché de l'étude quantitative. Le second scénario est équipondéré. Les résultats se trouvent dans `outputs/layer-1_fixed_basket/`.

Cette comparaison est descriptive et conditionnée à une sélection ex post : la composition du thème à chaque date passée est inconnue. Elle peut donc comporter un biais de sélection et ne doit pas être présentée comme une stratégie historiquement réalisable à partir d'informations disponibles en février 2026. Le mode chronologique `--layer-1` conserve sa propre règle de disponibilité des observations.

## Méthode et résultats

À la clôture J, les positions de la veille reçoivent le rendement du jour. Aux dates de transaction, la stratégie exploite les données disponibles jusqu’à J−1 et applique sa cible à la clôture J après déduction des coûts éventuels. Le premier rendement de cette cible est celui de J à J+1. Les quantités sont fractionnaires. Les poids dérivent entre deux transactions. Un poids nul n'est pas une position détenue ; il reste visible dans les exports.

- `track_record.csv` contient la valeur du portefeuille et la série en base 100.
- `target_weights.csv` contient les cibles aux dates de transaction.
- `effective_weights.csv` contient les poids quotidiens après transaction éventuelle.
- `metrics.csv` regroupe le rendement total, le rendement annualisé géométrique, la volatilité annualisée, le Sharpe et le maximum drawdown signé. L’annualisation repose sur 365 jours. Le Sharpe est indéfini en cas de volatilité nulle.
- `rebalancing.csv` contient le turnover et le coût de chaque rebalancement. Les deux valeurs sont nulles lors de l'investissement initial.

## Organisation

| Module | Responsabilité |
|---|---|
| [config.py](src/config.py) | La dataclass `Scenario` transforme la configuration en objets validés. |
| [data](src/data) | Les sous-classes de `DataSource` alimentent `MarketData`; `History` isole les données connues au moment de la décision. |
| [strategies](src/strategies) | `Strategy` compose les objets de sélection, de pondération et de contraintes. |
| [backtest](src/backtest) | Le moteur organise le calendrier; `Portfolio` porte l'état investi et `BacktestResult` expose les résultats et leurs métriques. |
| [examples](examples) | Scripts d'utilisation, comparaisons et figures. Ils utilisent le point d'entrée public. |

Le registre de classes reprend l'idée du registre des instruments de l'exercice EOD (séance 4). Les classes abstraites définissent les méthodes attendues. `DataSource` initialise aussi le chemin du dossier commun aux deux sources. La composition permet à une même stratégie d'utiliser différentes règles sans multiplier les sous-classes de stratégies.

| Nouvelle règle | Classe à étendre | Méthode et décorateur |
|---|---|---|
| Signal | `Signal` | `score(history)`, `@register(SIGNALS, "nom")` |
| Pondération | `Weighting` | `compute(history, selected)`, `@register(WEIGHTINGS, "nom")` |
| Contrainte | `Constraint` | `apply(weights)`, `@register(CONSTRAINTS, "nom")` |

Un score plus élevé est prioritaire. La pondération puis chaque contrainte doivent renvoyer une série de poids finis, positifs ou nuls, dont la somme vaut un. Le moteur refuse une règle invalide avant toute transaction. Une règle de sélection ou de pondération indique son nombre de rendements requis avec `days` et son besoin en capitalisations avec `needs_caps`. La configuration suffit ensuite à choisir cette règle. Les tests injectent de nouvelles classes dans les registres et vérifient que le moteur les utilise sans changement.

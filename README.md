# Price Pulse

Cryptocurrency market monitoring in a Streamlit dashboard, with SQLite persistence and a product-price scraping CLI.

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-dashboard-FF4B4B?logo=streamlit&logoColor=white)](https://streamlit.io/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](#license)

## Overview

Price Pulse combines two interfaces in one Python package:

- A Streamlit dashboard retrieves cryptocurrency market data from the CoinGecko API, displays current and historical prices, and stores snapshots, history, and alert rules in SQLite.
- A Click-based command-line interface retrieves product listings from Amazon or eBay and can save those listings to the same SQLite database.

The dashboard supports USD, EUR, GBP, JPY, and KRW. CoinGecko access and product scraping require an internet connection; no API key is required by the current implementation.

## Features

- Current prices for the top 10 cryptocurrencies by market capitalization
- Seven-, 30-, and 90-day historical price charts
- Side-by-side price comparison for selected cryptocurrencies
- Creation and deletion of above/below price alert rules
- Automatic dashboard refresh with a configurable interval
- Amazon and eBay search-result scraping from the command line
- Optional persistence of scraped listings
- SQLite storage for market snapshots, price history, alert rules, and product listings

> [!NOTE]
> Alert rules are stored and displayed by the dashboard. The project does not currently evaluate them or send notifications.

## Architecture

```text
                         +----------------+
                         | CoinGecko API  |
                         +-------+--------+
                                 |
                                 v
+--------+               +-------+--------+
| User   +-------------->| Streamlit UI   |
+---+----+               | dashboard.py   |
    |                    +-------+--------+
    |                            |
    |                            v
    |                    +-------+--------+
    +------------------->| SQLite         |
    |                    | database.py    |
    |                    +-------+--------+
    |                            ^
    v                            |
+---+----------------+           |
| Click CLI          +-----------+
| cli.py / scraper.py|  --save
+---+----------------+
    |
    v
+---+----------------+
| Amazon or eBay     |
| search results     |
+--------------------+
```

Pydantic models in `models.py` define the data exchanged by the CoinGecko client, scraper, dashboard, and SQLAlchemy persistence layer.

## Installation

Price Pulse requires Python 3.10 or later.

```bash
git clone https://github.com/Trac3r00/price-pulse.git
cd price-pulse
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e .
```

On Windows PowerShell, activate the virtual environment with:

```powershell
.venv\Scripts\Activate.ps1
```

### Docker

The included image runs the dashboard on port `8501`:

```bash
docker build -t price-pulse .
docker run --rm -p 8501:8501 price-pulse
```

To retain the SQLite database outside the container:

```bash
mkdir -p data
docker run --rm -p 8501:8501 \
  -e DB_PATH=/data/price_pulse.db \
  -v "$(pwd)/data:/data" \
  price-pulse
```

## Usage

### Dashboard

Start the Streamlit application from the repository root:

```bash
streamlit run src/price_pulse/dashboard.py
```

Open <http://localhost:8501>. The dashboard retrieves the top 10 coins, writes current and seven-day historical data to SQLite, and provides controls for currency, history range, alert rules, and coin comparison.

### Command-line interface

Install the project as described above, then use the `price-pulse` command:

```bash
# Search Amazon and store up to five results
price-pulse scrape --source amazon --query "laptop" --max-results 5 --save

# Search eBay without storing the results
price-pulse scrape --source ebay --query "iphone" --max-results 5

# Show the 20 most recent stored listings
price-pulse listings --limit 20

# Show stored Amazon listings only
price-pulse listings --source amazon --limit 10
```

Run `price-pulse --help` or `price-pulse <command> --help` for the complete command reference.

The scraper reads public search-result pages. Results depend on the current page markup and may be unavailable if a site rejects automated requests.

## Configuration

The application reads these environment variables:

| Variable | Default | Used by | Description |
| --- | --- | --- | --- |
| `DB_PATH` | `price_pulse.db` | Dashboard and CLI | Path to the SQLite database. Parent directories are created automatically. |
| `REFRESH_INTERVAL` | `30` | Dashboard | Browser refresh interval in seconds. The value must be an integer. |

For example:

```bash
export DB_PATH="$HOME/.local/share/price-pulse/price_pulse.db"
export REFRESH_INTERVAL=60
streamlit run src/price_pulse/dashboard.py
```

The CLI loads variables from a `.env` file through `python-dotenv`. The dashboard reads variables from its process environment, so export them before starting Streamlit or pass them with Docker's `-e` option.

## Development

Install the package with its development dependencies:

```bash
python -m pip install -e ".[dev]"
```

Run the test suite:

```bash
pytest
```

Pytest is configured in `pyproject.toml` to discover tests under `tests/` and report coverage for `price_pulse`. The current suite uses mocked HTTP responses and temporary SQLite databases; it does not make live requests to CoinGecko, Amazon, or eBay.

## Project structure

```text
price-pulse/
├── src/price_pulse/
│   ├── cli.py          # Click command-line interface
│   ├── coingecko.py    # CoinGecko API client
│   ├── dashboard.py    # Streamlit application
│   ├── database.py     # SQLAlchemy and SQLite persistence
│   ├── models.py       # Pydantic data models
│   └── scraper.py      # Amazon and eBay product scraper
├── tests/test_core.py
├── .env.example
├── Dockerfile
├── pyproject.toml
└── requirements.txt
```

## License

The project metadata declares this project under the MIT License.

## Author

Maintained by [Minseo Choi](https://github.com/Trac3r00).

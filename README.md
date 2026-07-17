# 🚀 Price Pulse

> Production-quality price tracking + comparison web app built by **Minseo Choi**.

[![Python](https://img.shields.io/badge/python-3.10%2B-blue)](https://www.python.org/)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Streamlit](https://img.shields.io/badge/dashboard-Streamlit-FF4B4B)](https://streamlit.io/)

**Price Pulse** tracks cryptocurrency prices in real-time via the [CoinGecko](https://www.coingecko.com/) free API, stores historical data in SQLite, and exposes an interactive Streamlit dashboard. It also includes a CLI scraper module for Amazon and eBay product prices, using rotating user-agents and BeautifulSoup.

---

## 👀 Live Demo

```bash
git clone https://github.com/trac3r00/price-pulse.git
cd price-pulse
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
streamlit run src/price_pulse/dashboard.py
```

---

## 🖼️ Screenshots

> Place screenshots in `docs/screenshots/` and replace the placeholders below.

| Dashboard | Alerts | Comparison |
|---|---|---|
| ![Dashboard](docs/screenshots/dashboard.png) | ![Alerts](docs/screenshots/alerts.png) | ![Comparison](docs/screenshots/comparison.png) |

---

## 🏗️ Architecture

```
                    +--------------------+
                    |   CoinGecko API    |
                    +---------+----------+
                              |
                              v
+------------------+  +------------------+
|  Streamlit UI    |  |  CoinGeckoClient |
|  (dashboard.py)  |  |  (coingecko.py)  |
+--------+---------+  +---------+--------+
         |                      |
         v                      v
+------------------+  +------------------+
|   SQLite DB      |  |  CLI Scraper     |
|  (database.py)   |  |  (scraper.py)    |
+--------+---------+  +---------+--------+
         |                      |
         +----------+-------------+
                    v
           +------------------+
           |  Product Models  |
           |   (models.py)    |
           +------------------+
```

---

## 📚 Project Structure

```
price-pulse/
├── src/
│   └── price_pulse/
│       ├── __init__.py
│       ├── cli.py              # CLI entry point
│       ├── coingecko.py        # CoinGecko API client
│       ├── dashboard.py        # Streamlit dashboard
│       ├── database.py         # SQLite persistence
│       ├── models.py           # Pydantic data models
│       └── scraper.py          # Amazon/eBay scraper
├── tests/
│   └── test_core.py          # Passing pytest suite
├── pyproject.toml
├── requirements.txt
├── Dockerfile
├── .env.example
└── README.md
```

---

## ⚙️ Setup

### Local

```bash
# 1. Clone the repository
git clone https://github.com/trac3r00/price-pulse.git
cd price-pulse

# 2. Create a virtual environment
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Optional: copy environment variables
cp .env.example .env

# 5. Run the dashboard
streamlit run src/price_pulse/dashboard.py
```

The dashboard is available at `http://localhost:8501` and refreshes every 30 seconds.

### Docker

```bash
docker build -t price-pulse .
docker run -p 8501:8501 price-pulse
```

---

## 📈 Features

- **Live price cards**: top 10 cryptocurrencies by market cap.
- **Interactive history charts**: 7d, 30d, 90d ranges powered by Plotly.
- **Price alerts**: above/below threshold alerts stored in SQLite.
- **Multi-currency comparison**: side-by-side bar chart across selected coins.
- **Auto-refresh**: dashboard refreshes every 30 seconds.
- **CLI scraper**: scrape Amazon/eBay prices with user-agent rotation.
- **SQLite persistence**: historical prices, alerts, and scraped listings.

---

## 🚀 CLI Usage

```bash
# Scrape Amazon for laptops and save to the database
price-pulse scrape --source amazon --query "laptop" --max-results 5 --save

# Scrape eBay
price-pulse scrape --source ebay --query "iphone" --max-results 5

# View recent scraped listings
price-pulse listings --limit 20
```

---

## 🧪 Testing

```bash
pytest
```

The test suite uses mocked HTTP responses and a temporary SQLite database so no network or persistent state is required.

---

## 📋 License

MIT © 2024 Minseo Choi

---

## 👋 Author

Built by **Minseo Choi** ([trac3r00](https://github.com/trac3r00))  
Email: rt.cms012@gmail.com

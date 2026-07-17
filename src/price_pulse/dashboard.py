"""Streamlit dashboard for live crypto price tracking and alerts."""
from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta
from decimal import Decimal

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from price_pulse.coingecko import CoinGeckoClient, CoinGeckoError
from price_pulse.database import Database
from price_pulse.models import CoinPrice, PriceAlert

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

CURRENCY_OPTIONS = ["usd", "eur", "gbp", "jpy", "krw"]
HISTORY_DAYS_OPTIONS = {"7d": 7, "30d": 30, "90d": 90}
REFRESH_INTERVAL = int(os.getenv("REFRESH_INTERVAL", 30))


@st.cache_resource
def get_db() -> Database:
    """Return a cached database instance."""
    return Database()


@st.cache_data(ttl=30)
def fetch_top_coins(currency: str = "usd") -> list[CoinPrice]:
    """Fetch top 10 coins with a short cache to reduce API calls."""
    client = CoinGeckoClient(currency=currency)
    try:
        return client.top_coins(limit=10)
    except CoinGeckoError as exc:
        logger.exception("Failed to fetch top coins")
        st.error(f"Could not fetch live prices: {exc}")
        return []


@st.cache_data(ttl=300)
def fetch_coin_history(coin_id: str, currency: str, days: int) -> pd.DataFrame:
    """Fetch price history and return a DataFrame."""
    client = CoinGeckoClient(currency=currency)
    try:
        points = client.coin_history(coin_id, days=days)
    except CoinGeckoError as exc:
        logger.exception("Failed to fetch history for %s", coin_id)
        st.error(f"Could not load history for {coin_id}: {exc}")
        return pd.DataFrame()
    if not points:
        return pd.DataFrame()
    df = pd.DataFrame([p.model_dump() for p in points])
    df["price"] = df["price"].astype(float)
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    return df


@st.cache_data(ttl=30)
def load_supported_coins(currency: str = "usd") -> list[dict[str, str]]:
    """Load supported coins for the comparison selector."""
    client = CoinGeckoClient(currency=currency)
    try:
        return client.supported_coins()
    except CoinGeckoError:
        return []


def _format_price(value: Decimal | float, currency: str) -> str:
    symbol = {"usd": "$", "eur": "€", "gbp": "£", "jpy": "¥", "krw": "₩"}.get(
        currency.lower(), "$"
    )
    return f"{symbol}{value:,.2f}"


def _render_price_cards(coins: list[CoinPrice], currency: str) -> None:
    cols = st.columns(5)
    for idx, coin in enumerate(coins[:10]):
        with cols[idx % 5]:
            change = float(coin.price_change_24h)
            change_color = "green" if change >= 0 else "red"
            delta = f"{change:+.2f} USD"
            st.metric(
                label=f"{coin.name} ({coin.symbol.upper()})",
                value=_format_price(coin.current_price, currency),
                delta=delta,
                delta_color=change_color,
            )


def _render_history_chart(coin_id: str, currency: str, days_label: str) -> None:
    days = HISTORY_DAYS_OPTIONS[days_label]
    df = fetch_coin_history(coin_id, currency, days)
    if df.empty:
        st.info("No history data available.")
        return
    fig = go.Figure(
        data=[
            go.Scatter(
                x=df["timestamp"],
                y=df["price"],
                mode="lines",
                fill="tozeroy",
                name=coin_id,
            )
        ]
    )
    fig.update_layout(
        title=f"{coin_id.upper()} Price History — {days_label}",
        xaxis_title="Date",
        yaxis_title=f"Price ({currency.upper()})",
        template="plotly_white",
        margin={"l": 40, "r": 40, "t": 50, "b": 40},
    )
    st.plotly_chart(fig, use_container_width=True)


def _render_alerts(db: Database, coins: list[CoinPrice]) -> None:
    st.subheader("Price Alerts")
    coin_ids = [c.id for c in coins]
    with st.form("alert_form", clear_on_submit=True):
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            selected_coin = st.selectbox("Coin", coin_ids)
        with col2:
            direction = st.selectbox("Trigger", ["above", "below"])
        with col3:
            target = st.number_input("Target price", min_value=0.0, value=100.0, step=1.0)
        with col4:
            alert_currency = st.selectbox("Currency", CURRENCY_OPTIONS, key="alert_currency")
        submitted = st.form_submit_button("Add Alert")
        if submitted:
            db.create_alert(
                PriceAlert(
                    coin_id=selected_coin,
                    currency=alert_currency,
                    target_price=Decimal(str(target)),
                    direction=direction,
                )
            )
            st.success("Alert created!")

    active_alerts = db.get_active_alerts()
    if active_alerts:
        st.write("Active alerts:")
        for alert in active_alerts:
            col1, col2, col3 = st.columns([3, 1, 1])
            with col1:
                st.write(
                    f"**{alert.coin_id}** {alert.direction} {_format_price(alert.target_price, alert.currency)}"
                )
            with col2:
                if st.button("Delete", key=f"del_{alert.id}"):
                    db.delete_alert(alert.id)
                    st.rerun()


def _render_comparison(currency: str) -> None:
    st.subheader("Multi-Currency Comparison")
    supported = load_supported_coins(currency)
    id_to_name = {c["id"]: c["name"] for c in supported}
    default_ids = ["bitcoin", "ethereum", "solana", "cardano", "polkadot"]
    available = [c for c in default_ids if c in id_to_name] or list(id_to_name.keys())[:5]
    selected = st.multiselect(
        "Select coins",
        options=list(id_to_name.keys()),
        default=available[:5],
    )
    if not selected:
        st.info("Select at least one coin to compare.")
        return

    client = CoinGeckoClient(currency=currency)
    try:
        data = client._get(
            "coins/markets",
            params={
                "vs_currency": currency,
                "ids": ",".join(selected),
                "order": "market_cap_desc",
                "sparkline": "false",
            },
        )
    except CoinGeckoError as exc:
        st.error(f"Comparison error: {exc}")
        return

    df = pd.DataFrame(data)
    if df.empty:
        st.info("No comparison data available.")
        return
    df["current_price"] = df["current_price"].astype(float)
    fig = go.Figure(
        data=[
            go.Bar(
                x=df["name"],
                y=df["current_price"],
                marker_color="royalblue",
            )
        ]
    )
    fig.update_layout(
        title=f"Price Comparison ({currency.upper()})",
        xaxis_title="Coin",
        yaxis_title=f"Price ({currency.upper()})",
        template="plotly_white",
    )
    st.plotly_chart(fig, use_container_width=True)


def main() -> None:
    """Entry point for the Streamlit dashboard."""
    st.set_page_config(
        page_title="Price Pulse",
        page_icon="💰",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    st.title("💰 Price Pulse")
    st.markdown("Real-time cryptocurrency price tracking and alerts.")

    st_autorefresh = st.empty()
    st_autorefresh.markdown(
        f"""<meta http-equiv="refresh" content="{REFRESH_INTERVAL}">""",
        unsafe_allow_html=True,
    )

    with st.sidebar:
        st.header("Settings")
        currency = st.selectbox("Currency", CURRENCY_OPTIONS, index=0)
        st.info(f"Auto-refresh every {REFRESH_INTERVAL}s")

    db = get_db()
    coins = fetch_top_coins(currency=currency)

    if not coins:
        st.warning("No live data available. Check your connection or CoinGecko status.")
        return

    # Persist snapshot
    try:
        db.save_coin_prices(coins)
    except Exception as exc:
        logger.exception("Failed to persist snapshot")
        st.error(f"Database error: {exc}")

    # Also fetch and persist history for top coins (7d)
    for coin in coins:
        try:
            points = CoinGeckoClient(currency=currency).coin_history(coin.id, days=7)
            db.save_price_history(points)
        except CoinGeckoError:
            logger.exception("History fetch failed for %s", coin.id)

    st.header("Top 10 Cryptocurrencies")
    _render_price_cards(coins, currency)

    st.divider()
    st.header("Price History")
    selected = st.selectbox("Select coin", [c.id for c in coins], key="history_coin")
    days_label = st.segmented_control("Range", list(HISTORY_DAYS_OPTIONS.keys()), default="7d")
    if selected and days_label:
        _render_history_chart(selected, currency, days_label)

    st.divider()
    _render_alerts(db, coins)

    st.divider()
    _render_comparison(currency)

    st.caption(f"Last updated: {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')} UTC")


if __name__ == "__main__":
    main()

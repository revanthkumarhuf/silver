import os
import requests
import yfinance as yf
import pandas as pd
import numpy as np
from datetime import datetime, timezone

BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

def send_telegram(message: str):
    if not BOT_TOKEN or not CHAT_ID:
        print("Error: TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID missing.")
        return
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {"chat_id": CHAT_ID, "text": message, "parse_mode": "HTML"}
    r = requests.post(url, data=payload, timeout=20)
    print("Telegram status:", r.status_code, r.text)

def get_lunar_info():
    # Reference New Moon: Dec 9, 2026 (synodic cycle = 29.53059 days)
    ref = datetime(2026, 12, 9, tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    days_since = (now - ref).total_seconds() / 86400.0
    cycle = days_since % 29.53059

    near_new = (cycle <= 3.0 or cycle >= 26.5)
    near_full = (11.8 <= cycle <= 17.8)

    if near_new:
        phase = f"🌑 Amavasya Window (Day {cycle:.1f}/29.5)"
        tag = "🔥 HIGH-CONVICTION LUNAR WINDOW (±3 Days)"
    elif near_full:
        phase = f"🌕 Pournami Window (Day {cycle:.1f}/29.5)"
        tag = "🔥 HIGH-CONVICTION LUNAR WINDOW (±3 Days)"
    elif cycle < 14.76:
        phase = f"🌒 Waxing / Suklapaksham (Day {cycle:.1f}/29.5)"
        tag = "Normal Window"
    else:
        phase = f"🌘 Waning / Krishnapaksham (Day {cycle:.1f}/29.5)"
        tag = "Normal Window"

    return phase, tag

def calculate_indicators(df: pd.DataFrame):
    close = df["Close"].squeeze()
    high = df["High"].squeeze()
    low = df["Low"].squeeze()
    open_ = df["Open"].squeeze()

    ema50 = close.ewm(span=50, adjust=False).mean()
    ema200 = close.ewm(span=200, adjust=False).mean()

    # RSI (14)
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    rs = gain / loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))

    # ATR (14)
    tr1 = high - low
    tr2 = (high - close.shift()).abs()
    tr3 = (low - close.shift()).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    atr = tr.rolling(14).mean()

    # 20-Day Donchian High (excluding today's candle)
    high20 = high.rolling(20).max().shift(1)

    # Candle pattern on latest candle
    o1, h1, l1, c1 = float(open_.iloc[-1]), float(high.iloc[-1]), float(low.iloc[-1]), float(close.iloc[-1])
    o0, c0 = float(open_.iloc[-2]), float(close.iloc[-2])
    body1 = abs(c1 - o1)
    lower_wick = min(o1, c1) - l1
    upper_wick = h1 - max(o1, c1)

    pattern = "None"
    if body1 > 0 and lower_wick >= 2 * body1 and upper_wick <= body1 * 0.6:
        pattern = "🔨 Hammer (Reversal Watch)"
    elif c0 < o0 and c1 > o1 and o1 <= c0 and c1 >= o0:
        pattern = "🟢 Bullish Engulfing"

    return {
        "price": c1,
        "ema50": float(ema50.iloc[-1]),
        "ema200": float(ema200.iloc[-1]),
        "rsi": float(rsi.iloc[-1]),
        "atr": float(atr.iloc[-1]),
        "high20": float(high20.iloc[-1]),
        "pattern": pattern,
    }

def main():
    # Need 1y data so EMA 200 is fully accurate
    si = yf.download("SI=F", period="1y", interval="1d", auto_adjust=True, progress=False)
    fx = yf.download("INR=X", period="5d", interval="1d", auto_adjust=True, progress=False)

    if si.empty or fx.empty:
        send_telegram("⚠️ Silver Alert: Failed to fetch market data from Yahoo Finance.")
        return

    ind = calculate_indicators(si)
    usd_inr = float(fx["Close"].squeeze().iloc[-1])

    price = ind["price"]
    e200 = ind["ema200"]
    rsi = ind["rsi"]
    atr = ind["atr"]
    h20 = ind["high20"]

    mcx_est = price * usd_inr * 32.1507
    trail_sl_usd = price - (2.5 * atr)
    trail_sl_mcx = trail_sl_usd * usd_inr * 32.1507

    # Master Hybrid (Combo A) Signal Logic
    if price > e200 and rsi < 40:
        signal = "🟢 BUY SIGNAL (Dip-Buy above EMA 200)"
    elif price > e200 and price > h20:
        signal = "🟢 BUY SIGNAL (20-Day High Breakout)"
    elif price > e200:
        signal = "🟡 HOLD / WATCH (Bullish Trend, waiting for Dip or Breakout)"
    else:
        signal = "🔴 STAY IN CASH / WAIT (Below EMA 200 — Bearish Zone)"

    lunar_phase, lunar_tag = get_lunar_info()
    utc_time = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    msg = (
        f"<b>⚪ MASTER HYBRID Silver Alert</b>\n"
        f"🕒 {utc_time}\n\n"
        f"<b>COMEX Silver (SI=F):</b> ${price:.2f}/oz\n"
        f"<b>USD/INR:</b> ₹{usd_inr:.2f}\n"
        f"<b>Est. MCX Silver:</b> ~₹{mcx_est:,.0f}/kg\n\n"
        f"<b>Signal:</b> {signal}\n"
        f"<b>2.5x ATR Trailing SL:</b> ${trail_sl_usd:.2f}/oz (~₹{trail_sl_mcx:,.0f}/kg)\n"
        f"<b>Pattern:</b> {ind['pattern']}\n\n"
        f"<b>Key Levels:</b>\n"
        f"• EMA 200 (Main Trend): ${e200:.2f}\n"
        f"• 20-Day High (Breakout): ${h20:.2f}\n"
        f"• RSI (14): {rsi:.1f} (Buy Dip &lt; 40)\n"
        f"• ATR (14): ${atr:.2f}\n\n"
        f"<b>Lunar Cycle:</b> {lunar_phase}\n"
        f"<b>Conviction:</b> {lunar_tag}"
    )
    send_telegram(msg)

if __name__ == "__main__":
    main()

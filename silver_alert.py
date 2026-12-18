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

def get_lunar_phase_info():
    # Reference New Moon: Dec 9, 2026 (approximate synodic cycle = 29.53059 days)
    ref = datetime(2026, 12, 9, tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    days_since = (now - ref).total_seconds() / 86400.0
    cycle = days_since % 29.53059

    if cycle <= 1.5 or cycle >= 28.0:
        return "🌑 New Moon (అమావాస్య) — High volatility window"
    elif 13.0 <= cycle <= 16.5:
        return "🌕 Full Moon (పౌర్ణమి) — Key reversal / volatility watch"
    elif cycle < 13.0:
        return f"🌒 Waxing Phase (Day {cycle:.1f}/29.5)"
    else:
        return f"🌘 Waning Phase (Day {cycle:.1f}/29.5)"

def calculate_indicators(df: pd.DataFrame):
    close = df["Close"].squeeze()
    high = df["High"].squeeze()
    low = df["Low"].squeeze()
    open_ = df["Open"].squeeze()

    ema9 = close.ewm(span=9, adjust=False).mean()
    ema21 = close.ewm(span=21, adjust=False).mean()
    ema50 = close.ewm(span=50, adjust=False).mean()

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

    # ADX (14)
    up_move = high.diff()
    down_move = -low.diff()
    plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
    minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)
    plus_di = 100 * (pd.Series(plus_dm, index=df.index).rolling(14).mean() / atr.replace(0, np.nan))
    minus_di = 100 * (pd.Series(minus_dm, index=df.index).rolling(14).mean() / atr.replace(0, np.nan))
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    adx = dx.rolling(14).mean()

    # Candle Pattern check on latest completed candle
    o1, h1, l1, c1 = float(open_.iloc[-1]), float(high.iloc[-1]), float(low.iloc[-1]), float(close.iloc[-1])
    o0, c0 = float(open_.iloc[-2]), float(close.iloc[-2])
    body1 = abs(c1 - o1)
    lower_wick = min(o1, c1) - l1
    upper_wick = h1 - max(o1, c1)

    pattern = "None"
    if body1 > 0 and lower_wick >= 2 * body1 and upper_wick <= body1 * 0.6:
        pattern = "🔨 Hammer (Bullish reversal watch)"
    elif c0 < o0 and c1 > o1 and o1 <= c0 and c1 >= o0:
        pattern = "🟢 Bullish Engulfing"

    return {
        "price": c1,
        "ema9": float(ema9.iloc[-1]),
        "ema21": float(ema21.iloc[-1]),
        "ema50": float(ema50.iloc[-1]),
        "rsi": float(rsi.iloc[-1]),
        "adx": float(adx.iloc[-1]),
        "atr": float(atr.iloc[-1]),
        "pattern": pattern,
    }

def main():
    si = yf.download("SI=F", period="6mo", interval="1d", progress=False)
    fx = yf.download("INR=X", period="5d", interval="1d", progress=False)

    if si.empty or fx.empty:
        send_telegram("⚠️ Silver Alert: Failed to fetch market data from Yahoo Finance.")
        return

    ind = calculate_indicators(si)
    usd_inr = float(fx["Close"].squeeze().iloc[-1])

    # COMEX USD/oz -> Estimated MCX INR/kg (1 kg = 32.1507 troy oz)
    mcx_est = ind["price"] * usd_inr * 32.1507

    if ind["ema9"] > ind["ema21"] > ind["ema50"] and ind["rsi"] < 70:
        signal = "🟢 BUY BIAS (Bullish Alignment)"
    elif ind["ema9"] < ind["ema21"] < ind["ema50"] and ind["rsi"] > 30:
        signal = "🔴 SELL BIAS (Bearish Alignment)"
    else:
        signal = "🟡 HOLD / WAIT (Mixed Signals)"

    lunar = get_lunar_phase_info()
    ist_time = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    msg = (
        f"<b>⚪ PRO 12-Hour Silver Alert</b>\n"
        f"🕒 {ist_time}\n\n"
        f"<b>COMEX Silver (SI=F):</b> ${ind['price']:.2f}/oz\n"
        f"<b>USD/INR:</b> ₹{usd_inr:.2f}\n"
        f"<b>Est. MCX Silver:</b> ~₹{mcx_est:,.0f}/kg\n\n"
        f"<b>Signal:</b> {signal}\n"
        f"<b>Pattern:</b> {ind['pattern']}\n\n"
        f"<b>Indicators:</b>\n"
        f"• EMA 9 / 21 / 50: {ind['ema9']:.2f} / {ind['ema21']:.2f} / {ind['ema50']:.2f}\n"
        f"• RSI (14): {ind['rsi']:.1f}\n"
        f"• ADX (14): {ind['adx']:.1f}\n"
        f"• ATR (14): ${ind['atr']:.2f}\n\n"
        f"<b>Lunar Cycle:</b> {lunar}"
    )
    send_telegram(msg)

if __name__ == "__main__":
    main()

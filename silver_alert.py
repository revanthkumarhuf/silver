name: 4-Hour Silver Alert

on:
  schedule:
    # 9:00 AM, 1:00 PM, 5:00 PM, 9:00 PM IST
    - cron: '30 3,7,11,15 * * *'
    # 11:50 PM IST (Final close watch)
    - cron: '20 18 * * *'
  workflow_dispatch: # Allows manual test run anytime

jobs:
  send-alert:
    runs-on: ubuntu-latest
    steps:
      - name: Checkout code
        uses: actions/checkout@v4

      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: '3.11'

      - name: Install dependencies
        run: pip install yfinance pandas requests

      - name: Run Silver Alert
        env:
          TELEGRAM_BOT_TOKEN: ${{ secrets.TELEGRAM_BOT_TOKEN }}
          TELEGRAM_CHAT_ID: ${{ secrets.TELEGRAM_CHAT_ID }}
        run: python silver_alert.py

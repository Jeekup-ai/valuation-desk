# Valuation Desk

A multi-method stock valuation web app. Type a ticker, get an auto-selected
fair value with five methods, a sensitivity grid, and live data.

- Auto-selects valuation method by sector (override any time)
- FCF vs Net Income toggle
- Bull / Base / Bear scenarios
- Optional dynamic WACC from the capital structure
- Works with a free Financial Modeling Prep API key, or falls back to free Yahoo Finance data

**Not investment advice.** Free data can lag; verify against filings. Intrinsic
models structurally under-price hyper-growth narrative stocks.

## Run locally
```
pip install -r requirements.txt
streamlit run app.py
```

## Deploy free
Push these three files (`app.py`, `requirements.txt`, `README.md`) to a public
GitHub repo, then deploy at https://share.streamlit.io pointing to `app.py`.

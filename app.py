"""
Multi-Method Stock Valuation — Streamlit app
Auto-selects valuation method by sector · FCF/NI toggle · dynamic WACC · Bull/Base/Bear
Not investment advice.
"""
import streamlit as st
import pandas as pd
import requests
import yfinance as yf
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap

# ---------------- page + theme ----------------
st.set_page_config(page_title="Valuation Desk", page_icon="▦", layout="wide")

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=IBM+Plex+Sans:wght@400;500;600;700&display=swap');
html, body, [class*="css"] { font-family: 'IBM Plex Sans', sans-serif; }
.block-container { padding-top: 2.2rem; max-width: 1180px; }
h1, h2, h3 { font-weight: 700; letter-spacing: -0.01em; }
.mono { font-family: 'IBM Plex Mono', monospace; }
.eyebrow { font-family:'IBM Plex Mono',monospace; font-size:0.72rem; letter-spacing:0.18em;
           text-transform:uppercase; color:#8A8F98; margin-bottom:0.1rem; }
.verdict-card { border:1px solid #E4E4E7; border-radius:14px; padding:1.3rem 1.5rem; }
.verdict-tag { display:inline-block; font-family:'IBM Plex Mono',monospace; font-weight:600;
               font-size:0.78rem; letter-spacing:0.08em; padding:0.2rem 0.6rem; border-radius:6px; }
.under { background:#E7F6EF; color:#117A50; }
.over  { background:#FBEAE5; color:#B23B17; }
.fair  { background:#EEF1F5; color:#414853; }
.bignum { font-family:'IBM Plex Mono',monospace; font-size:2.6rem; font-weight:600;
          letter-spacing:-0.02em; line-height:1.1; }
.sub { color:#8A8F98; font-size:0.85rem; }
.metric-row { display:flex; justify-content:space-between; padding:0.35rem 0;
              border-bottom:1px solid #F0F0F2; font-size:0.9rem; }
.metric-row .k { color:#6B7280; } .metric-row .v { font-family:'IBM Plex Mono',monospace; }
hr { border:none; border-top:1px solid #ECECEE; margin:1.4rem 0; }
[data-testid="stSidebar"] { border-right:1px solid #ECECEE; }
.caption { color:#9499A1; font-size:0.78rem; line-height:1.5; }
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

# ---------------- data layer ----------------
FMP_BASE = "https://financialmodelingprep.com/api/v3/"

def _fmp(endpoint, key, retries=3):
    url = FMP_BASE + endpoint + ("&" if "?" in endpoint else "?") + "apikey=" + key
    import time
    for i in range(retries):
        try:
            r = requests.get(url, timeout=20)
            if r.status_code == 200:
                return r.json()
            if r.status_code == 429:
                time.sleep((2**i) * 0.4)
            else:
                break
        except Exception:
            time.sleep((2**i) * 0.4)
    return None

@st.cache_data(ttl=3600, show_spinner=False)
def fetch(ticker, key):
    ticker = ticker.strip().upper()
    d = _fetch_fmp(ticker, key) if key.strip() else None
    if d is None:
        d = _fetch_yf(ticker)
    if not d.get("price"):
        d["price"] = _price(ticker) or 0
    d["fcf"] = d["op_cash_flow"] + d["capex"]
    return d

def _fetch_fmp(ticker, key):
    p = _fmp(f"profile/{ticker}", key)
    i = _fmp(f"income-statement/{ticker}?limit=1", key)
    b = _fmp(f"balance-sheet-statement/{ticker}?limit=1", key)
    c = _fmp(f"cash-flow-statement/{ticker}?limit=1", key)
    e = _fmp(f"analyst-estimates/{ticker}?limit=1", key)
    if not (p and i and b and c):
        return None
    P, I, B, C = p[0], i[0], b[0], c[0]
    E = e[0] if e else {}
    debt = B.get("totalDebt") or ((B.get("shortTermDebt") or 0) + (B.get("longTermDebt") or 0))
    cash = B.get("cashAndShortTermInvestments")
    if cash is None: cash = B.get("cashAndCashEquivalents") or 0
    return {"name": P.get("companyName", ticker), "sector": P.get("sector", "n/a"),
            "beta": P.get("beta") or 1.0,
            "net_income": (I.get("netIncome") or 0)/1e6, "revenue": (I.get("revenue") or 0)/1e6,
            "debt": debt/1e6, "cash": cash/1e6,
            "equity": (B.get("totalStockholdersEquity") or 0)/1e6,
            "assets": (B.get("totalAssets") or 0)/1e6,
            "shares": (I.get("weightedAverageShsOutDil") or I.get("weightedAverageShsOut") or 0)/1e6,
            "fwd_eps": E.get("estimatedEpsAvg") or 0,
            "op_cash_flow": (C.get("operatingCashFlow") or 0)/1e6,
            "capex": (C.get("capitalExpenditure") or 0)/1e6,
            "price": None, "source": "FMP"}

def _fetch_yf(ticker):
    t = yf.Ticker(ticker); info = t.info
    fin = _safe(lambda: t.financials); bs = _safe(lambda: t.balance_sheet); cf = _safe(lambda: t.cashflow)
    def grab(df, *names):
        if df is None: return 0
        for n in names:
            if n in df.index:
                v = df.loc[n].dropna()
                if len(v): return float(v.iloc[0])
        return 0
    return {"name": info.get("longName", ticker), "sector": info.get("sector", "n/a"),
            "beta": info.get("beta") or 1.0,
            "net_income": grab(fin,"Net Income","Net Income Common Stockholders")/1e6,
            "revenue": grab(fin,"Total Revenue")/1e6,
            "debt": (info.get("totalDebt") or 0)/1e6, "cash": (info.get("totalCash") or 0)/1e6,
            "equity": grab(bs,"Stockholders Equity","Total Stockholder Equity")/1e6,
            "assets": grab(bs,"Total Assets")/1e6,
            "shares": (info.get("sharesOutstanding") or 0)/1e6,
            "fwd_eps": info.get("forwardEps") or 0,
            "op_cash_flow": grab(cf,"Operating Cash Flow","Total Cash From Operating Activities")/1e6,
            "capex": grab(cf,"Capital Expenditure","Capital Expenditures")/1e6,
            "price": info.get("currentPrice") or info.get("regularMarketPrice"), "source": "yfinance"}

def _safe(fn):
    try: return fn()
    except Exception: return None

def _price(ticker):
    try:
        h = yf.Ticker(ticker).history(period="1d")
        if len(h): return float(h["Close"].iloc[-1])
    except Exception: pass
    return None

# ---------------- valuation engine ----------------
SCEN = {"Base": (1.0, 0.0), "Bull": (1.3, -0.01), "Bear": (0.6, 0.02)}

def project(base, g0, fade, gterm, disc, base_year, years):
    rows, cf = [], None
    for yr in range(1, years+1):
        g = max(g0 - fade*(yr-1), gterm)
        cf = base*(1+g) if yr == 1 else cf*(1+g)
        f = 1/(1+disc)**yr
        rows.append({"Year": base_year+yr, "Growth": g, "CashFlow": cf, "Discount": f, "PV": cf*f})
    return pd.DataFrame(rows)

def auto_pick(sector, net_income):
    s = (sector or "").strip()
    if s in ("Financial Services","Financial"): return "4"
    if s in ("Energy","Basic Materials","Materials","Real Estate"): return "3"
    if net_income <= 0: return "5"
    if s in ("Technology","Communication Services","Consumer Cyclical"): return "2"
    return "1"

def valuate(d, p):
    g_mult, disc_adj = SCEN[p["scenario"]]
    ke = 0.043 + d["beta"]*p["erp"]
    v = d["equity"] + d["debt"]
    wacc = ke if v <= 0 else (d["equity"]/v)*ke + (d["debt"]/v)*p["cod"]*(1-p["tax"])
    eff_disc = wacc if p["use_wacc"] else p["discount"] + disc_adj
    eff_growth = p["init_growth"] * g_mult
    base = d["fcf"] if p["measure"] == "FCF" else d["net_income"]

    proj = project(base, eff_growth, p["fade"], p["term_growth"], eff_disc, p["base_year"], p["years"])
    sum_pv = proj["PV"].sum(); last_cf = proj["CashFlow"].iloc[-1]
    tv_pv = (last_cf*(1+p["term_growth"])/(eff_disc-p["term_growth"]))/(1+eff_disc)**p["years"]

    sh = d["shares"] or 1; cash=d["cash"]; debt=d["debt"]; ni=d["net_income"]; rev=d["revenue"]; eq=d["equity"]
    m1 = (sum_pv+tv_pv+cash-debt)/sh
    m2 = ((sum_pv+tv_pv+cash-debt)/sh + (rev*p["rev_mult"]+cash-debt)/sh)/2
    m3 = eq/sh
    m4 = (eq*p["just_pb"])/sh
    m5 = ((ni*p["sector_pe"])/sh + (rev*p["rev_mult"]+cash-debt)/sh)/2
    methods = {"1 · Earnings/FCF DCF": m1, "2 · High-Growth": m2,
               "3 · Asset/NAV ·rough": m3, "4 · Financials P/B": m4, "5 · Comparables ·rough": m5}
    chosen = auto_pick(d["sector"], ni) if p["override"] == "AUTO" else p["override"]
    fair = list(methods.values())[int(chosen)-1]
    return {"methods": methods, "chosen": chosen, "fair": fair, "wacc": wacc,
            "eff_disc": eff_disc, "eff_growth": eff_growth, "base": base,
            "roe": (ni/eq if eq else float("nan")), "proj": proj}

def sensitivity(d, p, eff_growth, eff_disc):
    cash=d["cash"]; debt=d["debt"]; sh=d["shares"] or 1
    base = d["fcf"] if p["measure"]=="FCF" else d["net_income"]
    gs = [eff_growth-0.03, eff_growth-0.015, eff_growth, eff_growth+0.015, eff_growth+0.03]
    ds = [eff_disc-0.02, eff_disc-0.01, eff_disc, eff_disc+0.01, eff_disc+0.02]
    def m1(g, disc):
        pr = project(base, g, p["fade"], p["term_growth"], disc, p["base_year"], p["years"])
        spv = pr["PV"].sum(); lcf = pr["CashFlow"].iloc[-1]
        tv = (lcf*(1+p["term_growth"])/(disc-p["term_growth"]))/(1+disc)**p["years"]
        return (spv+tv+cash-debt)/sh
    return pd.DataFrame([[m1(g,disc) for disc in ds] for g in gs],
                        index=[f"{g:.1%}" for g in gs], columns=[f"{disc:.1%}" for disc in ds])

# ---------------- sidebar (inputs) ----------------
with st.sidebar:
    st.markdown("<div class='eyebrow'>Inputs</div>", unsafe_allow_html=True)
    st.markdown("### Valuation Desk")
    ticker = st.text_input("Ticker", "TSLA").upper()
    api_key = st.text_input("FMP API key (optional)", "", type="password",
                            help="Leave blank to use free Yahoo Finance data.")
    st.markdown("<hr>", unsafe_allow_html=True)
    measure  = st.radio("Cash measure", ["FCF","NI"], horizontal=True,
                        help="Free cash flow vs net income.")
    scenario = st.radio("Scenario", ["Base","Bull","Bear"], horizontal=True)
    override = st.selectbox("Method", ["AUTO","1","2","3","4","5"],
                            help="AUTO selects by sector; or force a method 1–5.")
    use_wacc = st.toggle("Use computed WACC", value=False,
                         help="Overrides the discount rate with a WACC from the capital structure.")
    with st.expander("Assumptions"):
        init_growth = st.slider("Initial growth", 0.0, 0.40, 0.09, 0.005)
        fade        = st.slider("Growth fade / yr", 0.0, 0.02, 0.004, 0.001)
        term_growth = st.slider("Terminal growth", 0.0, 0.06, 0.03, 0.005)
        discount    = st.slider("Discount rate", 0.04, 0.20, 0.09, 0.005)
        exit_pe     = st.slider("Exit P/E", 5, 40, 18, 1)
        rev_mult    = st.slider("Revenue multiple", 0.5, 15.0, 2.5, 0.5)
        just_pb     = st.slider("Justified P/B", 0.5, 6.0, 2.0, 0.5)
        sector_pe   = st.slider("Sector avg P/E", 5, 50, 20, 1)
        years       = st.slider("Projection years", 5, 30, 20, 1)
        base_year   = st.number_input("Base year", 2024, 2030, 2026)
    with st.expander("WACC inputs"):
        erp = st.slider("Equity risk premium", 0.02, 0.10, 0.05, 0.005)
        cod = st.slider("Pre-tax cost of debt", 0.0, 0.12, 0.05, 0.005)
        tax = st.slider("Tax rate", 0.0, 0.40, 0.21, 0.01)

params = dict(measure=measure, scenario=scenario, override=override, use_wacc=use_wacc,
              init_growth=init_growth, fade=fade, term_growth=term_growth, discount=discount,
              exit_pe=exit_pe, rev_mult=rev_mult, just_pb=just_pb, sector_pe=sector_pe,
              years=years, base_year=base_year, erp=erp, cod=cod, tax=tax)

# ---------------- main (output) ----------------
try:
    d = fetch(ticker, api_key)
    r = valuate(d, params)
    price = d["price"]; fair = r["fair"]
    premium = (price/fair - 1) if fair else float("nan")
    verdict = ("UNDERVALUED" if price < fair*0.9 else
               "OVERVALUED"  if price > fair*1.1 else "FAIRLY VALUED")
    vclass = {"UNDERVALUED":"under","OVERVALUED":"over","FAIRLY VALUED":"fair"}[verdict]
    chosen_name = list(r["methods"].keys())[int(r["chosen"])-1]

    st.markdown(f"<div class='eyebrow'>{d['source']} · {d['sector']}</div>", unsafe_allow_html=True)
    st.markdown(f"## {d['name']} · {ticker}")

    c1, c2 = st.columns([1.05, 1])
    with c1:
        st.markdown(f"""
        <div class='verdict-card'>
          <div class='eyebrow'>Fair value · {chosen_name}</div>
          <div class='bignum'>${fair:,.2f}</div>
          <div class='sub'>Live price ${price:,.2f} &nbsp;·&nbsp;
            <span class='mono'>{premium:+.1%}</span></div>
          <div style='margin-top:0.8rem'><span class='verdict-tag {vclass}'>{verdict}</span></div>
        </div>""", unsafe_allow_html=True)
    with c2:
        rows = [("Method", "auto" if override=="AUTO" else "forced"),
                ("Base measure", f"{params['measure']}  {r['base']:,.0f}"),
                ("Eff. growth", f"{r['eff_growth']:.2%}"),
                ("Eff. discount", f"{r['eff_disc']:.2%}"),
                ("WACC (computed)", f"{r['wacc']:.2%}"),
                ("Implied ROE", f"{r['roe']:.1%}")]
        html = "".join(f"<div class='metric-row'><span class='k'>{k}</span>"
                       f"<span class='v'>{v}</span></div>" for k,v in rows)
        st.markdown(html, unsafe_allow_html=True)

    st.markdown("<hr>", unsafe_allow_html=True)

    cL, cR = st.columns([1.1, 1])
    with cL:
        st.markdown("<div class='eyebrow'>Five methods vs price</div>", unsafe_allow_html=True)
        fig, ax = plt.subplots(figsize=(6.2, 3.8))
        names = list(r["methods"].keys()); vals = list(r["methods"].values())
        ci = int(r["chosen"])-1
        colors = ["#C7CCD4" if i!=ci else "#117A50" for i in range(5)]
        ax.barh(range(5), vals, color=colors)
        ax.set_yticks(range(5)); ax.set_yticklabels([n.split(" · ")[0] for n in names], fontsize=9)
        ax.axvline(price, color="#B23B17", linestyle="--", linewidth=1.3)
        ax.text(price, 4.6, f" price {price:,.0f}", color="#B23B17", fontsize=8, va="bottom")
        for i,v in enumerate(vals):
            ax.text(v, i, f" {v:,.0f}", va="center", fontsize=8.5, color="#3A3F47")
        ax.invert_yaxis(); ax.spines[["top","right"]].set_visible(False)
        ax.set_xlabel("Value / share", fontsize=8.5)
        plt.tight_layout(); st.pyplot(fig)
        st.markdown("<div class='caption'>Green = selected for this sector. "
                    "Methods 3 & 5 are rough — directional only.</div>", unsafe_allow_html=True)
    with cR:
        st.markdown("<div class='eyebrow'>Sensitivity · Method 1 · growth × discount</div>",
                    unsafe_allow_html=True)
        sens = sensitivity(d, params, r["eff_growth"], r["eff_disc"])
        green = LinearSegmentedColormap.from_list("g", ["#FBEAE5","#FFFFFF","#E7F6EF"])
        sty = (sens.style.background_gradient(cmap=green, axis=None)
               .format("{:,.0f}").set_caption(""))
        sty = sty.set_table_styles([{"selector":"th","props":[("font-family","IBM Plex Mono"),
                                                              ("font-size","11px")]}])
        st.dataframe(sty, use_container_width=True)
        st.markdown(f"<div class='caption'>Rows = growth, cols = discount rate. "
                    f"Live price ${price:,.0f} for reference.</div>", unsafe_allow_html=True)

    with st.expander("Underlying data pulled"):
        show = {k: d[k] for k in ["net_income","fcf","op_cash_flow","capex","revenue",
                                  "debt","cash","equity","assets","shares","beta","fwd_eps"]}
        st.dataframe(pd.DataFrame([show]).T.rename(columns={0:"$ millions / value"}).style
                     .format("{:,.2f}"), use_container_width=True)

    st.markdown("<hr>", unsafe_allow_html=True)
    st.markdown("<div class='caption'>Free data (FMP free tier / Yahoo) can lag a quarter or "
                "be sparse for non-US tickers — verify against filings. Sector labels are coarse; "
                "override when the auto-pick misfits. An intrinsic model structurally under-prices "
                "hyper-growth narrative stocks. <b>Not investment advice.</b></div>",
                unsafe_allow_html=True)

except Exception as e:
    st.error(f"Could not value **{ticker}**. Check the symbol, or try again — free data sources "
             f"occasionally time out.\n\nDetail: {e}")

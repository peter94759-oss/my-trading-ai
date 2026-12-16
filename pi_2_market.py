import os
import requests
import pandas as pd
import yfinance as yf
from datetime import datetime, timezone, timedelta

def get_market_data():
    tw_now = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M")
    tickers = {"NASDAQ": "^IXIC", "SOX": "^SOX", "VIX": "^VIX", "US10Y": "^TNX", "TAIEX": "^TWII", "TWD": "TWD=X", "DXY": "DX-Y.NYB"}
    quotes = {}
    for k, sym in tickers.items():
        try:
            df = yf.download(sym, period="6mo", interval="1d", progress=False)
            c = df['Close'].squeeze()
            quotes[k] = {
                "price": round(float(c.iloc[-1]), 3),
                "chg_pct": round(float((c.iloc[-1] - c.iloc[-2]) / c.iloc[-2] * 100), 2),
                "ma20": round(float(c.rolling(20).mean().iloc[-1]), 2),
                "ma60": round(float(c.rolling(60).mean().iloc[-1]), 2)
            }
        except Exception:
            quotes[k] = {"price": "N/A", "chg_pct": 0, "ma20": "N/A", "ma60": "N/A"}

    hdr_browser = {"User-Agent": "Mozilla/5.0"}

    # 1. 證交所三大法人現貨買賣超
    spot = {"外資": "N/A", "投信": "N/A", "自營商": "N/A", "合計": "N/A"}
    try:
        twse_url = "https://" + "https://twse.com.tw/rwd/zh/fund/BFI82U?response=json"
        res = requests.get(twse_url, headers=hdr_browser, timeout=12).json()
        for r in res.get("data", []):
            nm, val = str(r[0]), f"{round(float(str(r[3]).replace(',', '')) / 1e8, 2):+.2f} 億"
            if "外資及陸資(不含" in nm: spot["外資"] = val
            elif "投信" in nm: spot["投信"] = val
            elif "自營商(自行" in nm: spot["自營商"] = val
            elif "合計" in nm: spot["合計"] = val
    except Exception:
        pass

    # 2. 三大法人台指期未平倉（FinMind 優先，期交所 OpenAPI 備援）
    token = os.environ.get("FINMIND_API_KEY", "").strip()
    fm_headers = {"Authorization": f"Bearer {token}"} if token else {}
    fm_url = "https://" + "https://finmindtrade.com"
    start_d = (datetime.now() - timedelta(days=10)).strftime("%Y-%m-%d")

    fut = {"外資": "N/A", "投信": "N/A", "自營商": "N/A", "合計": "N/A"}
    try:
        df_f = pd.DataFrame(requests.get(fm_url, headers=fm_headers, params={"dataset": "TaiwanFuturesInstitutionalInvestors", "data_id": "TX", "start_date": start_d}, timeout=12).json().get("data", []))
        if not df_f.empty:
            sub = df_f[df_f["date"] == df_f["date"].max()]
            tot = 0
            for _, r in sub.iterrows():
                net = int(r["long_open_interest_balance_volume"]) - int(r["short_open_interest_balance_volume"])
                tot += net
                nm = str(r.get("name", ""))
                if "外資" in nm: fut["外資"] = f"{net:+,} 口"
                elif "投信" in nm: fut["投信"] = f"{net:+,} 口"
                elif "自營" in nm: fut["自營商"] = f"{net:+,} 口"
            fut["合計"] = f"{tot:+,} 口"
    except Exception:
        pass

    taifex_v1 = "https://" + "https://taifex.com.tw/v1/"
    if fut["外資"] == "N/A":
        try:
            for r in requests.get(taifex_v1 + "MarketDataOfMajorInstitutionalTradersDetailsOfFuturesContractsBytheDate", headers=hdr_browser, timeout=12).json():
                if "臺股期貨" in r.get("ContractCode", ""):
                    item, net_v = r.get("Item", ""), r.get("NetOpenInterestVolume", "0")
                    if "外資" in item: fut["外資"] = f"{net_v} 口"
                    elif "投信" in item: fut["投信"] = f"{net_v} 口"
                    elif "自營" in item: fut["自營商"] = f"{net_v} 口"
        except Exception:
            pass

    # 3. 小台與微台散戶指標
    retail = {"小台散戶指標": "N/A", "微台散戶指標": "N/A"}
    for code, lbl in [("MTX", "小台散戶指標"), ("TMF", "微台散戶指標")]:
        try:
            df_m = pd.DataFrame(requests.get(fm_url, headers=fm_headers, params={"dataset": "TaiwanFuturesInstitutionalInvestors", "data_id": code, "start_date": start_d}, timeout=10).json().get("data", []))
            df_oi = pd.DataFrame(requests.get(fm_url, headers=fm_headers, params={"dataset": "TaiwanFuturesDaily", "data_id": code, "start_date": start_d}, timeout=10).json().get("data", []))
            if not df_m.empty and not df_oi.empty:
                ld = df_m["date"].max()
                inet = df_m[df_m["date"] == ld]["long_open_interest_balance_volume"].sum() - df_m[df_m["date"] == ld]["short_open_interest_balance_volume"].sum()
                toi = df_oi[df_oi["date"] == ld]["open_interest"].max()
                if toi > 0: retail[lbl] = f"{(-inet / toi) * 100:+.2f}%"
        except Exception:
            pass

    # 4. 大額交易人（前五大 / 前十大）
    big = {"前五大": "N/A", "前十大": "N/A"}
    try:
        for r in requests.get(taifex_v1 + "MarketDataOfLargeTradersFuturesContractsBytheDate", headers=hdr_browser, timeout=12).json():
            if "臺股期貨" in r.get("ContractCode", "") and "所有" in r.get("ContractMonth", ""):
                t5 = int(r.get("Top5SpecificInstitutionalBuyOpenInterest", 0)) - int(r.get("Top5SpecificInstitutionalSellOpenInterest", 0))
                t10 = int(r.get("Top10SpecificInstitutionalBuyOpenInterest", 0)) - int(r.get("Top10SpecificInstitutionalSellOpenInterest", 0))
                big = {"前五大": f"{t5:+,} 口", "前十大": f"{t10:+,} 口"}
                break
    except Exception:
        pass

    # 5. 選擇權 P/C Ratio 與未平倉序列
    pc_ratio, opt_seq = "N/A", []
    try:
        res_o = requests.get(taifex_v1 + "PutCallRatio", headers=hdr_browser, timeout=12).json()
        if res_o: pc_ratio = f"{res_o[-1].get('PutCallRatio', 'N/A')}%"
        df_opt = pd.DataFrame(requests.get(taifex_v1 + "DailyMarketReportOpt", headers=hdr_browser, timeout=15).json())
        if not df_opt.empty and "Contract" in df_opt.columns:
            txo = df_opt[df_opt["Contract"].str.strip() == "TXO"].copy()
            if not txo.empty:
                txo = txo[txo["Date"] == txo["Date"].max()]
                txo = txo[txo["ContractMonth(Week)"] == sorted(txo["ContractMonth(Week)"].unique())[0]]
                txo["StrikePrice"] = pd.to_numeric(txo["StrikePrice"], errors="coerce")
                txo["OpenInterest"] = pd.to_numeric(txo["OpenInterest"], errors="coerce").fillna(0)
                calls = txo[txo["CallPut"].str.contains("買|Call", na=False)].groupby("StrikePrice")["OpenInterest"].sum()
                puts = txo[txo["CallPut"].str.contains("賣|Put", na=False)].groupby("StrikePrice")["OpenInterest"].sum()
                strikes = sorted(set(calls.index).union(set(puts.index)))
                if strikes:
                    mc, mp = calls.idxmax(), puts.idxmax()
                    near = sorted(sorted(strikes, key=lambda x: abs(x - (mc + mp)/2))[:15])
                    opt_seq = [{"strike": int(s), "call_oi": int(calls.get(s, 0)), "put_oi": int(puts.get(s, 0)), "is_max_call": bool(s == mc), "is_max_put": bool(s == mp)} for s in near]
    except Exception:
        pass

    return {
        "source": "Yahoo Finance / TWSE證交所 / TAIFEX期交所 / FinMind",
        "updated_at": f"{tw_now} (台灣時間)",
        "us_market": {k: quotes[k] for k in ["NASDAQ", "SOX", "VIX", "US10Y"]},
        "forex_rates": {k: quotes[k] for k in ["TWD", "DXY"]},
        "tw_market": {
            "index": quotes["TAIEX"],
            "spot_institutional": spot,
            "derivatives": {"futures_oi": fut, "large_traders": big, "retail_indicators": retail, "pc_ratio": pc_ratio, "option_oi_sequence": opt_seq}
        }
    }

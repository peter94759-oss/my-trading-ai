import os
import requests
import pandas as pd
import re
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

    hdr = {"User-Agent": "Mozilla/5.0"}

    # 1. 證交所三大法人現貨買賣超
    spot = {"外資": "N/A", "投信": "N/A", "自營商": "N/A", "合計": "N/A"}
    try:
        res = requests.get("https://twse.com.tw", headers=hdr, timeout=12).json()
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
    fm_url = "https://api.finmindtrade.com/api/v4/data"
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

    taifex_v1 = "https://openapi.taifex.com.tw/v1/"
    if fut["外資"] == "N/A":
        try:
            for r in requests.get(taifex_v1 + "MarketDataOfMajorInstitutionalTradersDetailsOfFuturesContractsBytheDate", headers=hdr, timeout=12).json():
                if "臺股期貨" in r.get("ContractCode", ""):
                    item, net_v = r.get("Item", ""), r.get("NetOpenInterestVolume", "0")
                    if "外資" in item: fut["外資"] = f"{net_v} 口"
                    elif "投信" in item: fut["投信"] = f"{net_v} 口"
                    elif "自營" in item: fut["自營商"] = f"{net_v} 口"
        except Exception:
            pass

    # 2b. 台指期每日行情：分開保留一般時段與盤後時段
    futures_sessions = {"一般": {}, "盤後": {}}
    try:
        res_fut = requests.get(
            taifex_v1 + "DailyMarketReportFut", headers=hdr, timeout=60
        )
        res_fut.raise_for_status()
        df_daily_fut = pd.DataFrame(res_fut.json())
        if not df_daily_fut.empty and {"Contract", "TradingSession"}.issubset(df_daily_fut.columns):
            tx = df_daily_fut[
                df_daily_fut["Contract"].astype(str).str.strip() == "TX"
            ].copy()
            if not tx.empty:
                if "ContractMonth(Week)" in tx.columns:
                    tx = tx[tx["ContractMonth(Week)"].astype(str).str.fullmatch(r"\d{6}")]
                for label in ["一般", "盤後"]:
                    st = tx["TradingSession"].astype(str).str.strip()
                    pattern = r"盤後|after.?hours|after.?market" if label == "盤後" else r"一般|日盤|regular|day"
                    part = tx[st.str.contains(pattern, case=False, na=False)]
                    if not part.empty:
                        sort_col = "ContractMonth(Week)" if "ContractMonth(Week)" in part.columns else "Date"
                        row = part.sort_values(sort_col).iloc[0]
                        futures_sessions[label] = {
                            k: row.get(k) for k in [
                                "Date", "ContractMonth(Week)", "TradingSession",
                                "Open", "High", "Low", "Last", "Close",
                                "SettlementPrice", "Volume", "OpenInterest"
                            ] if k in row.index
                        }
    except Exception as e:
        futures_sessions["error"] = f"{type(e).__name__}: {e}"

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
        for r in requests.get(taifex_v1 + "OpenInterestOfLargeTradersFutures", headers=hdr, timeout=12).json():
            if "臺股期貨" in r.get("ContractCode", "") and "所有" in r.get("ContractMonth", ""):
                t5 = int(r.get("Top5SpecificInstitutionalBuyOpenInterest", 0)) - int(r.get("Top5SpecificInstitutionalSellOpenInterest", 0))
                t10 = int(r.get("Top10SpecificInstitutionalBuyOpenInterest", 0)) - int(r.get("Top10SpecificInstitutionalSellOpenInterest", 0))
                big = {"前五大": f"{t5:+,} 口", "前十大": f"{t10:+,} 口"}
                break
    except Exception:
        pass

    # 5. 選擇權 P/C Ratio 與未平倉序列（優先讀取盤後時段）
    pc_ratio, opt_seq = "N/A", []
    option_meta = {"date": "N/A", "session": "N/A", "expiry": "N/A"}
    try:
        res_o = requests.get(taifex_v1 + "PutCallRatio", headers=hdr, timeout=30)
        res_o.raise_for_status()
        ratio_rows = res_o.json()
        if isinstance(ratio_rows, list) and ratio_rows:
            latest_ratio = ratio_rows[-1]
            ratio_value = latest_ratio.get("PutCallRatio", latest_ratio.get("PutCallRatio%", "N/A"))
            pc_ratio = f"{ratio_value}%"

        res_opt = requests.get(taifex_v1 + "DailyMarketReportOpt", headers=hdr, timeout=60)
        res_opt.raise_for_status()
        df_opt = pd.DataFrame(res_opt.json())
        required = {"Contract", "Date", "ContractMonth(Week)", "StrikePrice",
                    "CallPut", "OpenInterest", "TradingSession"}
        if not df_opt.empty and required.issubset(df_opt.columns):
            all_txo = df_opt[df_opt["Contract"].astype(str).str.strip() == "TXO"].copy()
            if not all_txo.empty:
                all_txo["Date"] = all_txo["Date"].astype(str)
                latest_date = all_txo["Date"].max()
                all_txo = all_txo[all_txo["Date"] == latest_date]

                session_text = all_txo["TradingSession"].astype(str).str.strip()
                after_mask = session_text.str.contains(
                    r"盤後|after.?hours|after.?market", case=False, na=False
                )
                if after_mask.any():
                    txo = all_txo[after_mask].copy()
                    selected_session = "盤後"
                else:
                    day_mask = session_text.str.contains(
                        r"一般|日盤|regular|day", case=False, na=False
                    )
                    txo = all_txo[day_mask].copy() if day_mask.any() else all_txo.copy()
                    selected_session = "一般時段（無盤後資料，已回退）"

                if not txo.empty:
                    expiries = sorted(txo["ContractMonth(Week)"].dropna().astype(str).unique())
                    expiries = [x for x in expiries if re.fullmatch(r"\d{6}(?:W\d+)?", x)]
                    if expiries:
                        expiry = expiries[0]
                        txo = txo[txo["ContractMonth(Week)"].astype(str) == expiry].copy()
                        txo["StrikePrice"] = pd.to_numeric(txo["StrikePrice"], errors="coerce")
                        txo["OpenInterest"] = pd.to_numeric(
                            txo["OpenInterest"], errors="coerce"
                        ).fillna(0)
                        cp = txo["CallPut"].astype(str).str.strip()
                        calls = txo[cp.str.contains(r"買權|買|Call", case=False, na=False)].groupby(
                            "StrikePrice"
                        )["OpenInterest"].sum()
                        puts = txo[cp.str.contains(r"賣權|賣|Put", case=False, na=False)].groupby(
                            "StrikePrice"
                        )["OpenInterest"].sum()
                        calls, puts = calls[calls.index.notna()], puts[puts.index.notna()]
                        strikes = sorted(set(calls.index).union(set(puts.index)))
                        if strikes:
                            mc = calls.idxmax() if not calls.empty else strikes[0]
                            mp = puts.idxmax() if not puts.empty else strikes[-1]
                            near = sorted(sorted(strikes, key=lambda x: abs(x - (mc + mp) / 2))[:15])
                            opt_seq = [
                                {
                                    "strike": int(k),
                                    "call_oi": int(calls.get(k, 0)),
                                    "put_oi": int(puts.get(k, 0)),
                                    "is_max_call": bool(k == mc),
                                    "is_max_put": bool(k == mp),
                                }
                                for k in near
                            ]
                            option_meta = {
                                "date": latest_date,
                                "session": selected_session,
                                "expiry": expiry,
                            }
    except Exception as e:
        option_meta["error"] = f"{type(e).__name__}: {e}"

    return {
        "source": "Yahoo Finance / TWSE證交所 / TAIFEX期交所 / FinMind",
        "updated_at": f"{tw_now} (台灣時間)",
        "us_market": {k: quotes[k] for k in ["NASDAQ", "SOX", "VIX", "US10Y"]},
        "forex_rates": {k: quotes[k] for k in ["TWD", "DXY"]},
        "tw_market": {
            "index": quotes["TAIEX"],
            "spot_institutional": spot,
            "derivatives": {"futures_oi": fut, "futures_daily_sessions": futures_sessions,
                "large_traders": big, "retail_indicators": retail,
                "pc_ratio": pc_ratio, "option_oi_sequence": opt_seq,
                "option_data_meta": option_meta}
        }
    }

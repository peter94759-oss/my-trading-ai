import os
import requests
import pandas as pd
import yfinance as yf
from datetime import datetime, timezone, timedelta

def fetch_market_pi():
    now_tw = datetime.now(timezone(timedelta(hours=8)))
    now_str = now_tw.strftime("%Y-%m-%d %H:%M")
    
    # 1. 全球指數、匯率、殖利率與美元指數
    symbols = {
        "道瓊指數": "^DJI", "S&P500": "^GSPC", "那斯達克(NASDAQ)": "^IXIC",
        "費城半導體(SOX)": "^SOX", "台股加權(TAIEX)": "^TWII",
        "NVDA": "NVDA", "TSM_ADR": "TSM", "NQ期貨": "NQ=F",
        "VIX恐慌指數": "^VIX", "美債10年殖利率": "^TNX",
        "美元指數(DXY)": "DX-Y.NYB", "台幣匯率(USD/TWD)": "TWD=X", "WTI原油": "CL=F"
    }
    quotes = {}
    for name, sym in symbols.items():
        try:
            df = yf.download(sym, period="6mo", interval="1d", progress=False)
            c = df["Close"].squeeze()
            curr = round(float(c.iloc[-1]), 3 if "匯率" in name or "殖利率" in name else 2)
            chg = round(float((c.iloc[-1] - c.iloc[-2]) / c.iloc[-2] * 100), 2)
            ma20 = round(float(c.rolling(20).mean().iloc[-1]), 2)
            ma60 = round(float(c.rolling(60).mean().iloc[-1]), 2)
            dt_str = str(df.index[-1])[:10]
            quotes[name] = {"現價": curr, "漲跌%": chg, "20MA": ma20, "60MA": ma60, "報價日期": dt_str, "來源": "Yahoo Finance"}
        except Exception:
            pass

    # 2. 證交所三大法人現貨買賣超
    spot_inst = {"日期": "N/A", "外資": "N/A", "投信": "N/A", "自營商": "N/A", "合計": "N/A", "來源": "臺灣證券交易所 OpenAPI"}
    try:
        twse_api = "https://twse.com.tw" + "/rwd/zh/fund/BFI82U?response=json"
        res_s = requests.get(twse_api, timeout=12).json()
        spot_inst["日期"] = res_s.get("date", "最新交易日")
        for row in res_s.get("data", []):
            nm = str(row[0])
            val = f"{round(float(str(row[3]).replace(',', '')) / 100000000, 2):+.2f} 億"
            if "外資及陸資(不含" in nm: spot_inst["外資"] = val
            elif "投信" in nm: spot_inst["投信"] = val
            elif "自營商(自行" in nm: spot_inst["自營商"] = val
            elif "合計" in nm: spot_inst["合計"] = val
    except Exception:
        pass

    # 3. 台灣期交所 OpenAPI 抓取：三大法人台指期、大額交易人、PC Ratio、選擇權未平倉序列
    taifex_base = "https://taifex.com.tw"
    fut_inst = {"日期": "N/A", "外資": "N/A", "投信": "N/A", "自營商": "N/A", "合計": "N/A", "來源": "臺灣期交所 OpenAPI"}
    try:
        r_fut = requests.get(taifex_base + "MarketDataOfMajorInstitutionalTradersDetailsOfFuturesContractsBytheDate", timeout=15).json()
        tot_net = 0
        for r in r_fut:
            if "臺股期貨" in str(r.get("ContractCode", "")):
                fut_inst["日期"] = r.get("Date", "最新交易日")
                item = str(r.get("Item", ""))
                net_v = int(float(str(r.get("NetOpenInterestVolume", 0)).replace(",", "")))
                tot_net += net_v
                if "外資" in item: fut_inst["外資"] = f"{net_v:+,} 口"
                elif "投信" in item: fut_inst["投信"] = f"{net_v:+,} 口"
                elif "自營" in item: fut_inst["自營商"] = f"{net_v:+,} 口"
        if fut_inst["外資"] != "N/A":
            fut_inst["合計"] = f"{tot_net:+,} 口"
    except Exception:
        pass

    # 小台與微台散戶指標 (利用期交所三大法人 + 每日行情未平倉計算)
    retail_idx = {"小台散戶指標": "N/A", "微台散戶指標": "N/A", "來源": "期交所三大法人與每日行情計算"}
    try:
        r_daily = requests.get(taifex_base + "DailyMarketReportFut", timeout=15).json()
        df_d = pd.DataFrame(r_daily)
        for code, lbl in [("MTX", "小台散戶指標"), ("TMF", "微台散戶指標")]:
            inst_sum = 0
            for r in r_fut:
                if str(r.get("ContractCode", "")).strip() == code:
                    inst_sum += int(float(str(r.get("NetOpenInterestVolume", 0)).replace(",", "")))
            if not df_d.empty and "Contract" in df_d.columns:
                sub_d = df_d[df_d["Contract"].str.strip() == code]
                if not sub_d.empty:
                    tot_oi = pd.to_numeric(sub_d["OpenInterest"], errors="coerce").sum()
                    if tot_oi > 0:
                        retail_idx[lbl] = f"{(-inst_sum / tot_oi) * 100:+.2f}%"
    except Exception:
        pass

    # 大額交易人（前五大 / 前十大）
    big_traders = {"前五大": "N/A", "前十大": "N/A", "來源": "臺灣期交所 OpenAPI"}
    try:
        r_big = requests.get(taifex_base + "LargeTradersFuturesOpenInterest", timeout=15).json()
        for r in r_big:
            if "臺股期貨" in str(r.get("ContractCode", "")) and "所有" in str(r.get("ContractMonth", "")):
                t5 = int(float(str(r.get("Top5SpecificInstitutionalBuyOpenInterest", 0)))) - int(float(str(r.get("Top5SpecificInstitutionalSellOpenInterest", 0))))
                t10 = int(float(str(r.get("Top10SpecificInstitutionalBuyOpenInterest", 0)))) - int(float(str(r.get("Top10SpecificInstitutionalSellOpenInterest", 0))))
                big_traders["前五大"] = f"{t5:+,} 口"
                big_traders["前十大"] = f"{t10:+,} 口"
                break
    except Exception:
        pass

    # 選擇權 P/C Ratio 與選擇權未平倉序列
    pc_ratio = "N/A"
    opt_seq = []
    opt_date = "N/A"
    try:
        r_pc = requests.get(taifex_base + "PutCallRatio", timeout=15).json()
        if r_pc:
            pc_ratio = f"{r_pc[-1].get('PutCallRatio', 'N/A')}%"
            opt_date = r_pc[-1].get("Date", "最新交易日")
    except Exception:
        pass

    try:
        r_opt = requests.get(taifex_base + "DailyMarketReportOpt", timeout=15).json()
        df_opt = pd.DataFrame(r_opt)
        if not df_opt.empty and "Contract" in df_opt.columns:
            txo = df_opt[df_opt["Contract"].str.strip() == "TXO"].copy()
            if not txo.empty:
                opt_date = txo["Date"].max()
                txo = txo[txo["Date"] == opt_date]
                nearest = sorted(txo["ContractMonth(Week)"].unique())[0]
                txo = txo[txo["ContractMonth(Week)"] == nearest]
                txo["StrikePrice"] = pd.to_numeric(txo["StrikePrice"], errors="coerce")
                txo["OpenInterest"] = pd.to_numeric(txo["OpenInterest"], errors="coerce").fillna(0)
                calls = txo[txo["CallPut"].str.contains("買|Call", na=False)].groupby("StrikePrice")["OpenInterest"].sum()
                puts = txo[txo["CallPut"].str.contains("賣|Put", na=False)].groupby("StrikePrice")["OpenInterest"].sum()
                strikes = sorted(set(calls.index).union(set(puts.index)))
                if strikes:
                    mc = calls.idxmax() if not calls.empty else strikes[len(strikes)//2]
                    mp = puts.idxmax() if not puts.empty else strikes[len(strikes)//2]
                    near = sorted(sorted(strikes, key=lambda x: abs(x - (mc + mp)/2))[:15])
                    opt_seq = [{"strike": int(s), "call_oi": int(calls.get(s, 0)), "put_oi": int(puts.get(s, 0)), "is_max_call": bool(s == mc), "is_max_put": bool(s == mp)} for s in near]
    except Exception:
        pass

    return {
        "source_info": f"Yahoo Finance / 臺灣證交所 / 臺灣期交所 OpenAPI（資料抓取：{now_str} 台灣時間）",
        "quotes": quotes,
        "spot_institutional": spot_inst,
        "futures_institutional": fut_inst,
        "big_traders": big_traders,
        "retail_indicators": retail_idx,
        "pc_ratio": pc_ratio,
        "opt_date": opt_date,
        "opt_oi_sequence": opt_seq
    }

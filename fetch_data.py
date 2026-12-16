import yfinance as yf
import pandas as pd
import requests
from tavily import TavilyClient
from datetime import datetime, timedelta
import os

def get_youtube_channel_latest():
    try:
        tavily = TavilyClient(api_key=os.environ["TAVILY_API_KEY"])
        res = tavily.search(query="site:youtube.com rockefellerliu1768 紀律的投資者", days=3, search_depth="basic", max_results=3)
        items = [f"- {r['title']}: {r['content'][:160]}..." for r in res.get("results", [])]
        return "\n".join(items) if items else "近3日無新上架公開影片"
    except Exception as e:
        return f"頻道動態略過: {e}"

def get_technical_data():
    tickers = {"NASDAQ": "^IXIC", "SOX": "^SOX", "TAIEX": "^TWII", "NVDA": "NVDA", "TSM": "TSM", "NQ_Futures": "NQ=F", "BTC": "BTC-USD", "VIX": "^VIX"}
    summary = {}
    for name, sym in tickers.items():
        try:
            df = yf.download(sym, period="1y", interval="1d", progress=False)
            c = df['Close'].squeeze()
            df_m = yf.download(sym, period="3y", interval="1mo", progress=False)
            hm, lm, cm = df_m['High'].squeeze(), df_m['Low'].squeeze(), df_m['Close'].squeeze()
            rsv = (cm - lm.rolling(9).min()) / (hm.rolling(9).max() - lm.rolling(9).min()) * 100
            k = rsv.ewm(com=2, adjust=False).mean()
            d = k.ewm(com=2, adjust=False).mean()
            summary[name] = {
                "現價": round(float(c.iloc[-1]), 2),
                "漲跌%": round(float((c.iloc[-1] - c.iloc[-2]) / c.iloc[-2] * 100), 2),
                "20MA": round(float(c.rolling(20).mean().iloc[-1]), 2),
                "60MA": round(float(c.rolling(60).mean().iloc[-1]), 2),
                "120MA": round(float(c.rolling(120).mean().iloc[-1]), 2),
                "月K": round(float(k.iloc[-1]), 1), "月D": round(float(d.iloc[-1]), 1)
            }
        except Exception:
            pass
    return summary

def get_taifex_full_chips():
    token = os.environ.get("FINMIND_API_KEY", "").strip()
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    fm_url = "https://finmindtrade.com"
    start_d = (datetime.now() - timedelta(days=10)).strftime("%Y-%m-%d")
    rep = {
        "三大法人期貨未平倉": {"外資": "N/A", "投信": "N/A", "自營商": "N/A", "合計": "N/A"},
        "大額交易人": {"前五大": "N/A", "前十大": "N/A"},
        "散戶指標": {"小台散戶指標": "N/A", "微台散戶指標": "N/A"},
        "PC_Ratio": "N/A",
        "選擇權未平倉序列": []
    }

    # 1. 三大法人台指期(TX)未平倉 (FinMind 優先，期交所 OpenAPI 備援)
    try:
        res_f = requests.get(fm_url, headers=headers, params={"dataset": "TaiwanFuturesInstitutionalInvestors", "data_id": "TX", "start_date": start_d}, timeout=12).json()
        df_f = pd.DataFrame(res_f.get("data", []))
        if not df_f.empty:
            sub = df_f[df_f["date"] == df_f["date"].max()]
            tot = 0
            for _, r in sub.iterrows():
                net = int(r["long_open_interest_balance_volume"]) - int(r["short_open_interest_balance_volume"])
                tot += net
                nm = str(r.get("name", ""))
                if "外資" in nm: rep["三大法人期貨未平倉"]["外資"] = f"{net:+,} 口"
                elif "投信" in nm: rep["三大法人期貨未平倉"]["投信"] = f"{net:+,} 口"
                elif "自營" in nm: rep["三大法人期貨未平倉"]["自營商"] = f"{net:+,} 口"
            rep["三大法人期貨未平倉"]["合計"] = f"{tot:+,} 口"
    except Exception:
        pass

    if rep["三大法人期貨未平倉"]["外資"] == "N/A":
        try:
            for r in requests.get("https://taifex.com.tw", timeout=12).json():
                if "臺股期貨" in r.get("ContractCode", ""):
                    item, net_v = r.get("Item", ""), r.get("NetOpenInterestVolume", "0")
                    if "外資" in item: rep["三大法人期貨未平倉"]["外資"] = f"{net_v} 口"
                    elif "投信" in item: rep["三大法人期貨未平倉"]["投信"] = f"{net_v} 口"
                    elif "自營" in item: rep["三大法人期貨未平倉"]["自營商"] = f"{net_v} 口"
        except Exception:
            pass

    # 2. 小台(MTX)與微台(TMF)散戶多空指標
    for code, lbl in [("MTX", "小台散戶指標"), ("TMF", "微台散戶指標")]:
        try:
            df_m = pd.DataFrame(requests.get(fm_url, headers=headers, params={"dataset": "TaiwanFuturesInstitutionalInvestors", "data_id": code, "start_date": start_d}, timeout=10).json().get("data", []))
            df_oi = pd.DataFrame(requests.get(fm_url, headers=headers, params={"dataset": "TaiwanFuturesDaily", "data_id": code, "start_date": start_d}, timeout=10).json().get("data", []))
            if not df_m.empty and not df_oi.empty:
                ld = df_m["date"].max()
                inet = df_m[df_m["date"] == ld]["long_open_interest_balance_volume"].sum() - df_m[df_m["date"] == ld]["short_open_interest_balance_volume"].sum()
                toi = df_oi[df_oi["date"] == ld]["open_interest"].max()
                if toi > 0: rep["散戶指標"][lbl] = f"{(-inet / toi) * 100:+.2f}%"
        except Exception:
            pass

    # 3. 大額交易人（前五大 / 前十大）
    try:
        for r in requests.get("https://taifex.com.tw", timeout=12).json():
            if "臺股期貨" in r.get("ContractCode", "") and "所有" in r.get("ContractMonth", ""):
                t5 = int(r.get("Top5SpecificInstitutionalBuyOpenInterest", 0)) - int(r.get("Top5SpecificInstitutionalSellOpenInterest", 0))
                t10 = int(r.get("Top10SpecificInstitutionalBuyOpenInterest", 0)) - int(r.get("Top10SpecificInstitutionalSellOpenInterest", 0))
                rep["大額交易人"] = {"前五大": f"{t5:+,} 口", "前十大": f"{t10:+,} 口"}
                break
    except Exception:
        pass

    # 4. 選擇權 P/C Ratio
    try:
        res_o = requests.get("https://taifex.com.tw", timeout=12).json()
        if res_o: rep["PC_Ratio"] = f"{res_o[-1].get('PutCallRatio', 'N/A')}%"
    except Exception:
        pass

    # 5. 選擇權最大未平倉量序列
    try:
        df_opt = pd.DataFrame(requests.get("https://taifex.com.tw", timeout=15).json())
        if not df_opt.empty and "Contract" in df_opt.columns:
            txo = df_opt[df_opt["Contract"].str.strip() == "TXO"].copy()
            if not txo.empty:
                txo = txo[txo["Date"] == txo["Date"].max()]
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
                    rep["選擇權未平倉序列"] = [{"strike": int(s), "call_oi": int(calls.get(s, 0)), "put_oi": int(puts.get(s, 0)), "is_max_call": bool(s == mc), "is_max_put": bool(s == mp)} for s in near]
    except Exception:
        pass
    return rep

def get_macro_and_chips():
    twd = yf.Ticker("TWD=X").history(period="5d")['Close'].iloc[-1]
    us10y = yf.Ticker("^TNX").history(period="5d")['Close'].iloc[-1]
    wti = yf.Ticker("CL=F").history(period="5d")['Close'].iloc[-1]
    spot = {"外資": "N/A", "投信": "N/A", "自營商": "N/A", "合計": "N/A"}
    try:
        res = requests.get("https://twse.com.tw", timeout=12).json()
        for row in res.get("data", []):
            nm = str(row[0])
            val = f"{round(float(str(row[3]).replace(',', '')) / 100000000, 2):+.2f} 億"
            if "外資及陸資(不含" in nm: spot["外資"] = val
            elif "投信" in nm: spot["投信"] = val
            elif "自營商(自行" in nm: spot["自營商"] = val
            elif "合計" in nm: spot["合計"] = val
    except Exception:
        pass
    return {
        "台幣匯率": round(float(twd), 3),
        "美債10年殖利率": round(float(us10y), 3),
        "WTI原油": round(float(wti), 2),
        "三大法人現貨買賣超": spot,
        "期權籌碼快報": get_taifex_full_chips()
    }

def get_industry_news():
    tavily = TavilyClient(api_key=os.environ["TAVILY_API_KEY"])
    news = []
    for q in ["US stock market breaking news Nasdaq S&P 500", "NVIDIA Anthropic AI financing data center news", "TSMC Taiwan stock market sector fund flow"]:
        try:
            res = tavily.search(query=q, topic="news", days=2, search_depth="basic", max_results=3)
            for r in res.get("results", []):
                news.append(f"- {r['title']}: {r['content'][:140]}...")
        except Exception:
            pass
    return "\n".join(news)

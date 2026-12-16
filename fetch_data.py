import yfinance as yf
import pandas as pd
import requests
from tavily import TavilyClient
from datetime import datetime, timedelta
import os

def get_youtube_channel_latest():
    latest_videos = []
    try:
        tavily = TavilyClient(api_key=os.environ["TAVILY_API_KEY"])
        res = tavily.search(
            query="site:youtube.com rockefellerliu1768 紀律的投資者",
            days=3,
            search_depth="basic",
            max_results=3
        )
        for r in res.get("results", []):
            latest_videos.append(f"- {r['title']}: {r['content'][:180]}...")
    except Exception as e:
        latest_videos.append(f"頻道動態略過: {e}")
    return "\n".join(latest_videos) if latest_videos else "無新上架公開影片"

def get_technical_data():
    tickers = {
        "NASDAQ": "^IXIC", "SOX": "^SOX", "TAIEX": "^TWII",
        "NVDA": "NVDA", "TSM": "TSM", "NQ_Futures": "NQ=F", "BTC": "BTC-USD", "VIX": "^VIX"
    }
    tech_summary = {}
    for name, symbol in tickers.items():
        try:
            df = yf.download(symbol, period="2y", interval="1d", progress=False)
            close = df['Close'].squeeze()
            ma20 = close.rolling(20).mean().iloc[-1]
            ma60 = close.rolling(60).mean().iloc[-1]
            ma120 = close.rolling(120).mean().iloc[-1]
            curr_price = close.iloc[-1]
            prev_price = close.iloc[-2]
            pct_change = (curr_price - prev_price) / prev_price * 100

            df_m = yf.download(symbol, period="5y", interval="1mo", progress=False)
            high_m, low_m, close_m = df_m['High'].squeeze(), df_m['Low'].squeeze(), df_m['Close'].squeeze()
            rsv = (close_m - low_m.rolling(9).min()) / (high_m.rolling(9).max() - low_m.rolling(9).min()) * 100
            k_series = rsv.ewm(com=2, adjust=False).mean()
            d_series = k_series.ewm(com=2, adjust=False).mean()

            tech_summary[name] = {
                "現價": round(float(curr_price), 2),
                "日漲跌幅(%)": round(float(pct_change), 2),
                "月線(20MA)": round(float(ma20), 2),
                "季線(60MA)": round(float(ma60), 2),
                "半年線(120MA)": round(float(ma120), 2),
                "月K": round(float(k_series.iloc[-1]), 1),
                "月D": round(float(d_series.iloc[-1]), 1)
            }
        except Exception:
            pass
    return tech_summary

def get_taifex_full_chips():
    token = os.environ.get("FINMIND_API_KEY", "").strip()
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    fm_url = "https://finmindtrade.com"
    start_date = (datetime.now() - timedelta(days=10)).strftime("%Y-%m-%d")

    chips_report = {
        "日期": "最新交易日",
        "三大法人期貨未平倉": {"外資": "N/A", "投信": "N/A", "自營商": "N/A", "合計": "N/A"},
        "大額交易人": {"前五大": "N/A", "前十大": "N/A"},
        "散戶指標": {"小台散戶指標": "N/A", "微台散戶指標": "N/A"},
        "PC_Ratio": "N/A",
        "選擇權未平倉序列": []
    }

    # 1. 三大法人台指期(TX)未平倉
    try:
        res_f = requests.get(fm_url, headers=headers, params={"dataset": "TaiwanFuturesInstitutionalInvestors", "data_id": "TX", "start_date": start_date}, timeout=12).json()
        df_f = pd.DataFrame(res_f.get("data", []))
        if not df_f.empty:
            latest_d = df_f["date"].max()
            chips_report["日期"] = latest_d
            sub = df_f[df_f["date"] == latest_d]
            total_net = 0
            for _, r in sub.iterrows():
                nm = str(r.get("name", ""))
                net = int(r["long_open_interest_balance_volume"]) - int(r["short_open_interest_balance_volume"])
                total_net += net
                if "外資" in nm:
                    chips_report["三大法人期貨未平倉"]["外資"] = f"{net:+,} 口"
                elif "投信" in nm:
                    chips_report["三大法人期貨未平倉"]["投信"] = f"{net:+,} 口"
                elif "自營" in nm:
                    chips_report["三大法人期貨未平倉"]["自營商"] = f"{net:+,} 口"
            chips_report["三大法人期貨未平倉"]["合計"] = f"{total_net:+,} 口"
    except Exception:
        pass

    if chips_report["三大法人期貨未平倉"]["外資"] == "N/A":
        try:
            res_t = requests.get("https://taifex.com.tw", timeout=12).json()
            for r in res_t:
                if "臺股期貨" in r.get("ContractCode", ""):
                    chips_report["日期"] = r.get("Date", chips_report["日期"])
                    item = r.get("Item", "")
                    net_v = r.get("NetOpenInterestVolume", "0")
                    if "外資" in item:
                        chips_report["三大法人期貨未平倉"]["外資"] = f"{net_v} 口"
                    elif "投信" in item:
                        chips_report["三大法人期貨未平倉"]["投信"] = f"{net_v} 口"
                    elif "自營" in item:
                        chips_report["三大法人期貨未平倉"]["自營商"] = f"{net_v} 口"
        except Exception:
            pass

    # 2. 小台(MTX)與微台(TMF)散戶多空指標
    for code, label in [("MTX", "小台散戶指標"), ("TMF", "微台散戶指標")]:
        try:
            res_m = requests.get(fm_url, headers=headers, params={"dataset": "TaiwanFuturesInstitutionalInvestors", "data_id": code, "start_date": start_date}, timeout=10).json()
            df_m = pd.DataFrame(res_m.get("data", []))
            res_oi = requests.get(fm_url, headers=headers, params={"dataset": "TaiwanFuturesDaily", "data_id": code, "start_date": start_date}, timeout=10).json()
            df_oi = pd.DataFrame(res_oi.get("data", []))
            if not df_m.empty and not df_oi.empty:
                ld = df_m["date"].max()
                inst_net = (df_m[df_m["date"] == ld]["long_open_interest_balance_volume"].sum() -
                            df_m[df_m["date"] == ld]["short_open_interest_balance_volume"].sum())
                tot_oi = df_oi[df_oi["date"] == ld]["open_interest"].max()
                if tot_oi and tot_oi > 0:
                    retail_ratio = (-inst_net / tot_oi) * 100
                    chips_report["散戶指標"][label] = f"{retail_ratio:+.2f}%"
        except Exception:
            pass

    # 3. 大額交易人（前五大 / 前十大）
    try:
        res_tr = requests.get("https://taifex.com.tw", timeout=12).json()
        for r in res_tr:
            if "臺股期貨" in r.get("ContractCode", "") and "所有" in r.get("ContractMonth", ""):
                top5 = int(r.get("Top5SpecificInstitutionalBuyOpenInterest", 0)) - int(r.get("Top5SpecificInstitutionalSellOpenInterest", 0))
                top10 = int(r.get("Top10SpecificInstitutionalBuyOpenInterest", 0)) - int(r.get("Top10SpecificInstitutionalSellOpenInterest", 0))
                chips_report["大額交易人"]["前五大"] = f"{top5:+,} 口"
                chips_report["大額交易人"]["前十大"] = f"{top10:+,} 口"
                break
    except Exception:
        pass

    # 4. 選擇權 P/C Ratio
    try:
        res_o = requests.get("https://taifex.com.tw", timeout=12).json()
        if res_o:
            chips_report["PC_Ratio"] = f"{res_o[-1].get('PutCallRatio', 'N/A')}%"
    except Exception:
        pass

    # 5. 選擇權最大未平倉量序列
    try:
        res_opt_daily = requests.get("https://taifex.com.tw", timeout=15).json()
        df_opt = pd.DataFrame(res_opt_daily)
        if not df_opt.empty and "Contract" in df_opt.columns:
            txo = df_opt[df_opt["Contract"].str.strip() == "TXO"].copy()
            if not txo.empty:
                latest_opt_date = txo["Date"].max()
                txo = txo[txo["Date"] == latest_opt_date]
                nearest_contract = sorted(txo["ContractMonth(Week)"].unique())[0]
                txo = txo[txo["ContractMonth(Week)"] == nearest_contract]
                txo["StrikePrice"] = pd.to_numeric(txo["StrikePrice"], errors="coerce")
                txo["OpenInterest"] = pd.to_numeric(txo["OpenInterest"], errors="coerce").fillna(0)

                calls = txo[txo["CallPut"].str.contains("買|Call", na=False)].groupby("StrikePrice")["OpenInterest"].sum()
                puts = txo[txo["CallPut"].str.contains("賣|Put", na=False)].groupby("StrikePrice")["OpenInterest"].sum()

                strikes = sorted(set(calls.index).union(set(puts.index)))
                if strikes:
                    max_call_strike = calls.idxmax() if not calls.empty else strikes[len(strikes)//2]
                    max_put_strike = puts.idxmax() if not puts.empty else strikes[len(strikes)//2]
                    mid_strike = (max_call_strike + max_put_strike) / 2
                    near_strikes = sorted(sorted(strikes, key=lambda x: abs(x - mid_strike))[:15])

                    seq_list = []
                    for st in near_strikes:
                        seq_list.append({
                            "strike": int(st),
                            "call_oi": int(calls.get(st, 0)),
                            "put_oi": int(puts.get(st, 0)),
                            "is_max_call": (st == max_call_strike),
                            "is_max_put": (st == max_put_strike)
                        })
                    chips_report["選擇權未平倉序列"] = seq_list
    except Exception:
        pass

    return chips_report

def get_macro_and_chips():
    twd = yf.Ticker("TWD=X").history(period="5d")['Close'].iloc[-1]
    us10y = yf.Ticker("^TNX").history(period="5d")['Close'].iloc[-1]
    wti = yf.Ticker("CL=F").history(period="5d")['Close'].iloc[-1]

    spot_inst = {"外資": "N/A", "投信": "N/A", "自營商": "N/A", "合計": "N/A"}
    try:
        res = requests.get("https://twse.com.tw", timeout=12).json()
        for row in res.get("data", []):
            name = str(row[0])
            diff_yi = round(float(str(row[3]).replace(",", "")) / 100000000, 2)
            val_str = f"{diff_yi:+.2f} 億"
            if "外資及陸資(不含" in name:
                spot_inst["外資"] = val_str
            elif "投信" in name:
                spot_inst["投信"] = val_str
            elif "自營商(自行" in name:
                spot_inst["自營商"] = val_str
            elif "合計" in name:
                spot_inst["合計"] = val_str
except Exception:
pass
return {
"台幣匯率": round(float(twd), 3),
"美債10年殖利率": round(float(us10y), 3),
"WTI原油": round(float(wti), 2),
"三大法人現貨買賣超": spot_inst,
"期權籌碼快報": get_taifex_full_chips()
}
def get_industry_news():
tavily = TavilyClient(api_key=os.environ["TAVILY_API_KEY"])
queries = [
"US stock market breaking news Nasdaq S&P 500",
"NVIDIA Anthropic AI financing data center news",
"TSMC Taiwan stock market sector fund flow foreign investors"
]
news_list = []
for q in queries:
try:
res = tavily.search(query=q, topic="news", days=2, search_depth="basic", max_results=3)
for r in res.get('results', []):
news_list.append(f"- {r['title']}: {r['content'][:150]}...")
except Exception:
pass
return "\n".join(news_list)

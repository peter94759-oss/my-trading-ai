import yfinance as yf
import pandas as pd
import requests
import xml.etree.ElementTree as ET
from tavily import TavilyClient
from datetime import datetime, timedelta
import os

def get_youtube_channel_latest():
    """自動抓取 @rockefellerliu1768 (紀律的投資者) 最新影片標題與簡介"""
    channel_id = "UCu3_X3S_C_S1R-0V3_hL5_A" # 備援透過 Tavily 精準檢索最新影片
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
        latest_videos.append(f"頻道動態抓取略過: {e}")
    return "\n".join(latest_videos) if latest_videos else "近3日無新上架公開影片摘要"

def get_technical_data():
    """抓取(四)技術分析面：指數、AI指標股、NQ期貨與比特幣"""
    tickers = {
        "NASDAQ": "^IXIC", "SOX": "^SOX", "TAIEX": "^TWII", 
        "NVDA": "NVDA", "TSM": "TSM", "NQ_Futures": "NQ=F", "BTC": "BTC-USD"
    }
    tech_summary = {}
    for name, symbol in tickers.items():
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
        k_val, d_val = k_series.iloc[-1], d_series.iloc[-1]
        
        tech_summary[name] = {
            "現價": round(float(curr_price), 2),
            "日漲跌幅(%)": round(float(pct_change), 2),
            "月線(20MA)": round(float(ma20), 2),
            "季線(60MA)": round(float(ma60), 2),
            "半年線(120MA)": round(float(ma120), 2),
            "月K": round(float(k_val), 1),
            "月D": round(float(d_val), 1)
        }
    return tech_summary

def get_futures_and_options():
    """FinMind + 期交所 OpenAPI 雙重備援抓取期權籌碼"""
    token = os.environ.get("FINMIND_API_KEY", "").strip()
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    url = "https://finmindtrade.com"
    start_date = (datetime.now() - timedelta(days=10)).strftime("%Y-%m-%d")
    fut_info, opt_info = "", ""

    try:
        res_fut = requests.get(url, headers=headers, params={"dataset": "TaiwanFuturesInstitutionalInvestors", "data_id": "TX", "start_date": start_date}, timeout=10).json()
        df_fut = pd.DataFrame(res_fut.get("data", []))
        if not df_fut.empty:
            latest_date = df_fut["date"].max()
            df_latest = df_fut[df_fut["date"] == latest_date]
            foreign_row = df_latest[df_latest["name"].astype(str).str.contains("外資", na=False)]
            if not foreign_row.empty:
                long_oi = int(foreign_row["long_open_interest_balance_volume"].iloc[0])
                short_oi = int(foreign_row["short_open_interest_balance_volume"].iloc[0])
                fut_info = f"{latest_date} 外資台指期淨未平倉: {long_oi - short_oi:+,} 口"
    except Exception:
        pass

    if not fut_info:
        try:
            res_t = requests.get("https://taifex.com.tw", timeout=10).json()
            for row in res_t:
                if "臺股期貨" in row.get("ContractCode", "") and "外資" in row.get("Item", ""):
                    fut_info = f"{row.get('Date', '')} 外資台指期淨未平倉: {row.get('NetOpenInterestVolume', 'N/A')} 口"
                    break
        except Exception as e:
            fut_info = f"期貨抓取異常 ({e})"

    try:
        res_opt = requests.get(url, headers=headers, params={"dataset": "TaiwanOptionOpenInterestPutCallRatio", "data_id": "TXO", "start_date": start_date}, timeout=10).json()
        df_opt = pd.DataFrame(res_opt.get("data", []))
        if not df_opt.empty:
            latest_opt = df_opt.iloc[-1]
            opt_info = f"{latest_opt.get('date', '')} 選擇權未平倉 P/C Ratio: {latest_opt.get('PutCallRatio', 'N/A')}%"
    except Exception:
        pass

    if not opt_info:
        try:
            res_o = requests.get("https://taifex.com.tw", timeout=10).json()
            if res_o:
                latest_o = res_o[-1]
                opt_info = f"{latest_o.get('Date', '')} 選擇權未平倉 P/C Ratio: {latest_o.get('PutCallRatio', 'N/A')}%"
        except Exception as e:
            opt_info = f"選擇權抓取異常 ({e})"

    return {"外資台指期未平倉": fut_info or "暫無資料", "選擇權PCRatio": opt_info or "暫無資料"}

def get_macro_and_chips():
    """抓取總經與台股籌碼"""
    twd = yf.Ticker("TWD=X").history(period="5d")['Close'].iloc[-1]
    us10y = yf.Ticker("^TNX").history(period="5d")['Close'].iloc[-1]
    wti = yf.Ticker("CL=F").history(period="5d")['Close'].iloc[-1]
    try:
        res = requests.get("https://twse.com.tw", timeout=10).json()
        inst_data = res.get('data', [])
    except Exception as e:
        inst_data = f"暫無資料 ({e})"
    return {
        "台幣匯率": round(float(twd), 3),
        "美債10年殖利率": round(float(us10y), 3),
        "WTI原油": round(float(wti), 2),
        "台股三大法人現貨買賣超": inst_data,
        "期貨與選擇權籌碼": get_futures_and_options()
    }

def get_industry_news():
    """抓取近48小時重大財經新聞"""
    tavily = TavilyClient(api_key=os.environ["TAVILY_API_KEY"])
    queries = [
        "US stock market breaking news Nasdaq S&P 500",
        "NVIDIA Anthropic AI financing data center news",
        "TSMC Taiwan stock market foreign investors news"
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

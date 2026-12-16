import yfinance as yf
import pandas as pd
import requests
from tavily import TavilyClient
from datetime import datetime, timedelta
import os

def get_technical_data():
    """抓取(四)技術分析面：指數與個股的均線、月KD與趨勢"""
    tickers = {"NASDAQ": "^IXIC", "SOX": "^SOX", "TAIEX": "^TWII", "NVDA": "NVDA", "TSM": "TSM"}
    tech_summary = {}
    
    for name, symbol in tickers.items():
        df = yf.download(symbol, period="2y", interval="1d", progress=False)
        close = df['Close'].squeeze()
        ma60 = close.rolling(60).mean().iloc[-1]   # 季線
        ma120 = close.rolling(120).mean().iloc[-1] # 半年線
        curr_price = close.iloc[-1]
        
        df_m = yf.download(symbol, period="5y", interval="1mo", progress=False)
        high_m = df_m['High'].squeeze()
        low_m = df_m['Low'].squeeze()
        close_m = df_m['Close'].squeeze()
        
        low_9 = low_m.rolling(9).min()
        high_9 = high_m.rolling(9).max()
        rsv = (close_m - low_9) / (high_9 - low_9) * 100
        
        k_series = rsv.ewm(com=2, adjust=False).mean()
        d_series = k_series.ewm(com=2, adjust=False).mean()
        
        k_val = k_series.iloc[-1]
        d_val = d_series.iloc[-1]
        prev_k = k_series.iloc[-2]
        prev_d = d_series.iloc[-2]
        
        kd_status = "死亡交叉或向下" if (k_val < d_val and prev_k >= prev_d) or (k_val < prev_k) else "偏多/鈍化"
        ma_status = "季線跌破半年線(死亡交叉)" if ma60 < ma120 else "多頭排列"
        
        tech_summary[name] = {
            "現價": round(float(curr_price), 2),
            "季線(60MA)": round(float(ma60), 2),
            "半年線(120MA)": round(float(ma120), 2),
            "均線狀態": ma_status,
            "月K": round(float(k_val), 1),
            "月D": round(float(d_val), 1),
            "月KD狀態": kd_status
        }
    return tech_summary

def get_futures_and_options():
    """透過 FinMind API 抓取外資台指期未平倉與選擇權 P/C Ratio"""
    token = os.environ.get("FINMIND_API_KEY", "")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    url = "https://api.finmindtrade.com/api/v4/data"
    start_date = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
    
    # 1. 抓取台指期(TX)三大法人未平倉
    fut_info = "暫無期貨數據"
    try:
        params_fut = {
            "dataset": "TaiwanFuturesInstitutionalInvestors",
            "data_id": "TX",
            "start_date": start_date
        }
        res_fut = requests.get(url, headers=headers, params=params_fut, timeout=10).json()
        df_fut = pd.DataFrame(res_fut.get("data", []))
        if not df_fut.empty:
            latest_date = df_fut["date"].max()
            df_latest = df_fut[df_fut["date"] == latest_date]
            foreign_row = df_latest[df_latest["name"].str.contains("外資", na=False)]
            if not foreign_row.empty:
                long_oi = int(foreign_row["long_open_interest_balance_volume"].iloc[0])
                short_oi = int(foreign_row["short_open_interest_balance_volume"].iloc[0])
                net_oi = long_oi - short_oi
                fut_info = f"{latest_date} 外資台指期淨未平倉: {net_oi:+,} 口 (多單 {long_oi:,} / 空單 {short_oi:,})"
    except Exception as e:
        fut_info = f"期貨抓取異常 ({str(e)})"

    # 2. 抓取臺指選擇權(TXO)未平倉 P/C Ratio
    opt_info = "暫無選擇權數據"
    try:
        params_opt = {
            "dataset": "TaiwanOptionOpenInterestPutCallRatio",
            "data_id": "TXO",
            "start_date": start_date
        }
        res_opt = requests.get(url, headers=headers, params=params_opt, timeout=10).json()
        df_opt = pd.DataFrame(res_opt.get("data", []))
        if not df_opt.empty:
            latest_opt = df_opt.iloc[-1]
            opt_date = latest_opt.get("date", "")
            pc_oi = latest_opt.get("PutCallRatio", latest_opt.get("put_call_ratio", "N/A"))
            opt_info = f"{opt_date} 臺指選擇權未平倉 P/C Ratio: {pc_oi}%"
    except Exception as e:
        opt_info = f"選擇權抓取異常 ({str(e)})"

    return {"外資台指期未平倉": fut_info, "選擇權PCRatio": opt_info}

def get_macro_and_chips():
    """抓取(二)(三)總經與(五)籌碼匯率"""
    twd = yf.Ticker("TWD=X").history(period="5d")['Close'].iloc[-1]
    us10y = yf.Ticker("^TNX").history(period="5d")['Close'].iloc[-1]
    wti = yf.Ticker("CL=F").history(period="5d")['Close'].iloc[-1]
    
    # 台灣證交所 OpenAPI 完整網址抓取三大法人現貨買賣超
    try:
        twse_url = "https://twse.com.tw"
        res = requests.get(twse_url, timeout=10).json()
        inst_data = res.get('data', [])
    except Exception as e:
        inst_data = f"暫無最新盤後資料 ({str(e)})"
        
    deriv_data = get_futures_and_options()
    
    return {
        "台幣匯率": round(float(twd), 3),
        "美債10年殖利率": round(float(us10y), 3),
        "WTI原油": round(float(wti), 2),
        "台股三大法人現貨買賣超": inst_data,
        "期貨與選擇權籌碼": deriv_data
    }

def get_industry_news():
    """抓取(一)產業面：AI晶片禁令、伺服器庫存、雲端資本支出最新新聞"""
    tavily = TavilyClient(api_key=os.environ["TAVILY_API_KEY"])
    queries = [
        "NVIDIA AI server inventory export controls news",
        "AI cloud data center spending slowdown hyperscalers",
        "US stock lockup expiration IPO supply 2027"
    ]
    news_list = []
    for q in queries:
        response = tavily.search(query=q, search_depth="basic", max_results=3)
        for r in response['results']:
            news_list.append(f"- {r['title']}: {r['content'][:150]}...")
    return "\n".join(news_list)

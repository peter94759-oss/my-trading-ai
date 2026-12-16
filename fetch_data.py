import yfinance as yf
import pandas as pd
import pandas_ta as ta
import requests
from tavily import TavilyClient
import os

def get_technical_data()
    抓取(四)技術分析面：指數與個股的均線、月KD與趨勢
    tickers = {NASDAQ ^IXIC, SOX ^SOX, TAIEX ^TWII, NVDA NVDA, TSM TSM}
    tech_summary = {}
    
    for name, symbol in tickers.items()
        # 抓取近 2 年日線資料計算均線
        df = yf.download(symbol, period=2y, interval=1d, progress=False)
        close = df['Close'].squeeze()
        ma60 = close.rolling(60).mean().iloc[-1]   # 季線
        ma120 = close.rolling(120).mean().iloc[-1] # 半年線
        curr_price = close.iloc[-1]
        
        # 抓取月線計算月 KD (9, 3, 3)
        df_m = yf.download(symbol, period=5y, interval=1mo, progress=False)
        stoch = ta.stoch(df_m['High'].squeeze(), df_m['Low'].squeeze(), df_m['Close'].squeeze(), k=9, d=3, smooth_k=3)
        k_val = stoch.iloc[-1, 0]
        d_val = stoch.iloc[-1, 1]
        prev_k = stoch.iloc[-2, 0]
        prev_d = stoch.iloc[-2, 1]
        
        kd_status = 死亡交叉或向下 if (k_val  d_val and prev_k = prev_d) or (k_val  prev_k) else 偏多鈍化
        ma_status = 季線跌破半年線(死亡交叉) if ma60  ma120 else 多頭排列
        
        tech_summary[name] = {
            現價 round(float(curr_price), 2),
            季線(60MA) round(float(ma60), 2),
            半年線(120MA) round(float(ma120), 2),
            均線狀態 ma_status,
            月K round(float(k_val), 1),
            月D round(float(d_val), 1),
            月KD狀態 kd_status
        }
    return tech_summary

def get_macro_and_chips()
    抓取(二)(三)總經與(五)籌碼匯率
    # 台幣匯率與美債10年殖利率、WTI原油
    twd = yf.Ticker(TWD=X).history(period=5d)['Close'].iloc[-1]
    us10y = yf.Ticker(^TNX).history(period=5d)['Close'].iloc[-1]
    wti = yf.Ticker(CL=F).history(period=5d)['Close'].iloc[-1]
    
    # 台灣證交所 OpenAPI 抓取三大法人買賣超 (免金鑰)
    twse_url = httpstwse.com.tw
    res = requests.get(twse_url).json()
    inst_data = res.get('data', []) # 包含外資買賣超金額
    
    return {
        台幣匯率 round(float(twd), 3),
        美債10年殖利率 round(float(us10y), 3),
        WTI原油 round(float(wti), 2),
        台股三大法人今日買賣超 inst_data
    }

def get_industry_news()
    抓取(一)產業面：AI晶片禁令、伺服器庫存、雲端資本支出最新新聞
    tavily = TavilyClient(api_key=os.environ[TAVILY_API_KEY])
    queries = [
        NVIDIA AI server inventory export controls news,
        AI cloud data center spending slowdown hyperscalers,
        US stock lockup expiration IPO supply 2027
    ]
    news_list = []
    for q in queries
        response = tavily.search(query=q, search_depth=basic, max_results=3)
        for r in response['results']
            news_list.append(f- {r['title']} {r['content'][150]}...)
    return n.join(news_list)

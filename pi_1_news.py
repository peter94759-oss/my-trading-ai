import os
from datetime import datetime, timezone, timedelta
from tavily import TavilyClient

def fetch_news_pi():
    now_str = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M")
    tavily = TavilyClient(api_key=os.environ["TAVILY_API_KEY"])
    queries = [
        "US stock market breaking news Nasdaq S&P 500",
        "NVIDIA Anthropic AI financing data center news",
        "TSMC Taiwan stock market sector fund flow foreign investors"
    ]
    results = []
    for q in queries:
        try:
            res = tavily.search(query=q, topic="news", days=2, search_depth="basic", max_results=3)
            for r in res.get("results", []):
                url = r.get("url", "")
                domain = url.split("/")[2] if len(url.split("/")) > 2 else "財經媒體"
                pub = r.get("published_date", "近48小時內")
                results.append({
                    "title": r.get("title", ""),
                    "source": domain,
                    "published_time": pub,
                    "summary": r.get("content", "")[:160]
                })
        except Exception:
            pass
    return {
        "source_info": f"Tavily Global News API（抓取時間：{now_str} 台灣時間）",
        "articles": results
    }

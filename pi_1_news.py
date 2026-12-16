import os
from datetime import datetime, timezone, timedelta
from tavily import TavilyClient

def get_news_data():
    tw_now = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M")
    tavily = TavilyClient(api_key=os.environ["TAVILY_API_KEY"])
    queries = [
        ("美股大盤", "US stock market breaking news Nasdaq S&P 500"),
        ("AI與科技巨頭", "NVIDIA Anthropic AI financing data center news"),
        ("台股與半導體", "TSMC Taiwan stock market sector fund flow")
    ]
    articles = []
    for cat, q in queries:
        try:
            res = tavily.search(query=q, topic="news", days=2, search_depth="basic", max_results=3)
            for r in res.get("results", []):
                articles.append({
                    "category": cat,
                    "title": r.get("title", ""),
                    "source_url": r.get("url", ""),
                    "published_at": r.get("published_date", "近期"),
                    "summary": r.get("content", "")[:150]
                })
        except Exception:
            pass
    return {
        "source": "Tavily Global News API",
        "updated_at": f"{tw_now} (台灣時間)",
        "articles": articles
    }

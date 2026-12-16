import os
from datetime import datetime, timezone, timedelta
from tavily import TavilyClient
from google import genai

def get_news_data():
    tw_now = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M")
    tavily = TavilyClient(api_key=os.environ["TAVILY_API_KEY"])
    queries = [
        ("美股大盤", "US stock market breaking news Nasdaq S&P 500"),
        ("AI與科技巨頭", "NVIDIA Anthropic AI financing data center news"),
        ("台股與半導體", "TSMC Taiwan stock market sector fund flow")
    ]
    raw_items = []
    for cat, q in queries:
        try:
            res = tavily.search(query=q, topic="news", days=2, search_depth="basic", max_results=3)
            for r in res.get("results", []):
                raw_items.append(
                    f"[{cat}] 標題: {r.get('title', '')} | 來源網址: {r.get('url', '')} | 時間: {r.get('published_date', '近期')} | 摘要: {r.get('content', '')[:140]}"
                )
        except Exception:
            pass

    translated_text = "\n".join(raw_items)
    if raw_items:
        try:
            client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
            trans_prompt = (
                "請將以下英文財經新聞標題與摘要全部翻譯成精準的『財經繁體中文』，"
                "並保留每則新聞的來源媒體名稱（如 CNBC、WSJ、Seeking Alpha）與發布時間：\n\n" + translated_text
            )
            res_ai = client.models.generate_content(model="gemini-3.8-flash", contents=trans_prompt)
            if res_ai and res_ai.text:
                translated_text = res_ai.text.strip()
        except Exception:
            pass

    return {
        "source": "Tavily Global News API (已自動翻譯為繁體中文)",
        "updated_at": f"{tw_now} (台灣時間)",
        "news_digest_zh": translated_text
    }

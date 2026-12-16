import os
from datetime import datetime, timezone, timedelta
from tavily import TavilyClient

def get_channel_analysis():
    tw_now = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M")
    notes = open("my_notes.txt", encoding="utf-8").read().strip() if os.path.exists("my_notes.txt") else "無"
    
    latest_vids = []
    try:
        tavily = TavilyClient(api_key=os.environ["TAVILY_API_KEY"])
        res = tavily.search(query="site:youtube.com rockefellerliu1768 紀律的投資者", days=4, max_results=3)
        for r in res.get("results", []):
            latest_vids.append(f"- {r.get('title', '')} | {r.get('url', '')}")
    except Exception as e:
        latest_vids.append(f"- 抓取異常: {e}")

    core_logic = (
        "核心框架：波浪【4】-(a) 修正末端觀察十大落底訊號（爆量長下影、破底翻 35442 站回、指標底背離、融資大減、美元台幣 ADX 鈍化），"
        "轉折後看 16~21 週【4】-(b) 反彈波。確認加碼依八大訊號採金字塔買法（第 2 根長紅 K、日 KD 金叉、站上 20MA、週 KD 金叉），逢壓力區間操作。"
    )

    return {
        "source": "YouTube @rockefellerliu1768 (Tavily API) & my_notes.txt",
        "updated_at": f"{tw_now} (台灣時間)",
        "latest_videos": latest_vids or ["近 4 日無新上架公開影片"],
        "strategy_framework": core_logic,
        "user_notes": notes
    }

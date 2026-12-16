import os
import json
import time
from datetime import datetime, timezone, timedelta
from google import genai
from tavily import TavilyClient
from fetch_data import get_technical_data, get_macro_and_chips, get_industry_news

# 台股與美股重點行事曆資料庫（您可隨時在此擴充日期與事件）
MARKET_CALENDAR = {
    "2026-12-16": "台指期月結算日（盤面震盪大，留意結算後籌碼與夜盤反應）；台股當日亦有除權息、法說會等排程。",
    "2026-12-17": "留意美股盤前/盤中總經數據發布（如初領失業救濟金、PMI 等，依當日實際公布為準）。",
    "2026-12-18": "技術面第 13 轉折日觀察（留意止跌反彈或關鍵點位測試）。",
    "2026-12-23": "波浪時間轉折觀察窗口（快則 12/23-24 落底觀察）。",
    "2026-12-24": "美股平安夜提前收盤（美東 13:00／台灣隔日 02:00 收盤；港股等部分市場亦為半日交易）；週選擇權到期日視合約規則留意。",
    "2026-12-25": "台股休市（行憲紀念日）、美股全日休市（聖誕節）。",
    "2026-12-30": "部分海外指數期貨／商品結算日（如富時臺灣指數、新加坡指數等最後交易/結算排程，依交易所公告為準）。",
    "2026-12-31": "年底封關前後交割與跨年部位調整（留意流動性較薄）；波浪時間轉折最終落底觀察窗口。"
}

def get_3day_calendar_and_events(now_tw):
    """計算當日、明天、後天共3天的日期，比對內建行事曆並上網補充最新財經日程"""
    weekdays_zh = ["一", "二", "三", "四", "五", "六", "日"]
    labels = ["【今日】", "【明天】", "【後天】"]
    calendar_summary = []
    date_strings = []

    for i in range(3):
        target_dt = now_tw + timedelta(days=i)
        date_str = target_dt.strftime("%Y-%m-%d")
        display_date = f"{target_dt.strftime('%Y/%m/%d')}（{weekdays_zh[target_dt.weekday()]}）"
        date_strings.append(date_str)
        
        event_desc = MARKET_CALENDAR.get(date_str, "無預設重大休市或結算排程（請留意下方即時財經日曆動態）")
        calendar_summary.append(f"{labels[i]} {display_date}：{event_desc}")

    # 透過 Tavily 補充未來 3 天美股與台股的動態財經行事曆（總經數據、法說會、財報）
    dynamic_events = ""
    try:
        tavily = TavilyClient(api_key=os.environ["TAVILY_API_KEY"])
        q = f"US economic calendar earnings Taiwan stock events {' '.join(date_strings)}"
        res = tavily.search(query=q, search_depth="basic", max_results=3)
        snippets = [f"- {r['title']}: {r['content'][:140]}..." for r in res.get('results', [])]
        dynamic_events = "\n".join(snippets)
    except Exception as e:
        dynamic_events = f"動態行事曆抓取略過 ({e})"

    return "\n".join(calendar_summary) + "\n\n【網路補充近期財經日程動態】\n" + dynamic_events

def load_user_notes():
    """讀取使用者的盤前/盤後主觀分析筆記"""
    if os.path.exists("my_notes.txt"):
        with open("my_notes.txt", "r", encoding="utf-8") as f:
            return f.read().strip()
    return "無額外主觀筆記"

def run_pipeline():
    tw_tz = timezone(timedelta(hours=8))
    now_tw = datetime.now(tw_tz)
    update_time_str = now_tw.strftime("%Y-%m-%d %H:%M:%S (台灣時間)")

    # 1. 收集所有數據與未來3日行事曆
    calendar_3d = get_3day_calendar_and_events(now_tw)
    tech_data = get_technical_data()
    macro_chips = get_macro_and_chips()
    news_data = get_industry_news()
    user_notes = load_user_notes()
    
    prompt = f"""
    你是一位頂尖的總體經濟與量化交易分析師。現在是台股開盤前的盤前決策時間，請根據以下今日最新客觀市場數據、近48小時全球重大財經新聞、未來3日台美股行事曆，並高度重視我的【最新盤前/盤後核心筆記與關鍵點位】，對照「五大維度交易框架」進行深度分析：
    
    【報告產出時間】
    {update_time_str}

    【📅 未來 3 日台美股重點行事曆（今日＋明後天）】
    {calendar_3d}

    【我的最新盤前/盤後核心筆記與關鍵點位（最高優先級參考）】
    {user_notes}

    【我的五大維度觀察框架】
    (一) 產業面（最主要因素）：關注AI基建是否放緩、中美晶片管制、伺服器庫存積壓與降價、AI資料中心用電稅政策、雲端業者整併。
    (二) 貨幣政策面：關注FED升息路徑、核心CPI/核心PPI是否黏著升溫、非農就業是否疲弱、WTI原油是否跌破70美元（70美元以下為4-B大反彈依據）。
    (三) 總體經濟面：關注景氣衰退領先訊號（原物料走勢、美債殖利率動向、股跌債漲、台灣PMI與未來六個月展望）。
    (四) 技術分析面：關注美台股與AI指標股（NVDA、TSM）是否領先破底、打破「頭頭高底底高」、月KD向下/背離、季線與半年線死亡交叉、是否處於【4】-(a)下跌波，並追蹤關鍵點位（如台股 35,442 支撐與 33,637 目標位、時間轉折日）。
    (五) 籌碼供需面：關注美股解禁潮與IPO供給壓力、台股外資現貨買賣超、外資台指期未平倉淨空單、選擇權P/C Ratio與台幣匯率貶值壓力。

    【今日即時客觀市場數據】
    1. 技術面指標：{json.dumps(tech_data, ensure_ascii=False)}
    2. 總經與台股籌碼：{json.dumps(macro_chips, ensure_ascii=False)}
    3. 近48小時美台股重大新聞雷達：\n{news_data}

    【輸出要求】
    請給出結構清晰、邏輯嚴謹的盤前戰情報告，必須包含以下五大區塊（請依序呈現）：
    1. **📅 未來 3 日台美股重點行事曆提醒（今日 / 明天 / 後天）**：用醒目卡片清楚列出今天與明後天共 3 天的重點事件（結算日、休市、提前收盤、總經數據或轉折日）及對應的操作與風控提醒。
    2. **🚨 重大突發新聞衝擊評測（美股 & 台股）**：從新聞雷達與筆記中篩選出最具市場影響力的 4～6 則重大事件，以表格呈現（事件摘要、性質標籤、美股衝擊評分 -5~+5 與受影響標的、台股衝擊評分 -5~+5 與受影響供應鏈）。
    3. **🎯 關鍵點位與盤勢驗證**：比對隔夜美股與台指最新數據，驗證筆記中提及的關鍵支撐壓力（如台股 35,442 / 33,637、NVDA/TSM 是否破底、時間轉折日進度）。
    4. **📊 五大維度深度評測**：分別列出五個維度的多空分數（-5極空 到 +5極多）、核心數據依據與趨勢判讀。
    5. **🧭 綜合市場位階與今日盤前交易決策建議**：明確判斷目前處於多頭、修正波或主跌段，給出具體建議現金/持股比例、開盤與盤中應對策略。

    請直接輸出一段完整、具備現代暗黑金融風格（Dark Mode）的 HTML 網頁原始碼（包含 CSS 樣式卡片與表格排版，手機與電腦皆易讀），不要包含 ```html 標記。
    """

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    models_to_try = ["gemini-3.8-flash", "gemini-2.5-flash", "gemini-2.5-pro"]
    response = None

    for model_name in models_to_try:
        for attempt in range(3):
            try:
                print(f"正在呼叫 {model_name} (第 {attempt + 1} 次嘗試)...")
                response = client.models.generate_content(model=model_name, contents=prompt)
                break
            except Exception as e:
                print(f"{model_name} 暫時忙碌或異常: {e}")
                time.sleep(10)
        if response is not None:
            break

    if response is None:
        raise RuntimeError("所有備援模型皆暫時無法連線，請稍後再試。")
    
    html_content = response.text.replace("```html", "").replace("```", "")
    
    timestamp_banner = f"""
    <div style="background-color: #161b22; color: #58a6ff; text-align: center; padding: 10px 16px; font-family: system-ui, -apple-system, sans-serif; font-size: 14px; border-bottom: 1px solid #30363d; letter-spacing: 0.5px;">
        🕒 系統最後更新時間：<strong>{update_time_str}</strong>（每日 08:10 自動更新）
    </div>
    """
    
    if "<body>" in html_content:
        html_content = html_content.replace("<body>", f"<body>\n{timestamp_banner}", 1)
    else:
        html_content = timestamp_banner + "\n" + html_content

    with open("index.html", "w", encoding="utf-8") as f:
        f.write(html_content)
    print(f"[{update_time_str}] 決策戰情網頁更新完成！")

if __name__ == "__main__":
    run_pipeline()

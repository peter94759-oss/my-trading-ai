import os
import json
import time
from datetime import datetime, timezone, timedelta
from google import genai
from fetch_data import get_technical_data, get_macro_and_chips, get_industry_news

def load_user_notes():
    """讀取使用者的盤前/盤後主觀分析筆記"""
    if os.path.exists("my_notes.txt"):
        with open("my_notes.txt", "r", encoding="utf-8") as f:
            return f.read().strip()
    return "無額外主觀筆記"

def run_pipeline():
    tw_tz = timezone(timedelta(hours=8))
    update_time_str = datetime.now(tw_tz).strftime("%Y-%m-%d %H:%M:%S (台灣時間)")

    tech_data = get_technical_data()
    macro_chips = get_macro_and_chips()
    news_data = get_industry_news()
    user_notes = load_user_notes()
    
    prompt = f"""
    你是一位頂尖的總體經濟與量化交易分析師。請根據以下今日最新客觀市場數據、近48小時全球重大財經新聞，並高度重視我的【最新盤前/盤後核心筆記與關鍵點位】，對照「五大維度交易框架」進行深度分析：
    
    【報告產出時間】
    {update_time_str}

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
    請給出結構清晰、邏輯嚴謹的戰情報告，必須包含以下四大區塊：
    1. **🚨 重大突發新聞衝擊評測（美股 & 台股）**：從新聞雷達與筆記中篩選出最具市場影響力的 4～6 則重大事件，以表格呈現：
       - 事件摘要
       - 性質標籤（🔴 重大利空 / 🟢 重大利多 / 🟡 中性觀望）
       - 美股衝擊評分（-5 到 +5）與受影響標的
       - 台股衝擊評分（-5 到 +5）與受影響供應鏈
    2. **🎯 關鍵點位與盤勢驗證**：比對最新指數現價與筆記中提及的關鍵支撐壓力（如台股 35,442 / 33,637、NVDA/TSM 是否破底、時間轉折日進度）。
    3. **📊 五大維度深度評測**：分別列出五個維度的多空分數（-5極空 到 +5極多）、核心數據依據與趨勢判讀。
    4. **🧭 綜合市場位階與交易決策建議**：明確判斷目前處於多頭、修正波或主跌段，給出具體建議現金/持股比例、反彈空或避險策略、下一交易日關鍵觀察點。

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
        🕒 系統最後更新時間：<strong>{update_time_str}</strong>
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

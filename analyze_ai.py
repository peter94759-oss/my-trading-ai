import os
import json
from datetime import datetime
from google import genai
from fetch_data import get_technical_data, get_macro_and_chips, get_industry_news

def run_pipeline():
    # 1. 收集所有數據
    tech_data = get_technical_data()
    macro_chips = get_macro_and_chips()
    news_data = get_industry_news()
    
    # 2. 組裝您的專屬交易決策 Prompt
    prompt = f"""
    你是一位頂尖的總體經濟與量化交易分析師。請根據以下今日最新市場數據，並嚴格對照我的「五大維度交易框架」進行深度分析：
    
    【我的核心觀察框架】
    (一) 產業面（最主要因素）：關注AI基建是否放緩、中美晶片管制、伺服器庫存積壓與降價、雲端業者整併。
    (二) 貨幣政策面：關注FED利率路徑、核心CPI是否黏著、非農就業是否疲弱、WTI原油是否跌破70美元（70美元以下為4-B大反彈依據）。
    (三) 總體經濟面：關注景氣衰退領先訊號（原物料走勢、美債殖利率做頭、股跌債漲、台灣PMI與未來六個月展望）。
    (四) 技術分析面：關注美台股與AI指標股是否打破「頭頭高底底高」、月KD是否向下/背離、季線與半年線是否死亡交叉、是否處於【4】-(a)下跌波。
    (五) 籌碼供需面：關注美股解禁潮與IPO供給壓力、台股外資現貨買賣超、期貨未平倉空單與台幣匯率貶值壓力。

    【今日即時市場數據】
    1. 技術面指標：{json.dumps(tech_data, ensure_ascii=False)}
    2. 總經與台股籌碼：{json.dumps(macro_chips, ensure_ascii=False)}
    3. 最新產業與供需新聞：\n{news_data}

    【輸出要求】
    請給出：
    1. 五大維度的各自狀態評估與多空分數（-5極空 到 +5極多）。
    2. 綜合市場位階判斷（目前處於多頭、修正波、還是主跌段）。
    3. 具體的交易決策建議（建議現金/持股比例、做多或避險策略、關鍵觀察點位）。
    請直接輸出一段完整、具備現代暗黑金融風格（Dark Mode）的 HTML 網頁原始碼（包含 CSS 樣式卡片排版），不要包含 ```html 標記。
    """

    # 3. 呼叫 Google Gemini API
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    response = client.models.generate_content(
        model="gemini-3.8-flash",
        contents=prompt,
    )
    
    # 4. 儲存成網頁檔案 index.html
    html_content = response.text.replace("```html", "").replace("```", "")
    with open("index.html", "w", encoding="utf-8") as f:
        f.write(html_content)
    print(f"[{datetime.now()}] 決策戰情網頁更新完成！")

if __name__ == "__main__":
    run_pipeline()

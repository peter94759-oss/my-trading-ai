import os
import json
import time
import html
from datetime import datetime, timezone, timedelta
from google import genai
from google.genai import types
from tavily import TavilyClient
from fetch_data import get_technical_data, get_macro_and_chips, get_industry_news, get_youtube_channel_latest

MARKET_CALENDAR = {
    "2026-12-16": "【台股】台指期月結算日；【4】-(a)出現爆量破底翻(低點34847、收36866)十大初步落底訊號。",
    "2026-12-17": "【美股】初領失業救濟金、PMI 公布；觀察台股大盤與OTC是否出現第2根帶量長紅確認K。",
    "2026-12-18": "【美股/台股】美股Q4四巫日、富時權重調整；週五起20日均線開始扣低，觀察多方表態。",
    "2026-12-24": "【美股】平安夜提前收盤（美東 13:00／台灣隔日 02:00 收盤）。",
    "2026-12-25": "【休市】台股休市（行憲紀念日）、美股全日休市（聖誕節）。",
    "2026-12-30": "【結算】富時臺灣指數、新加坡指數等海外期貨結算日。",
    "2026-12-31": "【封關】年底封關前後交割與跨年部位調整。",
    "2027-01-01": "【休市】台股、美股皆全日休市（元旦假期）。",
    "2027-01-04": "【開盤】2027 年台股元旦後首個交易日。",
    "2027-01-14": "【台股重磅】台積電（2330）2026 Q4 法說會（聚焦 2027 資本支出與 AI 財測）。",
    "2027-01-18": "【休市】美股全日休市（馬丁路德金恩紀念日）。",
    "2027-01-20": "【台股】1 月份台指期月結算日。",
    "2027-01-27": "【美股】2027 首次 FOMC 利率決議（台灣 1/28 凌晨 03:00 公布）。",
    "2027-02-01": "【台股封關】金馬年台股農曆春節前最後交易日（2/4～2/10 休市，2/11 開紅盤）。",
    "2027-03-17": "【美股/台股】FOMC 利率決議（含點陣圖）；同日台指期月結算。",
    "2027-03-19": "【美股】美股第一季四巫日。",
    "2027-04-28": "【美股】FOMC 利率決議。",
    "2027-06-09": "【休市/美股】台股端午節休市；美股 FOMC 利率決議。",
    "2027-07-28": "【美股】FOMC 利率決議。",
    "2027-09-15": "【休市/美股】台股中秋節休市；美股 FOMC 利率決議。",
    "2027-11-17": "【美股/台股】FOMC 利率決議；同日台指期月結算。",
    "2027-12-30": "【台股封關】2027 年台股國曆年終封關日。"
}

def get_3day_calendar(now_tw):
    weekdays_zh = ["一", "二", "三", "四", "五", "六", "日"]
    labels = ["今日", "明天", "後天"]
    res_list = []
    for i in range(3):
        dt = now_tw + timedelta(days=i)
        d_str = dt.strftime("%Y-%m-%d")
        disp = f"{dt.strftime('%Y/%m/%d')}（{weekdays_zh[dt.weekday()]}）"
        ev = MARKET_CALENDAR.get(d_str, "無預設休市或結算（留意美股總經數據與法說會動態）")
        res_list.append(f"【{labels[i]}】{disp}：{ev}")
    return "\n".join(res_list)

def load_user_notes():
    if os.path.exists("my_notes.txt"):
        with open("my_notes.txt", "r", encoding="utf-8") as f:
            return f.read().strip()
    return "無額外主觀筆記"

def score_badge(score):
    s = float(score)
    if s <= -2:
        return f'<span class="badge bear">🔴 空方 ({s:+.1f})</span>', "#f85149"
    elif s >= 2:
        return f'<span class="badge bull">🟢 多方 ({s:+.1f})</span>', "#3fb950"
    return f'<span class="badge neut">🟡 轉折/中性 ({s:+.1f})</span>', "#d29922"

def render_dashboard(data, update_time_str):
    with open("template.html", "r", encoding="utf-8") as f:
        tpl = f.read()

    overall = data.get("overall_decision", {})
    cal_html = "".join([
        f'<div class="cal-item"><div class="cal-tag">{html.escape(str(c.get("day_label","")))} · {html.escape(str(c.get("date","")))}</div>'
        f'<div class="cal-event">{html.escape(str(c.get("event","")))}</div>'
        f'<div class="cal-tip">💡 {html.escape(str(c.get("action_tip","")))}</div></div>'
        for c in data.get("calendar_3days", [])
    ])

    news_rows = ""
    for n in data.get("major_news_impact", []):
        tag = str(n.get("sentiment", "中性"))
        cls = "bear" if "空" in tag else ("bull" if "多" in tag else "neut")
        us_s, tw_s = float(n.get("us_score", 0)), float(n.get("tw_score", 0))
        news_rows += (
            f'<tr><td><strong>{html.escape(str(n.get("title","")))}</strong><br>'
            f'<span class="sub-text">{html.escape(str(n.get("impact_targets","")))}</span></td>'
            f'<td><span class="badge {cls}">{html.escape(tag)}</span></td>'
            f'<td class="num-col {"txt-bear" if us_s<0 else "txt-bull"}">{us_s:+.1f}</td>'
            f'<td class="num-col {"txt-bear" if tw_s<0 else "txt-bull"}">{tw_s:+.1f}</td></tr>'
        )

    levels_html = "".join([
        f'<div class="level-box"><div class="level-title">{html.escape(str(lv.get("target","")))}</div>'
        f'<div class="level-status">{html.escape(str(lv.get("status","")))}</div>'
        f'<div class="sub-text">{html.escape(str(lv.get("detail","")))}</div></div>'
        for lv in data.get("key_levels_check", [])
    ])

    dims_html = ""
    for d in data.get("five_dimensions", []):
        sc = float(d.get("score", 0))
        badge, color = score_badge(sc)
        pct = min(100, max(5, int((sc + 5) / 10 * 100)))
        dims_html += (
            f'<div class="dim-card"><div class="dim-header"><span class="dim-name">{html.escape(str(d.get("name","")))}</span>{badge}</div>'
            f'<div class="progress-bg"><div class="progress-fill" style="width:{pct}%; background:{color};"></div></div>'
            f'<div class="dim-desc">{html.escape(str(d.get("analysis","")))}</div></div>'
        )

    stance = str(overall.get("market_stance", "轉折觀察"))
    stance_cls = "bear" if ("空" in stance or "跌" in stance) else ("bull" if "多" in stance else "neut")

    mapping = {
        "__UPDATE_TIME__": html.escape(update_time_str),
        "__STANCE_CLS__": stance_cls,
        "__STANCE__": html.escape(stance),
        "__TOTAL_SCORE__": html.escape(str(overall.get("total_score", "0"))),
        "__POSITION_SIZING__": html.escape(str(overall.get("position_sizing", ""))),
        "__WAVE_STAGE__": html.escape(str(overall.get("wave_stage", ""))),
        "__ACTION_PLAN__": html.escape(str(overall.get("action_plan", ""))),
        "__CALENDAR_HTML__": cal_html,
        "__NEWS_ROWS__": news_rows,
        "__LEVELS_HTML__": levels_html,
        "__DIMS_HTML__": dims_html,
    }
    for k, v in mapping.items():
        tpl = tpl.replace(k, v)
    return tpl

def run_pipeline():
    now_tw = datetime.now(timezone(timedelta(hours=8)))
    update_time_str = now_tw.strftime("%Y-%m-%d %H:%M:%S (台灣時間)")

    prompt = f"""
    你是專業總經與波浪量化分析師。請綜合以下數據與【紀律的投資者(@rockefellerliu1768)最新分析框架】，產出今日盤前交易決策 JSON：

    【核心轉折框架與確認訊號（最高優先級）】
    1. 產業面轉折：NVDA 允許亞馬遜延後近一年付款並提供融資擔保（AI降準），Anthropic 補貼資料中心利息（AI降息），化解 Neocloud 資金斷鏈危機。
    2. 波浪位階：【4】-(a) 走5-3-5鋸齒型修正已出現十大初步落底訊號（爆量吞噬長下影、跌破35442後收36866破底翻、RSI/MACD/+DI背離前兆、週KD進入20低檔、融資減幅36%大於大盤、美元/台幣週線ADX達63~66極端鈍化即將反轉），準備進入 16~21 週【4】-(b) 大反彈逃命波。
    3. 八大加碼確認訊號（金字塔加碼法）：(1)大盤與OTC第2根帶量長紅確認K、(2)日KD交叉向上、(3)守穩破底翻支撐 35,442（跌破則失敗）、(4)帶量突破20日均線且台幣升破20日線、(5)突破下降壓力線、(6)週KD交叉向上、(7)美元回貶台幣回升、(8)費半/日經/南韓同步站上20日線。
    4. 波段操作策略：短線先測前低壓力 37,837 與 10日/20日線；因季線與半年線仍下彎、上方套牢賣壓重，採取「逢壓力先賣一趟、量縮回檔守穩 35,442 再買回」的區間波段操作。

    【頻道最新影片動態】\n{get_youtube_channel_latest()}
    【使用者筆記】\n{load_user_notes()}
    【未來3日行事曆】\n{get_3day_calendar(now_tw)}
    【技術面數據】\n{json.dumps(get_technical_data(), ensure_ascii=False)}
    【總經與籌碼】\n{json.dumps(get_macro_and_chips(), ensure_ascii=False)}
    【近48小時新聞】\n{get_industry_news()}

    請嚴格輸出純 JSON（繁體中文），結構如下：
    {{
      "overall_decision": {{
        "market_stance": "例如：🟡 初步落底轉折 / 區間偏多操作",
        "total_score": 1.5,
        "position_sizing": "持股 30%~40% / 依確認訊號金字塔加碼",
        "wave_stage": "【4】-(a) 初步落底 ➔ 醞釀【4】-(b) 大反彈",
        "action_plan": "結合 35,442 防守位、37,837 壓力測試與八大確認訊號的具體操作建議"
      }},
      "calendar_3days": [
        {{"day_label": "今日", "date": "YYYY/MM/DD (週X)", "event": "事件", "action_tip": "風控提醒"}},
        {{"day_label": "明天", "date": "YYYY/MM/DD (週X)", "event": "事件", "action_tip": "風控提醒"}},
        {{"day_label": "後天", "date": "YYYY/MM/DD (週X)", "event": "事件", "action_tip": "風控提醒"}}
      ],
      "major_news_impact": [
        {{"title": "新聞事件摘要", "sentiment": "重大利多 或 重大利空 或 中性觀望", "us_score": 3.5, "tw_score": 3.0, "impact_targets": "受影響美台股標的"}}
      ],
      "key_levels_check": [
        {{"target": "台股破底翻支撐 35,442 / 壓力 37,837", "status": "守穩破底翻 / 測試確認K", "detail": "現價與20日均線扣低進度"}},
        {{"target": "八大確認訊號達成度", "status": "初步訊號成立 / 待確認", "detail": "觀察第2根長紅K、日KD金叉與台幣升值動向"}}
      ],
      "five_dimensions": [
        {{"name": "(一) 產業面（AI央行放水轉折）", "score": 2.5, "analysis": "分析說明"}},
        {{"name": "(二) 貨幣政策面", "score": -1.5, "analysis": "分析說明"}},
        {{"name": "(三) 總體經濟面", "score": -1.0, "analysis": "分析說明"}},
        {{"name": "(四) 技術分析面（535修正與破底翻）", "score": 2.0, "analysis": "分析說明"}},
        {{"name": "(五) 籌碼供需面（融資大減與ADX極端值）", "score": 1.5, "analysis": "分析說明"}}
      ]
    }}
    """

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    response = None
    for model_name in ["gemini-3.8-flash", "gemini-2.5-flash", "gemini-2.5-pro"]:
        for attempt in range(3):
            try:
                print(f"呼叫 {model_name} (第 {attempt + 1} 次)...")
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(response_mime_type="application/json")
                )
                break
            except Exception as e:
                print(f"{model_name} 異常: {e}")
                time.sleep(10)
        if response:
            break

    if not response:
        raise RuntimeError("所有備援模型皆暫時無法連線")

    parsed_data = json.loads(response.text.strip().replace("```json", "").replace("```", ""))
    html_content = render_dashboard(parsed_data, update_time_str)

    with open("index.html", "w", encoding="utf-8") as f:
        f.write(html_content)
    print(f"[{update_time_str}] 戰情網頁更新完成！")

if __name__ == "__main__":
    run_pipeline()

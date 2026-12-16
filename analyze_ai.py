import os
import json
import time
import html
from datetime import datetime, timezone, timedelta
from google import genai
from google.genai import types
from tavily import TavilyClient
from fetch_data import get_technical_data, get_macro_and_chips, get_industry_news

MARKET_CALENDAR = {
    "2026-12-16": "【台股】台指期月結算日（盤面震盪大，留意結算後籌碼與夜盤反應）。",
    "2026-12-17": "【美股】留意美股盤前/盤中總經數據發布（初領失業救濟金、PMI 等）。",
    "2026-12-18": "【美股/台股】美股第四季四巫日（衍生品大結算）、富時指數權重調整盤後生效；技術面第 13 轉折日觀察。",
    "2026-12-23": "【技術轉折】波浪時間轉折觀察窗口（快則 12/23-24 落底觀察）。",
    "2026-12-24": "【美股】平安夜提前收盤（美東 13:00／台灣隔日 02:00 收盤）；週選擇權到期日留意。",
    "2026-12-25": "【休市】台股休市（行憲紀念日）、美股全日休市（聖誕節）。",
    "2026-12-30": "【結算】海外指數期貨／商品結算日（富時臺灣指數、新加坡指數等最後交易/結算排程）。",
    "2026-12-31": "【封關】年底封關前後交割與跨年部位調整（流動性較薄）；波浪時間轉折最終落底觀察窗口。",
    "2027-01-01": "【休市】台股、美股皆全日休市（元旦假期）。",
    "2027-01-04": "【開盤】2027 年台股元旦後首個交易日（留意法人開年佈局動向）。",
    "2027-01-08": "【台股/美股】台積電公布 2026 年 12 月營收；美股留意 12 月非農就業報告公布。",
    "2027-01-14": "【台股重磅】台積電（2330）2026 Q4 法說會（市場聚焦 2027 資本支出、2奈米進度與 AI 需求財測）。",
    "2027-01-18": "【休市】美股全日休市（馬丁路德金恩紀念日 MLK Jr. Day）。",
    "2027-01-20": "【台股】1 月份台指期月結算日（留意農曆年前外資期貨避險部位變化）。",
    "2027-01-26": "【美股】聯準會（Fed）2027 年首次 FOMC 利率決策會議第一天。",
    "2027-01-27": "【美股】FOMC 會議第二天（台灣時間 1/28 凌晨 03:00 公布利率決議與記者會）。",
    "2027-01-28": "【美股/台股】消化 FOMC 利率決議結果；進入台股春節封關前最後三個交易日。",
    "2027-02-01": "【台股封關】金馬年台股農曆春節前最後交易日（13:30 收盤後封關）。",
    "2027-02-04": "【台股休市】農曆春節連假休市開始（休市至 2/10，期間美股照常交易）。",
    "2027-02-11": "【台股開紅盤】金羊年新春開紅盤日（補反映春節期間美股與費半累計漲跌幅）。",
    "2027-02-15": "【休市】美股全日休市（總統日 Presidents Day）。",
    "2027-02-17": "【台股】2 月份台指期月結算日。",
    "2027-03-01": "【休市】台股休市（和平紀念日補假）。",
    "2027-03-15": "【美股】美股進入夏令時間（台灣時間 21:30 開盤、翌日 04:00 收盤）。",
    "2027-03-17": "【美股/台股】FOMC 利率決議（含點陣圖，台灣 3/18 凌晨 02:00 公布）；同日台指期月結算。",
    "2027-03-19": "【美股】美股第一季四巫日（Quadruple Witching 衍生品大結算）。",
    "2027-03-26": "【休市】美股全日休市（耶穌受難日 Good Friday）。",
    "2027-04-05": "【休市】台股清明節與兒童節連假休市（4/5～4/6 休市，4/7 恢復交易）。",
    "2027-04-21": "【台股】4 月份台指期月結算日。",
    "2027-04-28": "【美股】FOMC 利率決議（台灣 4/29 凌晨 02:00 公布）。",
    "2027-04-30": "【休市】台股休市（勞動節補假）。",
    "2027-05-19": "【台股】5 月份台指期月結算日。",
    "2027-05-31": "【休市】美股全日休市（陣亡將士紀念日 Memorial Day）。",
    "2027-06-09": "【休市/美股】台股休市（端午節）；美股同日為 FOMC 利率決議（台灣 6/10 凌晨 02:00 公布）。",
    "2027-06-16": "【台股】6 月份台指期月結算日。",
    "2027-06-18": "【美股/休市】美股全日休市（六月節 Juneteenth）；美股第二季四巫日相關期權提前結算。",
    "2027-07-05": "【休市】美股全日休市（獨立紀念日補休）。",
    "2027-07-21": "【台股】7 月份台指期月結算日。",
    "2027-07-28": "【美股】FOMC 利率決議（台灣 7/29 凌晨 02:00 公布）。",
    "2027-08-18": "【台股】8 月份台指期月結算日。",
    "2027-09-06": "【休市】美股全日休市（勞動節 Labor Day）。",
    "2027-09-15": "【休市/美股】台股休市（中秋節）；美股同日為 FOMC 利率決議（台灣 9/16 凌晨 02:00 公布）。",
    "2027-09-17": "【美股】美股第三季四巫日（Quadruple Witching）。",
    "2027-09-28": "【休市】台股休市（教師節）。",
    "2027-10-11": "【休市】台股休市（國慶日補假）。",
    "2027-10-20": "【台股】10 月份台指期月結算日。",
    "2027-10-25": "【休市】台股休市（臺灣光復節）。",
    "2027-10-27": "【美股】FOMC 貨幣政策策略會議。",
    "2027-11-08": "【美股】美股恢復冬令標準時間（台灣時間 22:30 開盤、翌日 05:00 收盤）。",
    "2027-11-17": "【美股/台股】FOMC 利率決議（台灣 11/18 凌晨 03:00 公布）；同日台指期月結算。",
    "2027-11-25": "【休市】美股全日休市（感恩節）。",
    "2027-11-26": "【美股】感恩節翌日半日市（美東 13:00／台灣 11/27 02:00 提前收盤）。",
    "2027-12-15": "【台股】12 月份台指期月結算日。",
    "2027-12-17": "【美股】美股第四季四巫日（Quadruple Witching）。",
    "2027-12-24": "【休市】台股休市（行憲紀念日補假）、美股全日休市（聖誕節補休）。",
    "2027-12-30": "【台股封關】2027 年台股國曆年終封關日。",
    "2027-12-31": "【休市】台股休市（2028 年元旦補假）。"
}

def get_3day_calendar_and_events(now_tw):
    weekdays_zh = ["一", "二", "三", "四", "五", "六", "日"]
    labels = ["今日", "明天", "後天"]
    calendar_summary = []
    date_strings = []

    for i in range(3):
        target_dt = now_tw + timedelta(days=i)
        date_str = target_dt.strftime("%Y-%m-%d")
        display_date = f"{target_dt.strftime('%Y/%m/%d')}（{weekdays_zh[target_dt.weekday()]}）"
        date_strings.append(date_str)
        event_desc = MARKET_CALENDAR.get(date_str, "無預設重大休市或結算排程（請留意動態財經日程）")
        calendar_summary.append(f"【{labels[i]}】{display_date}：{event_desc}")

    dynamic_events = ""
    try:
        tavily = TavilyClient(api_key=os.environ["TAVILY_API_KEY"])
        q = f"US economic calendar CPI PPI NFP earnings Taiwan stock investor conference {' '.join(date_strings)}"
        res = tavily.search(query=q, search_depth="basic", max_results=4)
        snippets = [f"- {r['title']}: {r['content'][:150]}..." for r in res.get('results', [])]
        dynamic_events = "\n".join(snippets)
    except Exception as e:
        dynamic_events = f"動態行事曆抓取略過 ({e})"

    return "\n".join(calendar_summary) + "\n\n【網路自動偵測未來 3 日財經日程】\n" + dynamic_events

def load_user_notes():
    if os.path.exists("my_notes.txt"):
        with open("my_notes.txt", "r", encoding="utf-8") as f:
            return f.read().strip()
    return "無額外主觀筆記"

def score_badge(score):
    try:
        s = float(score)
    except Exception:
        s = 0.0
    if s <= -2:
        return f'<span class="badge bear">🔴 空方 ({s:+.1f})</span>', "#f85149"
    elif s >= 2:
        return f'<span class="badge bull">🟢 多方 ({s:+.1f})</span>', "#3fb950"
    else:
        return f'<span class="badge neut">🟡 震盪/中性 ({s:+.1f})</span>', "#d29922"

def render_fixed_dashboard(data, update_time_str):
    with open("template.html", "r", encoding="utf-8") as f:
        tpl = f.read()

    overall = data.get("overall_decision", {})
    cal_list = data.get("calendar_3days", [])
    news_list = data.get("major_news_impact", [])
    key_levels = data.get("key_levels_check", [])
    dims = data.get("five_dimensions", [])

    cal_html = ""
    for item in cal_list:
        d_lbl = html.escape(str(item.get("day_label", "")))
        d_str = html.escape(str(item.get("date", "")))
        ev = html.escape(str(item.get("event", "")))
        tip = html.escape(str(item.get("action_tip", "")))
        cal_html += f'<div class="cal-item"><div class="cal-tag">{d_lbl} · {d_str}</div><div class="cal-event">{ev}</div><div class="cal-tip">💡 提醒：{tip}</div></div>\n'

    news_rows = ""
    for n in news_list:
        tag = str(n.get("sentiment", "中性"))
        tag_cls = "bear" if "空" in tag else ("bull" if "多" in tag else "neut")
        try:
            us_s = float(n.get("us_score", 0))
        except Exception:
            us_s = 0.0
        try:
            tw_s = float(n.get("tw_score", 0))
        except Exception:
            tw_s = 0.0
        title_esc = html.escape(str(n.get("title", "")))
        imp_esc = html.escape(str(n.get("impact_targets", "")))
        tag_esc = html.escape(tag)
        us_cls = "txt-bear" if us_s < 0 else "txt-bull"
        tw_cls = "txt-bear" if tw_s < 0 else "txt-bull"
        news_rows += f'<tr><td><strong>{title_esc}</strong><br><span class="sub-text">{imp_esc}</span></td><td><span class="badge {tag_cls}">{tag_esc}</span></td><td class="num-col {us_cls}">{us_s:+.1f}</td><td class="num-col {tw_cls}">{tw_s:+.1f}</td></tr>\n'

    levels_html = ""
    for lv in key_levels:
        t_esc = html.escape(str(lv.get("target", "")))
        s_esc = html.escape(str(lv.get("status", "")))
        d_esc = html.escape(str(lv.get("detail", "")))
        levels_html += f'<div class="level-box"><div class="level-title">{t_esc}</div><div class="level-status">{s_esc}</div><div class="sub-text">{d_esc}</div></div>\n'

    dims_html = ""
    for d in dims:
        try:
            sc = float(d.get("score", 0))
        except Exception:
            sc = 0.0
        badge_html, bar_color = score_badge(sc)
        pct = min(100, max(5, int((sc + 5) / 10 * 100)))
        n_esc = html.escape(str(d.get("name", "")))
        a_esc = html.escape(str(d.get("analysis", "")))
        dims_html += f'<div class="dim-card"><div class="dim-header"><span class="dim-name">{n_esc}</span>{badge_html}</div><div class="progress-bg"><div class="progress-fill" style="width:{pct}%; background:{bar_color};"></div></div><div class="dim-desc">{a_esc}</div></div>\n'

    stance = str(overall.get("market_stance", "謹慎觀望"))
    stance_cls = "bear" if ("空" in stance or "跌" in stance or "避險" in stance) else ("bull" if "多" in stance else "neut")

    replacements = {
        "__UPDATE_TIME__": html.escape(update_time_str),
        "__STANCE_CLS__": stance_cls,
        "__STANCE__": html.escape(stance),
        "__TOTAL_SCORE__": html.escape(str(overall.get("total_score", "N/A"))),
        "__POSITION_SIZING__": html.escape(str(overall.get("position_sizing", "N/A"))),
        "__WAVE_STAGE__": html.escape(str(overall.get("wave_stage", "N/A"))),
        "__ACTION_PLAN__": html.escape(str(overall.get("action_plan", ""))),
        "__CALENDAR_HTML__": cal_html,
        "__NEWS_ROWS__": news_rows,
        "__LEVELS_HTML__": levels_html,
        "__DIMS_HTML__": dims_html,
    }
    for k, v in replacements.items():
        tpl = tpl.replace(k, v)
    return tpl

def run_pipeline():
    tw_tz = timezone(timedelta(hours=8))
    now_tw = datetime.now(tw_tz)
    update_time_str = now_tw.strftime("%Y-%m-%d %H:%M:%S (台灣時間)")

    calendar_3d = get_3day_calendar_and_events(now_tw)
    tech_data = get_technical_data()
    macro_chips = get_macro_and_chips()
    news_data = get_industry_news()
    user_notes = load_user_notes()
    
    prompt = f"""
    你是一位頂尖的總體經濟與量化交易分析師。請根據以下最新市場數據、近48小時全球重大新聞、未來3日台美股行事曆，並高度重視【我的最新盤前/盤後核心筆記與關鍵點位】，對照「五大維度交易框架」進行深度分析。

    【我的最新盤前/盤後核心筆記與關鍵點位（最高優先級參考）】
    {user_notes}

    【📅 未來 3 日台美股重點行事曆】
    {calendar_3d}

    【我的五大維度觀察框架】
    (一) 產業面（最主要因素）：AI基建是否放緩、中美晶片管制、伺服器庫存積壓與降價、AI資料中心用電稅政策、雲端業者整併。
    (二) 貨幣政策面：FED升息路徑、核心CPI/核心PPI是否黏著升溫、非農就業是否疲弱、WTI原油是否跌破70美元（70美元以下為4-B大反彈依據）。
    (三) 總體經濟面：景氣衰退領先訊號（原物料走勢、美債殖利率動向、股跌債漲、台灣PMI與未來六個月展望）。
    (四) 技術分析面：美台股與AI指標股（NVDA、TSM）是否領先破底、打破「頭頭高底底高」、月KD向下/背離、季線與半年線死亡交叉、是否處於【4】-(a)下跌波，並追蹤筆記中的關鍵點位與時間轉折日。
    (五) 籌碼供需面：美股解禁潮與IPO供給壓力、台股外資現貨買賣超、外資台指期未平倉淨空單、選擇權P/C Ratio與台幣匯率貶值壓力。

    【今日即時客觀市場數據】
    1. 技術面指標：{json.dumps(tech_data, ensure_ascii=False)}
    2. 總經與台股籌碼：{json.dumps(macro_chips, ensure_ascii=False)}
    3. 近48小時美台股重大新聞雷達：\n{news_data}

    請嚴格輸出符合以下結構的純 JSON 物件（繁體中文）：
    {{
      "overall_decision": {{

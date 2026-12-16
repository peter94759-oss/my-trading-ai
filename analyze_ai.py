```python
import os
import json
import time
import html
from datetime import datetime, timezone, timedelta
from google import genai
from google.genai import types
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

def build_chips_and_opt_html(macro_chips):
    spot = macro_chips.get("三大法人現貨買賣超", {})
    der = macro_chips.get("期權籌碼快報", {})
    fut = der.get("三大法人期貨未平倉", {})
    big = der.get("大額交易人", {})
    ret = der.get("散戶指標", {})
    pc_ratio = der.get("PC_Ratio", "N/A")
    twd = macro_chips.get("台幣匯率", "N/A")

    def color_cls(val_str):
        s = str(val_str)
        if "-" in s:
            return "txt-bear"
        elif "+" in s:
            return "txt-bull"
        return ""

    items = [
        ("外資現貨買賣超", spot.get("外資", "N/A")),
        ("投信現貨買賣超", spot.get("投信", "N/A")),
        ("自營商現貨", spot.get("自營商", "N/A")),
        ("三大法人現貨合計", spot.get("合計", "N/A")),
        ("外資台指期未平倉", fut.get("外資", "N/A")),
        ("投信台指期未平倉", fut.get("投信", "N/A")),
        ("三大法人期貨合計", fut.get("合計", "N/A")),
        ("選擇權 P/C Ratio", pc_ratio),
        ("前五大交易人淨部位", big.get("前五大", "N/A")),
        ("前十大交易人淨部位", big.get("前十大", "N/A")),
        ("小台散戶指標", ret.get("小台散戶指標", "N/A")),
        ("微台散戶指標 / 匯率", f"{ret.get('微台散戶指標', 'N/A')} / {twd}")
    ]
    grid_html = '<div class="chips-grid">' + "".join([
        f'<div class="chip-box"><div class="chip-lbl">{lbl}</div><div class="chip-num {color_cls(val)}">{html.escape(str(val))}</div></div>'
        for lbl, val in items
    ]) + '</div>'

    seq = der.get("選擇權未平倉序列", [])
    if not seq:
        opt_html = '<div class="sub-text" style="padding:12px; background:var(--bg); border-radius:8px;">暫無最新選擇權履約價序列資料（可能為休市或資料更新中）</div>'
    else:
        max_oi = max([max(x["call_oi"], x["put_oi"]) for x in seq] +)
        rows = ""
        for x in seq:
            c_pct = int(x["call_oi"] / max_oi * 92)
            p_pct = int(x["put_oi"] / max_oi * 92)
            hl = "row-highlight" if (x["is_max_call"] or x["is_max_put"]) else ""
            c_tag = '<span class="max-tag-call">壓</span>' if x["is_max_call"] else ""
            p_tag = '<span class="max-tag-put">支</span>' if x["is_max_put"] else ""
            rows += (
                f'<div class="opt-row {hl}">'
                f'<div class="opt-call-cell"><div class="opt-call-bar" style="width:{c_pct}%;"></div>{c_tag}<span class="opt-val">{x["call_oi"]:,}</span></div>'
                f'<div class="opt-strike">{x["strike"]}</div>'
                f'<div class="opt-put-cell"><div class="opt-put-bar" style="width:{p_pct}%;"></div><span class="opt-val">{x["put_oi"]:,}</span>{p_tag}</div>'
                f'</div>'
            )
        opt_html = (
            '<div class="opt-chart">'
            '<div class="opt-header"><div>Call 買權未平倉 (壓力)</div><div>履約價</div><div>Put 賣權未平倉 (支撐)</div></div>'
            f'{rows}</div>'
        )
    return grid_html, opt_html

def render_dashboard(data, macro_chips, update_time_str):
    with open("template.html", "r", encoding="utf-8") as f:
        tpl = f.read()

    chips_card_html, opt_chart_html = build_chips_and_opt_html(macro_chips)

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
        "__CHIPS_CARD_HTML__": chips_card_html,
        "__OPT_CHART_HTML__": opt_chart_html,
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

    tech_data = get_technical_data()
    macro_chips = get_macro_and_chips()
    news_data = get_industry_news()
    yt_latest = get_youtube_channel_latest()
    user_notes = load_user_notes()
    cal_3d = get_3day_calendar(now_tw)

    prompt_parts = [
        "你是專業總經與波浪量化分析師。請綜合以下數據與【紀律的投資者(@rockefellerliu1768)最新分析框架】，產出今日盤前交易決策 JSON。",
        "【核心轉折框架】1.產業面：NVDA允許亞馬遜延後付款並提供融資擔保(AI降準)，Anthropic補貼資料中心利息(AI降息)，化解Neocloud資金斷鏈危機。",
        "2.波浪位階：【4】-(a)走5-3-5鋸齒型修正已出現十大初步落底訊號(爆量吞噬長下影、跌破35442後收36866破底翻、RSI/MACD/+DI背離前兆、週KD進入20低檔、融資減幅36%大於大盤、美元/台幣週線ADX達63~66極端鈍化)，準備進入16~21週【4】-(b)大反彈逃命波。",
        "3.八大加碼確認訊號(金字塔加碼法)：(1)大盤與OTC第2根帶量長紅確認K、(2)日KD交叉向上、(3)守穩破底翻支撐35,442(跌破則失敗)、(4)帶量突破20日均線且台幣升破20日線、(5)突破下降壓力線、(6)週KD交叉向上、(7)美元回貶台幣回升、(8)費半/日經/南韓同步站上20日線。",
        "4.籌碼結構解讀：請整合外資/投信期貨對作、大額交易人(前五大/前十大)淨部位、小台與微台散戶指標、PC Ratio與選擇權最大未平倉履約價(Call壓力 vs Put支撐)。",
        f"【頻道最新影片動態】\n{yt_latest}",
        f"【使用者筆記】\n{user_notes}",
        f"【未來3日行事曆】\n{cal_3d}",
        f"【技術面數據】\n{json.dumps(tech_data, ensure_ascii=False)}",
        f"【總經與完整盤後籌碼快報】\n{json.dumps(macro_chips, ensure_ascii=False)}",
        f"【近48小時新聞】\n{news_data}",
"請嚴格輸出純 JSON（繁體中文），包含以下 5 個鍵值：overall_decision (含 market_stance, total_score, position_sizing, wave_stage, action_plan)、calendar_3days (陣列3筆，含 day_label, date, event, action_tip)、major_news_impact (陣列3~5筆，含 title, sentiment, us_score, tw_score, impact_targets)、key_levels_check (陣列2~3筆，含 target, status, detail)、five_dimensions (陣列5筆，含 name, score, analysis)。"
]
prompt = "\n\n".join(prompt_parts)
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
parsed_data = json.loads(response.text.strip().replace("json", "").replace("", ""))
html_content = render_dashboard(parsed_data, macro_chips, update_time_str)
with open("index.html", "w", encoding="utf-8") as f:
f.write(html_content)
print(f"[{update_time_str}] 戰情網頁更新完成！")
if name == "main":
run_pipeline()

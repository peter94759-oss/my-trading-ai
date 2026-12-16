import os
import json
import time
import html
from datetime import datetime, timezone, timedelta
from google import genai
from google.genai import types
from fetch_data import get_technical_data, get_macro_and_chips, get_industry_news, get_youtube_channel_latest

SPECIAL_EVENTS = {
    "2026-12-17": "【美股】初領失業救濟金、PMI 公布；觀察台股大盤與OTC第2根帶量長紅確認K。",
    "2026-12-18": "【美股/台股】美股Q4四巫日、富時權重調整；20日均線開始扣低。",
    "2026-12-24": "【美股】平安夜提前收盤（美東 13:00／台灣隔日 02:00 收盤）。",
    "2026-12-25": "【休市】台股休市（行憲紀念日）、美股全日休市（聖誕節）。",
    "2026-12-30": "【結算】富時臺灣指數、新加坡指數等海外期貨結算日。",
    "2026-12-31": "【封關】年底封關前後交割與跨年部位調整。",
    "2027-01-01": "【休市】台股、美股皆全日休市（元旦假期）。",
    "2027-01-14": "【台股重磅】台積電（2330）2026 Q4 法說會（聚焦 2027 資本支出與 AI 財測）。",
    "2027-01-18": "【休市】美股全日休市（馬丁路德金恩紀念日）。",
    "2027-01-27": "【美股】2027 首次 FOMC 利率決議（台灣 1/28 凌晨 03:00 公布）。",
    "2027-02-01": "【台股封關】金馬年台股春節封關日（2/4～2/10 休市，2/11 開紅盤）。",
    "2027-03-17": "【美股/台股】FOMC 利率決議（含點陣圖）；同日台指期月結算。",
    "2027-04-28": "【美股】FOMC 利率決議。",
    "2027-06-09": "【休市/美股】台股端午節休市；美股 FOMC 利率決議。",
    "2027-07-28": "【美股】FOMC 利率決議。",
    "2027-09-15": "【休市/美股】台股中秋節休市；美股 FOMC 利率決議。",
    "2027-11-17": "【美股/台股】FOMC 利率決議；同日台指期月結算。",
    "2027-12-30": "【台股封關】2027 年台股國曆年終封關日。"
}

def get_3day_calendar(now_tw):
    wk = ["一", "二", "三", "四", "五", "六", "日"]
    lbl = ["今日", "明天", "後天"]
    out = []
    for i in range(3):
        dt = now_tw + timedelta(days=i)
        ds = dt.strftime("%Y-%m-%d")
        ev = SPECIAL_EVENTS.get(ds)
        if not ev:
            if dt.weekday() == 2 and 15 <= dt.day <= 21:
                ev = "【台股】台指期月結算日（留意結算波動與外資轉倉方向）。"
            elif dt.month in [3, 6, 9, 12] and dt.weekday() == 4 and 15 <= dt.day <= 21:
                ev = "【美股】美股四巫日（Quadruple Witching 衍生品大結算）。"
            else:
                ev = "無預設重大休市或結算（留意美股總經數據與法說會動態）。"
        out.append(f"【{lbl[i]}】{dt.strftime('%Y/%m/%d')}（{wk[dt.weekday()]}）：{ev}")
    return "\n".join(out)

def clamp_score(val):
    try:
        s = float(val)
        if abs(s) > 5.0:
            s = s / 20.0
        return max(-5.0, min(5.0, round(s, 1)))
    except Exception:
        return 0.0

def build_chips_and_opt_html(mc):
    spot = mc.get("三大法人現貨買賣超", {})
    der = mc.get("期權籌碼快報", {})
    fut = der.get("三大法人期貨未平倉", {})
    big = der.get("大額交易人", {})
    ret = der.get("散戶指標", {})
    items = [
        ("外資現貨買賣超", spot.get("外資", "N/A")), ("投信現貨買賣超", spot.get("投信", "N/A")),
        ("自營商現貨", spot.get("自營商", "N/A")), ("三大法人現貨合計", spot.get("合計", "N/A")),
        ("外資台指期未平倉", fut.get("外資", "N/A")), ("投信台指期未平倉", fut.get("投信", "N/A")),
        ("三大法人期貨合計", fut.get("合計", "N/A")), ("選擇權 P/C Ratio", der.get("PC_Ratio", "N/A")),
        ("前五大交易人淨部位", big.get("前五大", "N/A")), ("前十大交易人淨部位", big.get("前十大", "N/A")),
        ("小台散戶指標", ret.get("小台散戶指標", "N/A")), ("微台散戶 / 匯率", f"{ret.get('微台散戶指標', 'N/A')} / {mc.get('台幣匯率', 'N/A')}")
    ]
    grid = '<div class="chips-grid">' + "".join([
        f'<div class="chip-box"><div class="chip-lbl">{k}</div><div class="chip-num {"txt-bear" if "-" in str(v) else ("txt-bull" if "+" in str(v) else "")}">{html.escape(str(v))}</div></div>'
        for k, v in items
    ]) + '</div>'

    seq = der.get("選擇權未平倉序列", [])
    if not seq:
        return grid, '<div class="sub-text" style="padding:12px;background:var(--bg);border-radius:8px;">暫無最新選擇權序列資料（可能為休市或資料更新中）</div>'
    mx = max((max(x["call_oi"], x["put_oi"]) for x in seq), default=1)
    rows = "".join([
        f'<div class="opt-row {"row-highlight" if (x["is_max_call"] or x["is_max_put"]) else ""}">'
        f'<div class="opt-call-cell"><div class="opt-call-bar" style="width:{int(x["call_oi"]/mx*92)}%;"></div>{"<span class=max-tag-call>壓</span>" if x["is_max_call"] else ""}<span class="opt-val">{x["call_oi"]:,}</span></div>'
        f'<div class="opt-strike">{x["strike"]}</div>'
        f'<div class="opt-put-cell"><div class="opt-put-bar" style="width:{int(x["put_oi"]/mx*92)}%;"></div><span class="opt-val">{x["put_oi"]:,}</span>{"<span class=max-tag-put>支</span>" if x["is_max_put"] else ""}</div></div>'
        for x in seq
    ])
    return grid, f'<div class="opt-chart"><div class="opt-header"><div>Call 買權未平倉 (壓力)</div><div>履約價</div><div>Put 賣權未平倉 (支撐)</div></div>{rows}</div>'

def run_pipeline():
    now_tw = datetime.now(timezone(timedelta(hours=8)))
    ts = now_tw.strftime("%Y-%m-%d %H:%M:%S (台灣時間)")
    mc = get_macro_and_chips()
    notes = open("my_notes.txt", encoding="utf-8").read().strip() if os.path.exists("my_notes.txt") else "無"

    prompt = "\n".join([
        "你是專業總經與波浪量化分析師。請整合以下數據與【紀律的投資者(@rockefellerliu1768)最新分析框架】，產出今日盤前決策 JSON：",
        "1.產業面：NVDA允許亞馬遜延後付款並提供融資擔保(AI降準)，Anthropic補貼資料中心利息(AI降息)，化解Neocloud資金斷鏈危機。",
        "2.波浪位階：【4】-(a)走5-3-5鋸齒型修正已出現十大初步落底訊號(爆量吞噬長下影、跌破35442後收36866破底翻、RSI/MACD/+DI背離前兆、週KD進入20低檔、融資減幅36%大於大盤、美元/台幣週線ADX達63~66極端鈍化)，準備進入16~21週【4】-(b)大反彈逃命波。",
        "3.八大加碼確認訊號(金字塔加碼法)：(1)大盤與OTC第2根帶量長紅確認K、(2)日KD交叉向上、(3)守穩破底翻支撐35,442、(4)帶量突破20日均線且台幣升破20日線、(5)突破下降壓力線、(6)週KD交叉向上、(7)美元回貶台幣回升、(8)費半/日經/南韓同步站上20日線。",
        "4.籌碼結構：解讀外資/投信期貨對作、大額交易人(前五大/前十大)淨部位、小台與微台散戶指標、PC Ratio與選擇權最大未平倉履約價(Call壓力 vs Put支撐)。",
        f"頻道最新動態：\n{get_youtube_channel_latest()}",
        f"使用者筆記：\n{notes}",
        f"未來3日行事曆：\n{get_3day_calendar(now_tw)}",
        f"技術面數據：\n{json.dumps(get_technical_data(), ensure_ascii=False)}",
        f"總經與完整籌碼快報：\n{json.dumps(mc, ensure_ascii=False)}",
        f"近48小時新聞：\n{get_industry_news()}",
        "請輸出純 JSON（繁體中文），所有 score 評分（含 total_score、us_score、tw_score 與五大維度 score）必須嚴格限制在 -5.0 到 +5.0 之間的浮點數（例如 +2.5 或 -1.5，絕對不可超過 5.0），並包含 5 個鍵值：overall_decision(含 market_stance, total_score, position_sizing, wave_stage, action_plan)、calendar_3days(陣列3筆，含 day_label, date, event, action_tip)、major_news_impact(陣列3~5筆，含 title, sentiment, us_score, tw_score, impact_targets)、key_levels_check(陣列2~3筆，含 target, status, detail)、five_dimensions(固定5筆：(一) 產業面、(二) 貨幣政策面、(三) 總體經濟面、(四) 技術分析面、(五) 籌碼供需與紀律面，含 name, score, analysis)。"
    ])

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    res = None
    for m in ["gemini-3.8-flash", "gemini-2.5-flash", "gemini-2.5-pro"]:
        for _ in range(3):
            try:
                res = client.models.generate_content(model=m, contents=prompt, config=types.GenerateContentConfig(response_mime_type="application/json"))
                break
            except Exception:
                time.sleep(10)
        if res: break
    if not res: raise RuntimeError("模型連線逾時")

    data = json.loads(res.text.strip().replace("```json", "").replace("```", ""))
    tpl = open("template.html", encoding="utf-8").read()
    chips_html, opt_html = build_chips_and_opt_html(mc)
    ov = data.get("overall_decision", {})
    stance = str(ov.get("market_stance", "轉折觀察"))
    tot_sc = clamp_score(ov.get("total_score", 0))

    cal_html = "".join([f'<div class="cal-item"><div class="cal-tag">{html.escape(str(c.get("day_label","")))} · {html.escape(str(c.get("date","")))}</div><div class="cal-event">{html.escape(str(c.get("event","")))}</div><div class="cal-tip">💡 {html.escape(str(c.get("action_tip","")))}</div></div>' for c in data.get("calendar_3days", [])])
    news_rows = ""
    for n in data.get("major_news_impact", []):
        us_s, tw_s = clamp_score(n.get("us_score", 0)), clamp_score(n.get("tw_score", 0))
        sent = str(n.get("sentiment", ""))
        b_cls = "bear" if "空" in sent else ("bull" if ("多" in sent or "正面" in sent) else "neut")
        news_rows += f'<tr><td><strong>{html.escape(str(n.get("title","")))}</strong><br><span class="sub-text">{html.escape(str(n.get("impact_targets","")))}</span></td><td><span class="badge {b_cls}">{html.escape(sent)}</span></td><td class="num-col {"txt-bear" if us_s<0 else "txt-bull"}">{us_s:+.1f}</td><td class="num-col {"txt-bear" if tw_s<0 else "txt-bull"}">{tw_s:+.1f}</td></tr>'

    lvl_html = "".join([f'<div class="level-box"><div class="level-title">{html.escape(str(l.get("target","")))}</div><div class="level-status">{html.escape(str(l.get("status","")))}</div><div class="sub-text">{html.escape(str(l.get("detail","")))}</div></div>' for l in data.get("key_levels_check", [])])
    dims_html = ""
    for d in data.get("five_dimensions", []):
        sc = clamp_score(d.get("score", 0))
        b_cls = "bear" if sc <= -1.5 else ("bull" if sc >= 1.5 else "neut")
        bar_c = "#f85149" if sc <= -1.5 else ("#3fb950" if sc >= 1.5 else "#d29922")
        pct = min(100, max(5, int((sc + 5) * 10)))
        dims_html += f'<div class="dim-card"><div class="dim-header"><span class="dim-name">{html.escape(str(d.get("name","")))}</span><span class="badge {b_cls}">{sc:+.1f}</span></div><div class="progress-bg"><div class="progress-fill" style="width:{pct}%;background:{bar_c};"></div></div><div class="dim-desc">{html.escape(str(d.get("analysis","")))}</div></div>'

    rep = {
        "__UPDATE_TIME__": html.escape(ts),
        "__STANCE_CLS__": "bear" if ("空" in stance or "跌" in stance) else ("bull" if "多" in stance else "neut"),
        "__STANCE__": html.escape(stance),
        "__TOTAL_SCORE__": f"{tot_sc:+.1f}",
        "__POSITION_SIZING__": html.escape(str(ov.get("position_sizing", ""))),
        "__WAVE_STAGE__": html.escape(str(ov.get("wave_stage", ""))),
        "__ACTION_PLAN__": html.escape(str(ov.get("action_plan", ""))),
        "__CHIPS_CARD_HTML__": chips_html, "__OPT_CHART_HTML__": opt_html,
        "__CALENDAR_HTML__": cal_html, "__NEWS_ROWS__": news_rows,
        "__LEVELS_HTML__": lvl_html, "__DIMS_HTML__": dims_html
    }
    for k, v in rep.items(): tpl = tpl.replace(k, v)
    open("index.html", "w", encoding="utf-8").write(tpl)
    print(f"[{ts}] 戰情網頁更新完成！")

if __name__ == "__main__":
    run_pipeline()

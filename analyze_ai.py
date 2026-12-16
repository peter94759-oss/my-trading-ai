import os
import json
import time
import html
from datetime import datetime, timezone, timedelta
from google import genai
from google.genai import types
from tavily import TavilyClient
from fetch_data import get_technical_data, get_macro_and_chips, get_industry_news

# 2026/12 ~ 2027 全年台股與美股重大行事曆資料庫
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
    """根據 -5 到 +5 分數回傳固定色彩燈號與樣式"""
    try:
        s = float(score)
    except Exception:
        s = 0
    if s <= -2:
        return f'<span class="badge bear">🔴 空方 ({s:+.1f})</span>', "#f85149"
    elif s >= 2:
        return f'<span class="badge bull">🟢 多方 ({s:+.1f})</span>', "#3fb950"
    else:
        return f'<span class="badge neut">🟡 震盪/中性 ({s:+.1f})</span>', "#d29922"

def render_fixed_dashboard(data, update_time_str):
    """固定 HTML/CSS 專業暗黑金融戰情模板（100% 不跑版）"""
    overall = data.get("overall_decision", {})
    cal_list = data.get("calendar_3days", [])
    news_list = data.get("major_news_impact", [])
    key_levels = data.get("key_levels_check", [])
    dims = data.get("five_dimensions", [])

    # 1. 未來 3 日行事曆 HTML
    cal_html = ""
    for item in cal_list:
        cal_html += f"""
        <div class="cal-item">
            <div class="cal-tag">{html.escape(str(item.get('day_label', '')))} · {html.escape(str(item.get('date', '')))}</div>
            <div class="cal-event">{html.escape(str(item.get('event', '')))}</div>
            <div class="cal-tip">💡 提醒：{html.escape(str(item.get('action_tip', '')))}</div>
        </div>
        """

    # 2. 重大新聞衝擊表格 HTML
    news_rows = ""
    for n in news_list:
        tag = str(n.get("sentiment", "中性"))
        tag_cls = "bear" if "空" in tag else ("bull" if "多" in tag else "neut")
        us_s = n.get("us_score", 0)
        tw_s = n.get("tw_score", 0)
        news_rows += f"""
        <tr>
            <td><strong>{html.escape(str(n.get('title', '')))}</strong><br><span class="sub-text">{html.escape(str(n.get('impact_targets', '')))}</span></td>
            <td><span class="badge {tag_cls}">{html.escape(tag)}</span></td>
            <td class="num-col {'txt-bear' if float(us_s)<0 else 'txt-bull'}">{float(us_s):+.1f}</td>
            <td class="num-col {'txt-bear' if float(tw_s)<0 else 'txt-bull'}">{float(tw_s):+.1f}</td>
        </tr>
        """

    # 3. 關鍵點位驗證 HTML
    levels_html = ""
    for lv in key_levels:
        levels_html += f"""
        <div class="level-box">
            <div class="level-title">{html.escape(str(lv.get('target', '')))}</div>
            <div class="level-status">{html.escape(str(lv.get('status', '')))}</div>
            <div class="sub-text">{html.escape(str(lv.get('detail', '')))}</div>
        </div>
        """

    # 4. 五大維度評測 HTML
    dims_html = ""
    for d in dims:
        sc = float(d.get("score", 0))
        badge_html, bar_color = score_badge(sc)
        pct = min(100, max(5, int((sc + 5) / 10 * 100)))
        dims_html += f"""
        <div class="dim-card">
            <div class="dim-header">
                <span class="dim-name">{html.escape(str(d.get('name', '')))}</span>
                {badge_html}
            </div>
            <div class="progress-bg"><div class="progress-fill" style="width:{pct}%; background:{bar_color};"></div></div>
            <div class="dim-desc">{html.escape(str(d.get('analysis', '')))}</div>
        </div>
        """

    stance = str(overall.get("market_stance", "謹慎觀望"))
    stance_cls = "bear" if ("空" in stance or "跌" in stance or "避險" in stance) else ("bull" if "多" in stance else "neut")

    return f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="AI交易戰情室">
<title>AI 五維度盤前交易戰情室</title>
<style>
  :root {{
    --bg: #0d1117; --card: #161b22; --border: #30363d;
    --text: #e6edf3; --sub: #8b949e; --accent: #58a6ff;
    --bear: #f85149; --bear-bg: rgba(248,81,73,0.15);
    --bull: #3fb950; --bull-bg: rgba(63,185,80,0.15);
    --neut: #d29922; --neut-bg: rgba(210,153,34,0.15);
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    background: var(--bg); color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Noto Sans TC", sans-serif;
    line-height: 1.55; padding-bottom: 40px;
  }}
  .top-bar {{
    background: #161b22; border-bottom: 1px solid var(--border);
    padding: 12px 16px; text-align: center; font-size: 13px; color: var(--accent);
    position: sticky; top: 0; z-index: 100; backdrop-filter: blur(8px);
  }}
  .container {{ max-width: 920px; margin: 0 auto; padding: 16px; }}
  .hero-card {{
    background: linear-gradient(145deg, #161b22, #1c2331);
    border: 1px solid var(--border); border-radius: 14px; padding: 20px; margin-bottom: 18px;
  }}
  .hero-top {{ display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px; margin-bottom: 12px; }}
  .hero-title {{ font-size: 20px; font-weight: 700; }}
  .metrics-row {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin: 14px 0; }}
  .metric-pill {{ background: rgba(13,17,23,0.7); border: 1px solid var(--border); border-radius: 10px; padding: 10px; text-align: center; }}
  .metric-label {{ font-size: 12px; color: var(--sub); }}
  .metric-val {{ font-size: 16px; font-weight: 700; margin-top: 2px; color: #fff; }}

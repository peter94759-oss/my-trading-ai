import os
import io
import re
import requests
import pandas as pd
import yfinance as yf
from datetime import datetime, timezone, timedelta

HDR = {"User-Agent": "Mozilla/5.0"}
TAIFEX_V1 = "https://openapi.taifex.com.tw/v1/"


def _to_float(val, default=0.0):
    s = str(val).replace(",", "").strip()
    if s in ("", "-", "--", "nan", "None", "N/A"):
        return default
    try:
        return float(s)
    except Exception:
        return default


def _to_int(val, default=0):
    return int(round(_to_float(val, float(default))))


def _recent_weekdays(tw_dt, days=8):
    out = []
    for i in range(days):
        d = tw_dt - timedelta(days=i)
        if d.weekday() < 5:
            out.append(d)
    return out


def _taifex_csv(endpoint, tw_dt, extra_params=None, days=8):
    url = f"https://www.taifex.com.tw/cht/3/{endpoint}"
    for d in _recent_weekdays(tw_dt, days=days):
        qdate = d.strftime("%Y/%m/%d")
        payload = {"queryStartDate": qdate, "queryEndDate": qdate}
        if extra_params:
            payload.update(extra_params)
        try:
            r = requests.post(url, data=payload, headers=HDR, timeout=25)
            r.raise_for_status()
            text = None
            for enc in ("cp950", "big5", "utf-8-sig", "utf-8"):
                try:
                    text = r.content.decode(enc)
                    break
                except Exception:
                    continue
            if not text or "<html" in text[:300].lower() or "<!doctype" in text[:300].lower():
                continue
            df = pd.read_csv(io.StringIO(text), index_col=False)
            df.columns = [str(c).strip() for c in df.columns]
            if not df.empty:
                return df, qdate
        except Exception:
            continue
    return pd.DataFrame(), None


def _taifex_openapi_df(endpoint, timeout=30):
    r = requests.get(TAIFEX_V1 + endpoint, headers=HDR, timeout=timeout)
    r.raise_for_status()
    txt = r.text.lstrip()
    if txt.startswith("[") or txt.startswith("{"):
        return pd.DataFrame(r.json())
    df = pd.read_csv(io.StringIO(txt), index_col=False)
    df.columns = [str(c).strip() for c in df.columns]
    return df


def _calc_retail_from_taifex(tw_dt, fm_code, contract_kw, fut_id_daily):
    df_c, qd = _taifex_csv("futContractsDateDown", tw_dt, {"commodityId": fm_code})
    df_d, _ = _taifex_csv("futDataDown", tw_dt, {"down_type": "1", "commodity_id": fut_id_daily})
    if df_c.empty or df_d.empty:
        return "N/A"
    sub_c = df_c[df_c.iloc[:, 1].astype(str).str.contains(contract_kw, na=False)] if df_c.shape[1] > 1 else df_c
    if sub_c.empty:
        return "N/A"
    net_col = next((c for c in df_c.columns if "未平倉" in c and "淨額" in c and "口數" in c), None)
    if net_col:
        inet = sum(_to_float(v) for v in sub_c[net_col])
    else:
        l_col = next((c for c in df_c.columns if "多方未平倉口數" in c), None)
        s_col = next((c for c in df_c.columns if "空方未平倉口數" in c), None)
        if not (l_col and s_col):
            return "N/A"
        inet = sum(_to_float(l) - _to_float(s) for l, s in zip(sub_c[l_col], sub_c[s_col]))

    sess_col = next((c for c in df_d.columns if "交易時段" in c or "TradingSession" in c), None)
    exp_col = next((c for c in df_d.columns if "到期月份" in c or "ContractMonth" in c), None)
    oi_col = next((c for c in df_d.columns if "未沖銷" in c or "OpenInterest" in c), None)
    if not oi_col:
        return "N/A"
    d_sub = df_d.copy()
    if sess_col:
        d_sub = d_sub[d_sub[sess_col].astype(str).str.contains(r"一般|日盤|regular|day", case=False, na=False)]
    if exp_col:
        d_sub = d_sub[~d_sub[exp_col].astype(str).str.contains("/", na=False)]
    toi = sum(_to_float(v) for v in d_sub[oi_col])
    return f"{(-inet / toi) * 100:+.2f}%" if toi > 0 else "N/A"


def get_market_data():
    tw_dt = datetime.now(timezone(timedelta(hours=8)))
    tw_now = tw_dt.strftime("%Y-%m-%d %H:%M")
    tickers = {"NASDAQ": "^IXIC", "SOX": "^SOX", "VIX": "^VIX", "US10Y": "^TNX", "TAIEX": "^TWII", "TWD": "TWD=X", "DXY": "DX-Y.NYB"}
    quotes = {}
    for k, sym in tickers.items():
        try:
            df = yf.download(sym, period="6mo", interval="1d", progress=False)
            c = df["Close"].squeeze().dropna()
            if len(c) < 2:
                raise ValueError("insufficient data")
            quotes[k] = {
                "price": round(float(c.iloc[-1]), 3),
                "chg_pct": round(float((c.iloc[-1] - c.iloc[-2]) / c.iloc[-2] * 100), 2),
                "ma20": round(float(c.rolling(20).mean().iloc[-1]), 2),
                "ma60": round(float(c.rolling(60).mean().iloc[-1]), 2),
            }
        except Exception:
            quotes[k] = {"price": "N/A", "chg_pct": 0, "ma20": "N/A", "ma60": "N/A"}

    # 1. 證交所三大法人現貨買賣超
    spot = {"外資": "N/A", "投信": "N/A", "自營商": "N/A", "合計": "N/A"}
    try:
        urls = ["https://www.twse.com.tw/rwd/zh/fund/BFI82U?type=day&response=json"] + [
            f"https://www.twse.com.tw/rwd/zh/fund/BFI82U?type=day&dayDate={d.strftime('%Y%m%d')}&response=json"
            for d in _recent_weekdays(tw_dt, days=7)
        ]
        for u in urls:
            res = requests.get(u, headers=HDR, timeout=12).json()
            rows = res.get("data", [])
            if rows:
                dealer_sum = 0.0
                has_dealer = False
                for r in rows:
                    nm = str(r[0])
                    amt = _to_float(r[3])
                    val = f"{round(amt / 1e8, 2):+.2f} 億"
                    if "外資及陸資(不含" in nm:
                        spot["外資"] = val
                    elif "投信" in nm:
                        spot["投信"] = val
                    elif "自營商(自行" in nm or "自營商(避險" in nm:
                        dealer_sum += amt
                        has_dealer = True
                    elif "合計" in nm:
                        spot["合計"] = val
                if has_dealer:
                    spot["自營商"] = f"{round(dealer_sum / 1e8, 2):+.2f} 億"
                break
    except Exception:
        pass

    # 2. 三大法人台指期未平倉（FinMind 優先，期交所 CSV 備援）
    token = os.environ.get("FINMIND_API_KEY", "").strip()
    fm_headers = {"Authorization": f"Bearer {token}"} if token else {}
    fm_url = "https://api.finmindtrade.com/api/v4/data"
    start_d = (tw_dt - timedelta(days=12)).strftime("%Y-%m-%d")

    fut = {"外資": "N/A", "投信": "N/A", "自營商": "N/A", "合計": "N/A"}
    try:
        df_f = pd.DataFrame(requests.get(
            fm_url, headers=fm_headers,
            params={"dataset": "TaiwanFuturesInstitutionalInvestors", "data_id": "TX", "start_date": start_d},
            timeout=12,
        ).json().get("data", []))
        if not df_f.empty:
            sub = df_f[df_f["date"] == df_f["date"].max()]
            tot = 0
            for _, r in sub.iterrows():
                net = _to_int(r["long_open_interest_balance_volume"]) - _to_int(r["short_open_interest_balance_volume"])
                tot += net
                nm = str(r.get("institutional_investors") or r.get("name") or "")
                if "外資" in nm or "Foreign" in nm:
                    fut["外資"] = f"{net:+,} 口"
                elif "投信" in nm or "Investment" in nm:
                    fut["投信"] = f"{net:+,} 口"
                elif "自營" in nm or "Dealer" in nm:
                    fut["自營商"] = f"{net:+,} 口"
            if fut["外資"] != "N/A":
                fut["合計"] = f"{tot:+,} 口"
    except Exception:
        pass

    if fut["外資"] == "N/A":
        df_fc, _ = _taifex_csv("futContractsDateDown", tw_dt, {"commodityId": "TXF"})
        if not df_fc.empty:
            id_col = next((c for c in df_fc.columns if "身份" in c or "身分別" in c), df_fc.columns[2])
            net_col = next((c for c in df_fc.columns if "未平倉" in c and "淨額" in c and "口數" in c), None)
            tot = 0
            for _, r in df_fc.iterrows():
                nm = str(r[id_col])
                net = _to_int(r[net_col]) if net_col else (
                    _to_int(r.get("多方未平倉口數", 0)) - _to_int(r.get("空方未平倉口數", 0))
                )
                if "外資" in nm:
                    fut["外資"] = f"{net:+,} 口"
                    tot += net
                elif "投信" in nm:
                    fut["投信"] = f"{net:+,} 口"
                    tot += net
                elif "自營" in nm:
                    fut["自營商"] = f"{net:+,} 口"
                    tot += net
            if fut["外資"] != "N/A":
                fut["合計"] = f"{tot:+,} 口"

    # 2b. 台指期每日行情：一般時段與盤後時段
    futures_sessions = {"一般": {}, "盤後": {}}
    try:
        df_daily_fut = _taifex_openapi_df("DailyMarketReportFut", timeout=45)
        if not df_daily_fut.empty and {"Contract", "TradingSession"}.issubset(df_daily_fut.columns):
            tx = df_daily_fut[df_daily_fut["Contract"].astype(str).str.strip() == "TX"].copy()
            if not tx.empty:
                if "ContractMonth(Week)" in tx.columns:
                    tx = tx[tx["ContractMonth(Week)"].astype(str).str.strip().str.fullmatch(r"\d{6}")]
                for label in ["一般", "盤後"]:
                    st = tx["TradingSession"].astype(str).str.strip()
                    pattern = r"盤後|after.?hours|after.?market" if label == "盤後" else r"一般|日盤|regular|day"
                    part = tx[st.str.contains(pattern, case=False, na=False)]
                    if not part.empty:
                        sort_col = "ContractMonth(Week)" if "ContractMonth(Week)" in part.columns else "Date"
                        row = part.sort_values(sort_col).iloc[0]
                        futures_sessions[label] = {
                            k: row.get(k) for k in [
                                "Date", "ContractMonth(Week)", "TradingSession",
                                "Open", "High", "Low", "Last", "Close",
                                "SettlementPrice", "Volume", "OpenInterest"
                            ] if k in row.index
                        }
    except Exception as e:
        futures_sessions["error"] = f"{type(e).__name__}: {e}"

    # 3. 小台與微台散戶指標（FinMind 優先，期交所 CSV 備援）
    retail = {"小台散戶指標": "N/A", "微台散戶指標": "N/A"}
    for fm_code, lbl, taifex_inst, taifex_kw, taifex_daily in [
        ("MTX", "小台散戶指標", "MXF", "小型臺指", "MTX"),
        ("TMF", "微台散戶指標", "TMF", "微型臺指", "TMF"),
    ]:
        try:
            df_m = pd.DataFrame(requests.get(
                fm_url, headers=fm_headers,
                params={"dataset": "TaiwanFuturesInstitutionalInvestors", "data_id": fm_code, "start_date": start_d},
                timeout=10,
            ).json().get("data", []))
            df_oi = pd.DataFrame(requests.get(
                fm_url, headers=fm_headers,
                params={"dataset": "TaiwanFuturesDaily", "data_id": fm_code, "start_date": start_d},
                timeout=10,
            ).json().get("data", []))
            if not df_m.empty and not df_oi.empty:
                ld = df_m["date"].max()
                sub_m = df_m[df_m["date"] == ld]
                inet = sub_m["long_open_interest_balance_volume"].astype(float).sum() - sub_m["short_open_interest_balance_volume"].astype(float).sum()
                sub_oi = df_oi[df_oi["date"] == ld].copy()
                if "contract_date" in sub_oi.columns:
                    sub_oi = sub_oi[~sub_oi["contract_date"].astype(str).str.contains("/", na=False)]
                if "trading_session" in sub_oi.columns:
                    reg = sub_oi[sub_oi["trading_session"].astype(str).str.contains(r"position|一般|regular|day", case=False, na=False)]
                    if not reg.empty:
                        sub_oi = reg
                toi = sub_oi["open_interest"].astype(float).sum()
                if toi > 0:
                    retail[lbl] = f"{(-inet / toi) * 100:+.2f}%"
        except Exception:
            pass
        if retail[lbl] == "N/A":
            retail[lbl] = _calc_retail_from_taifex(tw_dt, taifex_inst, taifex_kw, taifex_daily)

    # 4. 大額交易人（前五大 / 前十大：期交所 CSV 優先，FinMind 備援）
    big = {"前五大": "N/A", "前十大": "N/A"}
    df_lg, _ = _taifex_csv("largeTraderFutDown", tw_dt)
    if not df_lg.empty:
        c_name = next((c for c in df_lg.columns if "契約" in c or "商品" in c), df_lg.columns[1])
        c_exp = next((c for c in df_lg.columns if "到期" in c or "月份" in c), df_lg.columns[2])
        c_type = next((c for c in df_lg.columns if "交易人類別" in c or "類別" in c), None)
        sub_lg = df_lg[
            df_lg[c_name].astype(str).str.contains(r"臺股期貨|^TX$", regex=True, na=False)
            & df_lg[c_exp].astype(str).str.contains(r"999912|999999|所有", regex=True, na=False)
        ]
        if not sub_lg.empty and c_type:
            spec = sub_lg[sub_lg[c_type].astype(str).str.strip().isin(["1", "特定法人"])]
            if not spec.empty:
                sub_lg = spec
        if not sub_lg.empty:
            row = sub_lg.iloc[0]
            b5 = next((c for c in df_lg.columns if "買" in c and "前五大" in c and "百分比" not in c), None)
            s5 = next((c for c in df_lg.columns if "賣" in c and "前五大" in c and "百分比" not in c), None)
            b10 = next((c for c in df_lg.columns if "買" in c and "前十大" in c and "百分比" not in c), None)
            s10 = next((c for c in df_lg.columns if "賣" in c and "前十大" in c and "百分比" not in c), None)
            if b5 and s5 and b10 and s10:
                t5 = _to_int(row[b5]) - _to_int(row[s5])
                t10 = _to_int(row[b10]) - _to_int(row[s10])
                big = {"前五大": f"{t5:+,} 口", "前十大": f"{t10:+,} 口"}

    if big["前五大"] == "N/A":
        try:
            df_l = pd.DataFrame(requests.get(
                fm_url, headers=fm_headers,
                params={"dataset": "TaiwanFuturesOpenInterestLargeTraders", "data_id": "TX", "start_date": start_d},
                timeout=12,
            ).json().get("data", []))
            if not df_l.empty:
                sub_l = df_l[df_l["date"] == df_l["date"].max()]
                all_m = sub_l[sub_l["contract_type"].astype(str).isin(["999912", "999999", "所有契約"])]
                row = all_m.iloc[0] if not all_m.empty else sub_l.sort_values("market_open_interest", ascending=False).iloc[0]
                b5s, s5s = _to_int(row.get("buy_top5_specific_open_interest")), _to_int(row.get("sell_top5_specific_open_interest"))
                b10s, s10s = _to_int(row.get("buy_top10_specific_open_interest")), _to_int(row.get("sell_top10_specific_open_interest"))
                if b5s or s5s:
                    t5, t10 = b5s - s5s, b10s - s10s
                else:
                    t5 = _to_int(row.get("buy_top5_trader_open_interest")) - _to_int(row.get("sell_top5_trader_open_interest"))
                    t10 = _to_int(row.get("buy_top10_trader_open_interest")) - _to_int(row.get("sell_top10_trader_open_interest"))
                big = {"前五大": f"{t5:+,} 口", "前十大": f"{t10:+,} 口"}
        except Exception:
            pass

    # 5. 選擇權 P/C Ratio 與未平倉序列（未平倉量必須抓一般時段！）
    pc_ratio, opt_seq = "N/A", []
    option_meta = {"date": "N/A", "session": "N/A", "expiry": "N/A"}
    try:
        df_pcr = _taifex_openapi_df("PutCallRatio", timeout=20)
        if not df_pcr.empty:
            last_row = df_pcr.iloc[-1]
            rv = last_row.get("PutCallRatio", last_row.get("PutCallRatio%", last_row.get("買賣權未平倉量比率%", "N/A")))
            if str(rv).strip() not in ("", "N/A", "nan"):
                pc_ratio = f"{rv}%"
    except Exception:
        pass

    if pc_ratio == "N/A":
        df_pcr_csv, _ = _taifex_csv("pcRatioDown", tw_dt)
        if not df_pcr_csv.empty:
            pcr_col = next((c for c in df_pcr_csv.columns if "未平倉量比率" in c or "Put/Call" in c), df_pcr_csv.columns[-1])
            rv = str(df_pcr_csv.iloc[0][pcr_col]).strip()
            if rv and rv != "nan":
                pc_ratio = f"{rv}%"

    try:
        df_opt = _taifex_openapi_df("DailyMarketReportOpt", timeout=45)
        if df_opt.empty or "Contract" not in df_opt.columns:
            df_opt_csv, _ = _taifex_csv("optDataDown", tw_dt, {"down_type": "1", "commodity_id": "TXO"})
            if not df_opt_csv.empty:
                col_map = {}
                for c in df_opt_csv.columns:
                    if "交易日期" in c: col_map[c] = "Date"
                    elif c == "契約": col_map[c] = "Contract"
                    elif "到期月份" in c: col_map[c] = "ContractMonth(Week)"
                    elif "履約價" in c: col_map[c] = "StrikePrice"
                    elif "買賣權" in c: col_map[c] = "CallPut"
                    elif "未沖銷" in c: col_map[c] = "OpenInterest"
                    elif "交易時段" in c: col_map[c] = "TradingSession"
                df_opt = df_opt_csv.rename(columns=col_map)

        required = {"Contract", "Date", "ContractMonth(Week)", "StrikePrice", "CallPut", "OpenInterest"}
        if not df_opt.empty and required.issubset(df_opt.columns):
            all_txo = df_opt[df_opt["Contract"].astype(str).str.strip() == "TXO"].copy()
            if not all_txo.empty:
                all_txo["Date"] = all_txo["Date"].astype(str).str.strip()
                latest_date = all_txo["Date"].max()
                all_txo = all_txo[all_txo["Date"] == latest_date].copy()

                if "TradingSession" in all_txo.columns:
                    session_text = all_txo["TradingSession"].astype(str).str.strip()
                    day_mask = session_text.str.contains(r"一般|日盤|regular|day", case=False, na=False)
                    if day_mask.any():
                        txo = all_txo[day_mask].copy()
                        selected_session = "一般"
                    else:
                        txo = all_txo.copy()
                        selected_session = str(session_text.iloc[0])
                else:
                    txo = all_txo.copy()
                    selected_session = "一般"

                txo["OpenInterest"] = pd.to_numeric(
                    txo["OpenInterest"].astype(str).str.replace(",", "").str.strip(), errors="coerce"
                ).fillna(0)
                txo["ContractMonth(Week)"] = txo["ContractMonth(Week)"].astype(str).str.strip()
                valid_exp = [
                    x for x in sorted(txo["ContractMonth(Week)"].unique())
                    if re.fullmatch(r"\d{6}(?:[WF]\d+)?", x)
                ]
                oi_by_exp = txo.groupby("ContractMonth(Week)")["OpenInterest"].sum()
                active_exp = [x for x in valid_exp if oi_by_exp.get(x, 0) > 0]
                target_expiries = active_exp or valid_exp

                if target_expiries:
                    expiry = target_expiries[0]
                    txo = txo[txo["ContractMonth(Week)"] == expiry].copy()
                    txo["StrikePrice"] = pd.to_numeric(txo["StrikePrice"], errors="coerce")
                    cp = txo["CallPut"].astype(str).str.strip()
                    calls = txo[cp.str.contains(r"買權|買|Call", case=False, na=False)].groupby("StrikePrice")["OpenInterest"].sum()
                    puts = txo[cp.str.contains(r"賣權|賣|Put", case=False, na=False)].groupby("StrikePrice")["OpenInterest"].sum()
                    calls, puts = calls[calls.index.notna()], puts[puts.index.notna()]
                    strikes = sorted(set(calls.index).union(set(puts.index)))
                    if strikes:
                        mc = calls.idxmax() if not calls.empty and calls.max() > 0 else strikes[0]
                        mp = puts.idxmax() if not puts.empty and puts.max() > 0 else strikes[-1]
                        near = sorted(sorted(strikes, key=lambda x: abs(x - (mc + mp) / 2))[:15])
                        opt_seq = [
                            {
                                "strike": int(k),
                                "call_oi": int(calls.get(k, 0)),
                                "put_oi": int(puts.get(k, 0)),
                                "is_max_call": bool(k == mc),
                                "is_max_put": bool(k == mp),
                            }
                            for k in near
                        ]
                        option_meta = {
                            "date": latest_date,
                            "session": selected_session,
                            "expiry": expiry,
                        }
    except Exception as e:
        option_meta["error"] = f"{type(e).__name__}: {e}"

    return {
        "source": "Yahoo Finance / TWSE證交所 / TAIFEX期交所 / FinMind",
        "updated_at": f"{tw_now} (台灣時間)",
        "us_market": {k: quotes[k] for k in ["NASDAQ", "SOX", "VIX", "US10Y"]},
        "forex_rates": {k: quotes[k] for k in ["TWD", "DXY"]},
        "tw_market": {
            "index": quotes["TAIEX"],
            "spot_institutional": spot,
            "derivatives": {
                "futures_oi": fut,
                "futures_daily_sessions": futures_sessions,
                "large_traders": big,
                "retail_indicators": retail,
                "pc_ratio": pc_ratio,
                "option_oi_sequence": opt_seq,
                "option_data_meta": option_meta,
            },
        },
    }

"""전세 동향 지표 계산.

핵심 원칙
- 전세 = 월세(monthly_rent) 0 인 계약.
- 시세 흐름은 '신규' 계약으로 본다. 갱신계약은 갱신요구권 사용 시 5% 상한이 걸려 시장가를 늦게 반영한다.
- 단순 중위가는 그 달에 어떤 단지가 거래됐느냐(구성)에 따라 흔들리므로,
  '같은 단지·같은 평형'의 최근 30일 vs 직전 30일 비교(동일단지 지수)를 메인 지표로 쓴다.
"""
from __future__ import annotations

import math
import sqlite3
from collections import defaultdict
from datetime import date, timedelta
from statistics import median

PYEONG = 3.305785  # ㎡ → 평


def _d(s: str) -> date:
    return date.fromisoformat(s)


def load_jeonse(con: sqlite3.Connection, since: str) -> list[sqlite3.Row]:
    return con.execute(
        """SELECT * FROM rent WHERE removed=0 AND monthly_rent=0 AND deposit>0 AND area>0
           AND contract_date>=? ORDER BY contract_date""", (since,)).fetchall()


def load_trade(con: sqlite3.Connection, since: str) -> list[sqlite3.Row]:
    return con.execute(
        """SELECT * FROM trade WHERE removed=0 AND cancelled=0 AND amount>0 AND area>0
           AND contract_date>=?""", (since,)).fetchall()


def is_new(r) -> bool:
    # contractType 은 선택항목이라 빈 값(약 3%)이 있다. 빈 값은 신규/갱신을 알 수 없으므로
    # 시세 지표에서 빼고, 명시적으로 '신규'인 건만 쓴다.
    return (r["contract_type"] or "").strip() == "신규"


def is_renewal(r) -> bool:
    return (r["contract_type"] or "").strip() == "갱신"


def per_pyeong(r, field="deposit") -> float:
    return r[field] / r["area"] * PYEONG


def group_key(r) -> tuple:
    """단지·평형 키. 전월세 자료는 aptSeq(단지 일련번호)가 있으면 그걸 쓴다."""
    seq = r["apt_seq"] if "apt_seq" in r.keys() else ""
    return (seq or f'{r["sgg_cd"]}|{r["apt"]}|{r["jibun"]}', int(r["area"]))


def name_key(r) -> tuple:
    """매매 자료엔 aptSeq가 없으므로 전세가율은 단지명+지번으로 맞춘다."""
    return (r["sgg_cd"], r["apt"], r["jibun"], int(r["area"]))


def matched_change(rows, a_start: date, a_end: date, b_start: date, b_end: date,
                   min_pairs: int = 5) -> tuple[float | None, int]:
    """같은 단지·평형의 구간 A 중위가 / 구간 B 중위가 → 그 비율들의 절사 기하평균(%)."""
    a, b = defaultdict(list), defaultdict(list)
    for r in rows:
        d = _d(r["contract_date"])
        if a_start < d <= a_end:
            a[group_key(r)].append(r["deposit"])
        elif b_start < d <= b_end:
            b[group_key(r)].append(r["deposit"])
    ratios = [median(a[k]) / median(b[k]) for k in a.keys() & b.keys()]
    if len(ratios) < min_pairs:
        return None, len(ratios)
    return (trimmed_geomean(ratios) - 1) * 100, len(ratios)


def trimmed_geomean(xs: list[float], trim: float = 0.1) -> float:
    """양 끝 10%를 버린 기하평균.
    전세 보증금은 딱 떨어지는 금액이 많아 '변동 0'인 쌍이 몰리고, 중위값은 거기에 붙잡혀
    1.0(=0%)으로 고정되기 쉽다. 절사평균은 이상치에 강하면서도 그런 쏠림에 덜 묶인다."""
    xs = sorted(xs)
    k = int(len(xs) * trim)
    core = xs[k:len(xs) - k] or xs
    return math.exp(sum(math.log(x) for x in core) / len(core))


def jeonse_ratio(jeonse_rows, trade_rows, min_pairs: int = 5) -> tuple[float | None, int]:
    """같은 단지·평형의 (전세 중위 / 매매 중위) → 중위값(%)."""
    j, t = defaultdict(list), defaultdict(list)
    for r in jeonse_rows:
        j[name_key(r)].append(r["deposit"])
    for r in trade_rows:
        t[name_key(r)].append(r["amount"])
    ratios = [median(j[k]) / median(t[k]) for k in j.keys() & t.keys()]
    if len(ratios) < min_pairs:
        return None, len(ratios)
    return median(ratios) * 100, len(ratios)


def summarize(con: sqlite3.Connection, as_of: date, regions: dict[str, str],
              window: int = 30, min_pairs: int = 5) -> list[dict]:
    since = (as_of - timedelta(days=max(window * 2, 180) + 1)).isoformat()
    jeonse = load_jeonse(con, since)
    trades = load_trade(con, since)
    by_region = defaultdict(list)
    t_by_region = defaultdict(list)
    for r in jeonse:
        by_region[r["sgg_cd"]].append(r)
        by_region["ALL"].append(r)
    for r in trades:
        t_by_region[r["sgg_cd"]].append(r)
        t_by_region["ALL"].append(r)

    w = timedelta(days=window)
    a_start, a_end = as_of - w, as_of
    b_start, b_end = as_of - 2 * w, as_of - w
    out = []
    for code, name in [("ALL", "전체"), *regions.items()]:
        rows = [r for r in by_region.get(code, []) if _d(r["contract_date"]) <= as_of]
        cur = [r for r in rows if a_start < _d(r["contract_date"]) <= a_end]
        prev = [r for r in rows if b_start < _d(r["contract_date"]) <= b_end]
        cur_new = [r for r in cur if is_new(r)]
        renew = [r for r in cur if is_renewal(r)]
        chg, pairs = matched_change([r for r in rows if is_new(r)], a_start, a_end,
                                    b_start, b_end, min_pairs)
        half_year = [r for r in rows if _d(r["contract_date"]) > as_of - timedelta(days=180) and is_new(r)]
        t_half = [r for r in t_by_region.get(code, [])
                  if as_of - timedelta(days=180) < _d(r["contract_date"]) <= as_of]
        jr, jr_pairs = jeonse_ratio(half_year, t_half, min_pairs)
        rr = [r for r in renew if (r["use_rr_right"] or "").strip() in ("사용", "Y")]
        out.append({
            "code": code, "name": name,
            "n": len(cur), "n_prev": len(prev), "n_new": len(cur_new),
            "new_reports_today": sum(1 for r in rows if r["first_seen"] == as_of.isoformat()),
            "median_pyeong_new": round(median(per_pyeong(r) for r in cur_new)) if cur_new else None,
            "median_deposit_new": round(median(r["deposit"] for r in cur_new)) if cur_new else None,
            "matched_change_pct": None if chg is None else round(chg, 2),
            "matched_pairs": pairs,
            "renewal_share_pct": round(len(renew) / (len(renew) + len(cur_new)) * 100, 1) if (renew or cur_new) else None,
            "rr_right_share_pct": round(len(rr) / len(renew) * 100, 1) if renew else None,
            "jeonse_ratio_pct": None if jr is None else round(jr, 1),
            "jeonse_ratio_pairs": jr_pairs,
        })
    return out


def weekly_series(con: sqlite3.Connection, regions: dict[str, str], since: date,
                  as_of: date) -> dict[str, list[dict]]:
    """지역별 주간(월요일 시작) 신규 전세 평당 중위가·건수."""
    rows = load_jeonse(con, since.isoformat())
    buckets: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for r in rows:
        d = _d(r["contract_date"])
        if d > as_of or not is_new(r):
            continue
        wk_start = d - timedelta(days=d.weekday())
        if wk_start + timedelta(days=6) > as_of:   # 아직 끝나지 않은 주는 제외
            continue
        wk = wk_start.isoformat()
        v = per_pyeong(r)
        buckets[r["sgg_cd"]][wk].append(v)
        buckets["ALL"][wk].append(v)
    first = min((r["contract_date"] for r in rows), default=None)
    out = {}
    for code in ["ALL", *regions]:
        b = buckets.get(code, {})
        out[code] = [{"week": wk, "median": round(median(v)), "n": len(v)}
                     for wk, v in sorted(b.items())
                     if first is None or wk >= first]   # 데이터 시작 전 날짜가 섞인 첫 주 제외
    return out


def save_snapshot(con: sqlite3.Connection, as_of: date, summary: list[dict]) -> None:
    metrics = ["n", "median_pyeong_new", "matched_change_pct", "renewal_share_pct",
               "jeonse_ratio_pct", "new_reports_today"]
    con.executemany(
        "INSERT OR REPLACE INTO snapshot VALUES (?,?,?,?)",
        [(as_of.isoformat(), s["code"], m, s[m]) for s in summary for m in metrics if s[m] is not None])
    con.commit()


def new_reports(con: sqlite3.Connection, as_of: date, limit: int = 300) -> list[dict]:
    rows = con.execute(
        """SELECT * FROM rent WHERE first_seen=? AND removed=0 AND monthly_rent=0 AND deposit>0
           ORDER BY contract_date DESC, deposit DESC LIMIT ?""", (as_of.isoformat(), limit)).fetchall()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# 월별 동일단지 전세지수 (체인 방식)
# ---------------------------------------------------------------------------
def _ym(s: str) -> str:
    return s[:7]


def monthly_index(con: sqlite3.Connection, regions: dict[str, str], as_of: date,
                  months: int = 13, min_pairs: int = 10) -> dict[str, list[dict]]:
    """지역별 월간 동일단지 전세지수. 첫 달 = 100.

    이번 달과 '직전 유효 달'에 모두 신규 전세 거래가 있는 단지·평형끼리 중위 보증금 비율을 구하고,
    그 절사 기하평균을 지수에 곱해 나간다. 비교 쌍이 min_pairs 미만인 달은 비워 두고
    다음 달을 그 이전 유효 달과 비교한다(지수 끊김 방지).
    """
    first_month = (as_of.replace(day=1) - timedelta(days=31 * (months - 1))).replace(day=1)
    rows = [r for r in load_jeonse(con, first_month.isoformat())
            if is_new(r) and _d(r["contract_date"]) <= as_of]
    buckets: dict[str, dict[str, dict[tuple, list[int]]]] = defaultdict(
        lambda: defaultdict(lambda: defaultdict(list)))
    for r in rows:
        m, k = _ym(r["contract_date"]), group_key(r)
        buckets[r["sgg_cd"]][m][k].append(r["deposit"])
        buckets["ALL"][m][k].append(r["deposit"])
    all_months = sorted({_ym(r["contract_date"]) for r in rows})
    out: dict[str, list[dict]] = {}
    for code in ["ALL", *regions]:
        b = buckets.get(code, {})
        series, idx, last = [], None, None
        for m in all_months:
            if m not in b:
                series.append({"month": m, "index": None, "pairs": 0, "change": None})
                continue
            if last is None:
                idx, last = 100.0, m
                series.append({"month": m, "index": 100.0, "pairs": None, "change": None})
                continue
            common = b[m].keys() & b[last].keys()
            if len(common) < min_pairs:
                series.append({"month": m, "index": None, "pairs": len(common), "change": None})
                continue
            ratio = trimmed_geomean([median(b[m][k]) / median(b[last][k]) for k in common])
            idx *= ratio
            series.append({"month": m, "index": round(idx, 2), "pairs": len(common),
                           "change": round((ratio - 1) * 100, 2)})
            last = m
        out[code] = series
    return out


# ---------------------------------------------------------------------------
# 갱신계약 인상률
# ---------------------------------------------------------------------------
RENEWAL_BUCKETS = ["down", "flat", "small", "cap", "over"]   # 인하/동결/4.5%미만/5%상한/5%초과


def _renewal_bucket(rate: float) -> str:
    if rate < -0.0005:
        return "down"
    if rate < 0.0005:
        return "flat"
    if rate < 0.045:
        return "small"
    if rate <= 0.0505:   # 5% 상한에 맞춘 계약 (만원 단위 반올림 여유)
        return "cap"
    return "over"


def renewal_stats(con: sqlite3.Connection, regions: dict[str, str], as_of: date,
                  months: int = 13, min_pairs: int = 10) -> dict[str, list[dict]]:
    """지역·월별 갱신계약 인상률 분포와, 같은 단지·평형의 신규 대비 갱신 가격 격차."""
    first_month = (as_of.replace(day=1) - timedelta(days=31 * (months - 1))).replace(day=1)
    rows = [r for r in load_jeonse(con, first_month.isoformat()) if _d(r["contract_date"]) <= as_of]
    dist = defaultdict(lambda: defaultdict(lambda: {b: 0 for b in RENEWAL_BUCKETS}))
    rates = defaultdict(lambda: defaultdict(list))
    new_g = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    ren_g = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    for r in rows:
        m, k = _ym(r["contract_date"]), group_key(r)
        for code in (r["sgg_cd"], "ALL"):
            if is_new(r):
                new_g[code][m][k].append(r["deposit"])
            elif is_renewal(r):
                ren_g[code][m][k].append(r["deposit"])
                pre, pre_rent = r["pre_deposit"], r["pre_monthly_rent"] or 0
                if pre and pre > 0 and pre_rent == 0:   # 전세→전세 갱신만
                    rate = r["deposit"] / pre - 1
                    dist[code][m][_renewal_bucket(rate)] += 1
                    rates[code][m].append(rate)
    all_months = sorted({_ym(r["contract_date"]) for r in rows})
    out = {}
    for code in ["ALL", *regions]:
        series = []
        for m in all_months:
            d = dist[code][m]
            n = sum(d.values())
            common = new_g[code][m].keys() & ren_g[code][m].keys()
            gap = None
            if len(common) >= min_pairs:
                gap = round((trimmed_geomean([median(new_g[code][m][k]) / median(ren_g[code][m][k])
                                              for k in common]) - 1) * 100, 2)
            series.append({
                "month": m, "n": n,
                "share": {b: (round(d[b] / n * 100, 1) if n else None) for b in RENEWAL_BUCKETS},
                "median_rate": round(median(rates[code][m]) * 100, 2) if rates[code][m] else None,
                "gap": gap, "gap_pairs": len(common),
            })
        out[code] = series
    return out

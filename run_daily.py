#!/usr/bin/env python3
"""매일 1회 실행: 수집 → 지표 계산 → HTML 대시보드 생성.

  export DATA_GO_KR_KEY=발급받은_인증키
  python3 run_daily.py --backfill 24     # 최초 1회: 24개월치 적재
  python3 run_daily.py                   # 매일: 최근 3개월치 재수집 + 리포트
  python3 run_daily.py --demo            # API 없이 가짜 데이터로 화면 미리보기
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
import time
import tomllib
from datetime import date, datetime, timedelta, timezone

from jeonse_tracker import analyze, api, db, report

KST = timezone(timedelta(hours=9))
HERE = os.path.dirname(os.path.abspath(__file__))


def months_back(as_of: date, n: int) -> list[str]:
    y, m, out = as_of.year, as_of.month, []
    for _ in range(n):
        out.append(f"{y:04d}{m:02d}")
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    return out


def collect(con, cfg, regions, as_of: date, n_months: int, key: str, seen_label: str,
            kinds: list[str] | None = None) -> int:
    """seen_label: 새로 잡힌 건에 기록할 first_seen 값. 매일 실행은 오늘 날짜,
    백필은 'backfill' 로 남겨서 '오늘 새로 잡힌 신고'에 섞이지 않게 한다."""
    c = cfg["collect"]
    kinds = kinds or (["rent"] + (["trade"] if c.get("collect_trade") else []))
    jobs = [(k, ymd, code) for k in kinds for ymd in months_back(as_of, n_months) for code in regions]
    total_new = 0
    skip_kinds: set[str] = set()
    for attempt in (1, 2):   # 실패한 조각은 끝에 한 번 더
        failed = []
        for kind, ymd, code in jobs:
            if kind in skip_kinds:
                continue
            name = regions[code]
            try:
                items = api.fetch_month(kind, key, code, ymd, rows=c["rows_per_page"],
                                        interval=c["request_interval_sec"])
            except api.ApiError as e:
                print(f"  ! {kind} {name} {ymd}: {e}", file=sys.stderr)
                if e.code in ("20", "22", "30", "31", "32"):   # 계속해도 의미 없는 오류
                    if kind == "trade":
                        print("  → 매매 수집 건너뜀 (전세가율 비활성)", file=sys.stderr)
                        skip_kinds.add(kind)
                        continue
                    raise SystemExit(1)
                failed.append((kind, ymd, code))
                continue
            except Exception as e:  # 네트워크 등
                print(f"  ! {kind} {name} {ymd}: {e}", file=sys.stderr)
                failed.append((kind, ymd, code))
                continue
            new, gone = db.upsert_slice(con, kind, code, ymd, items, as_of.isoformat(), seen_label)
            total_new += new if kind == "rent" else 0
            print(f"  {kind:5s} {ymd} {name:8s} {len(items):5d}건  신규 {new:5d}  삭제 {gone}")
        jobs = failed
        if not failed:
            break
        if attempt == 1:
            print(f"실패한 {len(failed)}개 조각 재시도…", file=sys.stderr)
            time.sleep(10)
    if jobs:
        print("경고: 수집 실패 조각 — " + ", ".join(f"{k} {regions[c]} {y}" for k, y, c in jobs), file=sys.stderr)
    return total_new


def text_summary(summary, as_of, window) -> str:
    a = summary[0]
    def p(v, suf="%"):
        return "–" if v is None else f"{v:+.2f}{suf}" if suf == "%" else f"{v:,}{suf}"
    lines = [f"[전세 동향 {as_of}] 최근 {window}일 · 신규계약 기준",
             f"전체: 평당 {p(a['median_pyeong_new'], '만')} | 동일단지 {p(a['matched_change_pct'])} "
             f"({a['matched_pairs']}쌍) | 거래 {a['n']}건 (직전 {a['n_prev']}) | 오늘 신고 {a['new_reports_today']}건"]
    ranked = [s for s in summary[1:] if s["matched_change_pct"] is not None]
    ranked.sort(key=lambda s: s["matched_change_pct"], reverse=True)
    if ranked:
        lines.append("상승 상위: " + ", ".join(f"{s['name']} {s['matched_change_pct']:+.1f}%" for s in ranked[:3]))
        lines.append("하락 상위: " + ", ".join(f"{s['name']} {s['matched_change_pct']:+.1f}%" for s in ranked[-3:][::-1]))
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=os.path.join(HERE, "config.toml"))
    ap.add_argument("--db", default=os.path.join(HERE, "data", "jeonse.db"))
    ap.add_argument("--out", default=os.path.join(HERE, "reports"))
    ap.add_argument("--date", help="기준일 YYYY-MM-DD (기본: 오늘, KST)")
    ap.add_argument("--backfill", type=int, metavar="N", help="최근 N개월 전체 수집 (최초 1회)")
    ap.add_argument("--regions", help="이번 실행만 일부 지역코드로 제한 (예: 41171,41173)")
    ap.add_argument("--kinds", help="이번 실행만 수집 종류 제한: rent, trade (예: trade)")
    ap.add_argument("--no-collect", action="store_true", help="수집 없이 리포트만 다시 생성")
    ap.add_argument("--demo", action="store_true", help="가짜 데이터로 대시보드 미리보기")
    args = ap.parse_args()

    with open(args.config, "rb") as f:
        cfg = tomllib.load(f)
    regions = {str(k): v for k, v in cfg["regions"].items()}
    if args.regions:
        collect_regions = {c: regions[c] for c in args.regions.split(",")}
    else:
        collect_regions = regions
    as_of = date.fromisoformat(args.date) if args.date else datetime.now(KST).date()
    win, min_pairs = cfg["analysis"]["window_days"], cfg["analysis"]["min_pairs"]

    if args.demo:
        args.db = os.path.join(HERE, "data", "demo.db")
        if os.path.exists(args.db):
            os.remove(args.db)
    os.makedirs(os.path.dirname(args.db), exist_ok=True)
    os.makedirs(args.out, exist_ok=True)
    con = db.connect(args.db)

    if args.demo:
        from jeonse_tracker import demo
        demo.fill(con, regions, as_of)
    elif not args.no_collect:
        key = os.environ.get("DATA_GO_KR_KEY")
        if not key:
            sys.exit("환경변수 DATA_GO_KR_KEY 에 공공데이터포털 인증키를 넣어주세요.")
        # DB가 비어 있으면(첫 실행, 또는 GitHub Actions 캐시가 사라진 경우) 자동으로 백필
        empty = con.execute("SELECT COUNT(*) FROM rent").fetchone()[0] == 0
        if empty and not args.backfill:
            args.backfill = cfg["collect"].get("initial_backfill_months", 13)
            print(f"DB가 비어 있어 {args.backfill}개월치를 먼저 받습니다.")
        n = args.backfill or cfg["collect"]["recent_months"]
        print(f"수집: {len(collect_regions)}개 지역 × {n}개월")
        new = collect(con, cfg, collect_regions, as_of, n, key,
                      "backfill" if args.backfill else as_of.isoformat(),
                      args.kinds.split(",") if args.kinds else None)
        print(f"새로 들어온 전월세 신고 {new}건")

    summary = analyze.summarize(con, as_of, regions, win, min_pairs)
    analyze.save_snapshot(con, as_of, summary)
    series = analyze.weekly_series(con, regions, as_of - timedelta(days=7 * 78), as_of)
    limit = 1000
    news = analyze.new_reports(con, as_of, limit)
    name = "demo.html" if args.demo else f"jeonse_{as_of}.html"
    path = os.path.join(args.out, name)
    report.render(path, as_of, win, summary, series, news, regions, limit, demo=args.demo,
                  generated=datetime.now(KST).strftime("%Y-%m-%d %H:%M KST"),
                  backfill=bool(args.backfill),
                  index=analyze.monthly_index(con, regions, as_of, min_pairs=min_pairs),
                  renewal=analyze.renewal_stats(con, regions, as_of, min_pairs=min_pairs))
    if not args.demo:
        shutil.copyfile(path, os.path.join(args.out, "latest.html"))
    print(text_summary(summary, as_of, win))
    print(f"대시보드: {path}")


if __name__ == "__main__":
    main()

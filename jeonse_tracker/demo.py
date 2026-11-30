"""API 없이 대시보드를 미리 보기 위한 '가짜' 데이터 생성기. 실제 시세와 무관."""
from __future__ import annotations

import random
from datetime import date, timedelta

from . import db


def fill(con, regions: dict[str, str], as_of: date, months: int = 18, seed: int = 7) -> None:
    rnd = random.Random(seed)
    start = as_of - timedelta(days=months * 30)
    for code, name in regions.items():
        level = rnd.uniform(1500, 4500)          # 평당 전세 (만원)
        drift = rnd.uniform(-0.0002, 0.0009)     # 일간 추세
        complexes = [(f"{name}{chr(65 + i)}아파트", f"{rnd.randint(1, 900)}", rnd.choice([59.9, 84.9, 114.8]),
                      rnd.uniform(0.7, 1.4)) for i in range(25)]
        slices: dict[str, list[dict]] = {}
        tslices: dict[str, list[dict]] = {}
        d = start
        while d <= as_of:
            px = level * (1 + drift) ** (d - start).days
            # 최근 구간일수록 아직 신고가 덜 들어온 상태를 흉내냄
            lag_factor = min(1.0, (as_of - d).days / 30 + 0.15)
            for _ in range(rnd.randint(0, 6)):
                if rnd.random() > lag_factor:
                    continue
                apt, jibun, area, prem = rnd.choice(complexes)
                renew = rnd.random() < 0.35
                dep = px * prem * area / db_pyeong() * rnd.uniform(0.93, 1.07)
                ymd = d.strftime("%Y%m")
                slices.setdefault(ymd, []).append({
                    "sggCd": code, "umdNm": "가상동", "aptNm": apt, "jibun": jibun, "aptSeq": f"{code}-{jibun}",
                    "excluUseAr": str(area), "dealYear": str(d.year), "dealMonth": str(d.month),
                    "dealDay": str(d.day), "deposit": f"{int(round(dep, -2)):,}", "monthlyRent": "0",
                    "floor": str(rnd.randint(1, 25)), "buildYear": "2008",
                    "contractType": "갱신" if renew else "신규",
                    "useRRRight": "사용" if renew and rnd.random() < 0.5 else "",
                    "preDeposit": f"{int(round(dep / 1.05, -2)):,}" if renew else ""})
                if rnd.random() < 0.3:
                    tslices.setdefault(ymd, []).append({
                        "sggCd": code, "umdNm": "가상동", "aptNm": apt, "jibun": jibun,
                        "excluUseAr": str(area), "dealYear": str(d.year), "dealMonth": str(d.month),
                        "dealDay": str(d.day), "floor": "10", "buildYear": "2008",
                        "dealAmount": f"{int(round(dep / rnd.uniform(0.5, 0.62), -2)):,}"})
            d += timedelta(days=1)
        for ymd, items in slices.items():
            db.upsert_slice(con, "rent", code, ymd, items, (as_of - timedelta(days=1)).isoformat())
        for ymd, items in tslices.items():
            db.upsert_slice(con, "trade", code, ymd, items, as_of.isoformat())
        # 최근 2주 계약 일부를 '오늘 처음 잡힌 신고'로 표시
        con.execute("""UPDATE rent SET first_seen=? WHERE sgg_cd=? AND contract_date>=?
                       AND abs(random()) % 4 = 0""",
                    (as_of.isoformat(), code, (as_of - timedelta(days=14)).isoformat()))
    con.commit()


def db_pyeong() -> float:
    return 3.305785

"""SQLite 저장소. 거래마다 first_seen(처음 신고가 잡힌 날)을 남겨 '오늘 새로 들어온 신고'를 추적한다."""
from __future__ import annotations

import hashlib
import sqlite3
from collections import Counter

SCHEMA = """
CREATE TABLE IF NOT EXISTS rent (
  id TEXT PRIMARY KEY, sgg_cd TEXT, umd TEXT, apt TEXT, jibun TEXT, area REAL,
  ymd TEXT, contract_date TEXT, deposit INTEGER, monthly_rent INTEGER,
  floor INTEGER, build_year INTEGER, contract_term TEXT, contract_type TEXT,
  use_rr_right TEXT, pre_deposit INTEGER, pre_monthly_rent INTEGER,
  apt_seq TEXT, road_nm TEXT,
  first_seen TEXT, last_seen TEXT, removed INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS rent_q ON rent(sgg_cd, contract_date);
CREATE TABLE IF NOT EXISTS trade (
  id TEXT PRIMARY KEY, sgg_cd TEXT, umd TEXT, apt TEXT, jibun TEXT, area REAL,
  ymd TEXT, contract_date TEXT, amount INTEGER, floor INTEGER, build_year INTEGER,
  cancelled INTEGER, first_seen TEXT, last_seen TEXT, removed INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS trade_q ON trade(sgg_cd, contract_date);
CREATE TABLE IF NOT EXISTS snapshot (
  as_of TEXT, sgg_cd TEXT, metric TEXT, value REAL,
  PRIMARY KEY (as_of, sgg_cd, metric)
);
"""


def connect(path: str) -> sqlite3.Connection:
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    cols = {r[1] for r in con.execute("PRAGMA table_info(rent)")}
    for c in ("apt_seq", "road_nm"):          # 예전 DB 호환
        if c not in cols:
            con.execute(f"ALTER TABLE rent ADD COLUMN {c} TEXT")
    return con


def _int(v) -> int | None:
    v = (v or "").replace(",", "").strip()
    try:
        return int(float(v))
    except ValueError:
        return None


def _float(v) -> float | None:
    try:
        return float((v or "").replace(",", ""))
    except ValueError:
        return None


def _date(it: dict) -> str:
    return f"{int(it['dealYear']):04d}-{int(it['dealMonth']):02d}-{int(it['dealDay']):02d}"


def normalize_rent(it: dict) -> dict:
    return {
        "sgg_cd": it.get("sggCd", ""), "umd": it.get("umdNm", ""),
        "apt": it.get("aptNm", ""), "jibun": it.get("jibun", ""),
        "area": _float(it.get("excluUseAr")), "contract_date": _date(it),
        "deposit": _int(it.get("deposit")), "monthly_rent": _int(it.get("monthlyRent")) or 0,
        "floor": _int(it.get("floor")), "build_year": _int(it.get("buildYear")),
        "contract_term": it.get("contractTerm", ""), "contract_type": it.get("contractType", ""),
        "use_rr_right": it.get("useRRRight", ""),
        "pre_deposit": _int(it.get("preDeposit")), "pre_monthly_rent": _int(it.get("preMonthlyRent")),
        "apt_seq": it.get("aptSeq", ""), "road_nm": it.get("roadnm", ""),
    }


def normalize_trade(it: dict) -> dict:
    return {
        "sgg_cd": it.get("sggCd", ""), "umd": it.get("umdNm", ""),
        "apt": it.get("aptNm", ""), "jibun": it.get("jibun", ""),
        "area": _float(it.get("excluUseAr")), "contract_date": _date(it),
        "amount": _int(it.get("dealAmount")), "floor": _int(it.get("floor")),
        "build_year": _int(it.get("buildYear")),
        "cancelled": 1 if (it.get("cdealType") or "").strip() else 0,
    }


def _ids(rows: list[dict], fields: list[str]) -> list[str]:
    # API에는 고유 ID가 없음 → 내용 해시 + 동일내용 순번으로 키를 만든다
    seen: Counter = Counter()
    ids = []
    for r in rows:
        base = "|".join(str(r.get(f)) for f in fields)
        seen[base] += 1
        ids.append(hashlib.sha1(f"{base}#{seen[base]}".encode()).hexdigest()[:20])
    return ids


RENT_KEY = ["sgg_cd", "umd", "apt", "jibun", "area", "contract_date", "deposit",
            "monthly_rent", "floor", "contract_type"]
TRADE_KEY = ["sgg_cd", "umd", "apt", "jibun", "area", "contract_date", "amount", "floor"]


def upsert_slice(con: sqlite3.Connection, kind: str, sgg_cd: str, ymd: str,
                 raw_items: list[dict], today: str,
                 seen_label: str | None = None) -> tuple[int, int]:
    """한 (지역, 계약월) 조각을 통째로 반영. 반환: (신규 건수, 사라진 건수)."""
    if kind == "rent":
        table, rows, key = "rent", [normalize_rent(i) for i in raw_items], RENT_KEY
    else:
        table, rows, key = "trade", [normalize_trade(i) for i in raw_items], TRADE_KEY
    ids = _ids(rows, key)
    existing = {r[0] for r in con.execute(
        f"SELECT id FROM {table} WHERE sgg_cd=? AND ymd=? AND removed=0", (sgg_cd, ymd))}
    new = 0
    for rid, r in zip(ids, rows):
        if rid in existing:
            con.execute(f"UPDATE {table} SET last_seen=? WHERE id=?", (today, rid))
            continue
        cols = ["id", "ymd", "first_seen", "last_seen", *r.keys()]
        vals = [rid, ymd, seen_label or today, today, *r.values()]
        cur = con.execute(
            f"INSERT OR IGNORE INTO {table} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", vals)
        if cur.rowcount == 0:  # 예전에 removed 처리됐다가 다시 나타난 건
            con.execute(f"UPDATE {table} SET removed=0, last_seen=? WHERE id=?", (today, rid))
        else:
            new += 1
    gone = existing - set(ids)
    if gone and raw_items:  # 응답이 비면(장애 가능성) 삭제 처리하지 않음
        con.executemany(f"UPDATE {table} SET removed=1 WHERE id=?", [(g,) for g in gone])
    con.commit()
    return new, len(gone) if raw_items else 0

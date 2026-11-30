"""국토교통부 실거래가 OpenAPI 클라이언트 (data.go.kr).

- 전월세: RTMSDataSvcAptRent/getRTMSDataSvcAptRent  ← 전세 동향의 핵심
- 매매  : RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade ← 전세가율 계산용

두 API는 data.go.kr 에서 '각각' 활용신청해야 합니다 (인증키는 같은 키를 씁니다).
"""
from __future__ import annotations

import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

BASE = "https://apis.data.go.kr/1613000"
ENDPOINTS = {
    "rent": f"{BASE}/RTMSDataSvcAptRent/getRTMSDataSvcAptRent",
    "trade": f"{BASE}/RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade",
}

ERROR_HINTS = {
    "03": "데이터 없음",
    "10": "ServiceKey 파라미터 누락",
    "11": "필수 파라미터 누락",
    "12": "서비스 URL 오류/폐기",
    "20": "활용승인 안 됨 — 해당 API(전월세/매매) 활용신청 승인 여부 확인",
    "22": "일일 트래픽 초과",
    "30": "등록되지 않은 서비스키 (Encoding/Decoding 키 바꿔서 시도)",
    "31": "기간 만료된 서비스키",
    "32": "등록되지 않은 IP/도메인",
}


class ApiError(RuntimeError):
    def __init__(self, code: str, msg: str):
        hint = ERROR_HINTS.get(code, "")
        super().__init__(f"[{code}] {msg} {('- ' + hint) if hint else ''}".strip())
        self.code = code


def _key_param(service_key: str) -> str:
    # 포털이 주는 Encoding 키(이미 %가 들어감)는 그대로, Decoding 키는 인코딩해서 보냄
    return service_key if "%" in service_key else urllib.parse.quote(service_key, safe="")


def parse_response(xml_bytes: bytes) -> tuple[list[dict], int]:
    """XML 응답 → (item dict 목록, totalCount). 오류 코드면 ApiError."""
    root = ET.fromstring(xml_bytes)
    # 게이트웨이 오류 형식: <OpenAPI_ServiceResponse><cmmMsgHeader>...
    code = root.findtext(".//resultCode") or root.findtext(".//returnReasonCode") or ""
    msg = root.findtext(".//resultMsg") or root.findtext(".//returnAuthMsg") or ""
    code = code.strip()
    if code and code not in ("000", "00"):
        if code == "03":
            return [], 0
        raise ApiError(code, msg.strip())
    items = []
    for it in root.iter("item"):
        items.append({child.tag: (child.text or "").strip() for child in it})
    total = int((root.findtext(".//totalCount") or "0").strip() or 0)
    return items, total


def fetch_month(kind: str, service_key: str, lawd_cd: str, deal_ymd: str,
                rows: int = 1000, interval: float = 0.2, retries: int = 5,
                opener=urllib.request.urlopen) -> list[dict]:
    """한 지역·한 계약월의 전체 건을 페이지 넘기며 가져온다."""
    url = ENDPOINTS[kind]
    out: list[dict] = []
    page = 1
    while True:
        qs = urllib.parse.urlencode({"LAWD_CD": lawd_cd, "DEAL_YMD": deal_ymd,
                                     "pageNo": page, "numOfRows": rows})
        full = f"{url}?serviceKey={_key_param(service_key)}&{qs}"
        for attempt in range(retries):
            try:
                with opener(full, timeout=30) as resp:
                    body = resp.read()
                items, total = parse_response(body)
                break
            except ApiError:
                raise
            except Exception:
                if attempt == retries - 1:
                    raise
                time.sleep(2 * (attempt + 1))
        out.extend(items)
        if not items or len(out) >= total:
            return out
        page += 1
        time.sleep(interval)

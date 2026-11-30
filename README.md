# 아파트 전세 동향 데일리 트래커

국토교통부 실거래가 OpenAPI(data.go.kr)로 **아파트 전월세 신고자료**를 매일 수집해
전세 시세 흐름을 지표와 HTML 대시보드 한 장으로 정리합니다. Python 3.11+ 표준 라이브러리만 씁니다.

## 0. 먼저 할 일: 전월세 API 활용신청

캡처한 API(`RTMSDataSvcAptTrade`)는 **매매** 자료입니다. 전세는 별도 API입니다.

| 용도 | API | 비고 |
|---|---|---|
| **전세 동향 (필수)** | 국토교통부_아파트 전월세 실거래가 자료 `RTMSDataSvcAptRent` | data.go.kr에서 따로 활용신청 |
| 전세가율 (선택) | 아파트 매매 실거래가 자료 `RTMSDataSvcAptTrade` | 이미 승인됨 |

인증키는 계정당 하나라 같은 키를 씁니다. 다만 API마다 승인을 받아야 하고, 승인 전에는 `[20] 서비스 접근 거부`가 납니다.

## 1. 실행

```bash
export DATA_GO_KR_KEY='포털의 일반 인증키'      # Encoding 키, Decoding 키 둘 다 됨
python3 run_daily.py --backfill 24              # 최초 1회: 24개월치 적재 (25개구 기준 수백 회 호출)
python3 run_daily.py                            # 매일: 최근 3개월 재수집 → reports/latest.html
python3 run_daily.py --demo                     # API 없이 가짜 데이터로 화면 미리보기
python3 -m unittest discover -s tests           # 테스트
```

지역은 `config.toml`의 `[regions]`에서 법정동코드 앞 5자리로 고칩니다. 기본값은 서울 25개구입니다.

## 2. 매일 자동 실행 (cron 예시)

국토부 자료는 하루에 한 번 갱신됩니다. 아침에 한 번 돌리면 됩니다.

```cron
CRON_TZ=Asia/Seoul
40 7 * * * cd /path/to/jeonse-tracker && DATA_GO_KR_KEY=... /usr/bin/python3 run_daily.py >> data/run.log 2>&1
```

실행하면 표준출력으로 한 줄 요약(전체 변동률, 상승·하락 상위 구)이 나옵니다. 이 요약을 Slack이나 메일로 보내기 쉽습니다.

## 2-1. GitHub에서 매일 자동 실행 + 웹페이지로 보기

`.github/workflows/daily.yml`이 매일 07:40(KST)에 수집하고, 대시보드를 GitHub Pages에 게시합니다.

1. 이 폴더를 GitHub 저장소에 올립니다. 무료 플랜에서 Pages를 쓰려면 공개 저장소여야 합니다.
2. 저장소 **Settings → Secrets and variables → Actions**에서 `DATA_GO_KR_KEY` 시크릿에 인증키를 넣습니다.
3. **Settings → Pages → Build and deployment → Source**를 `GitHub Actions`로 바꿉니다.
4. **Actions → daily-jeonse → Run workflow**로 한 번 수동 실행합니다. 첫 실행은 13개월치를 받느라 30분 정도 걸립니다.
5. 페이지 주소는 `https://<계정>.github.io/<저장소>/`입니다.

누적 DB는 저장소에 커밋하지 않고 Actions 캐시에 보관합니다. 캐시가 사라지면(7일 넘게 실행이 없을 때 등) 다음 실행 때 13개월치를 자동으로 다시 받습니다. 이 경우 그날의 '오늘 신고'는 0으로 시작합니다.

## 3. 지표 정의 (왜 이렇게 보나)

- **전세**: 월세가 0인 계약만 셉니다.
- **신규계약만으로 시세 판단**: 갱신계약은 갱신요구권을 쓰면 5% 상한이 걸립니다. 그래서 시장가를 늦게 따라갑니다. 갱신 비중과 요구권 사용률은 따로 보여줍니다.
- **동일단지 변동 (메인 지표)**: 같은 단지·같은 전용면적끼리 최근 30일 중위가와 직전 30일 중위가를 비교합니다. 그 비율들에서 양 끝 10%를 뺀 평균을 씁니다. 전세가는 딱 떨어지는 금액이 많아 '변동 0'인 쌍이 몰리는데, 중위값을 쓰면 실제 데이터에서 0.00%에 고정되는 문제가 있었습니다. 단순 평균가는 그 달에 비싼 단지가 많이 거래됐는지에 따라 흔들리는데, 이 방식은 그 영향을 줄입니다. 비교 쌍이 `min_pairs`보다 적으면 표시하지 않습니다.
- **평당 중위가**: 신규 전세 보증금 ÷ 전용면적 × 3.3058 (만원)
- **전세가율**: 최근 180일 동안 같은 단지·평형의 신규 전세 중위가 ÷ 매매 중위가입니다. 해제된 매매는 제외합니다.
- **오늘 새로 잡힌 신고**: API에는 신고일이 없습니다. 그래서 각 거래가 DB에 처음 들어온 날(`first_seen`)을 기록해 대신 씁니다. 이 지표는 매일 돌려야 정확합니다.

- **동일단지 전세지수**: 매달 같은 단지·평형의 신규 전세 중위가를 직전 달과 비교한 비율(양 끝 10% 제외 평균)을 첫 달=100부터 이어 붙인 지수. 최대 3개 지역을 겹쳐 비교.
- **갱신계약 인상률**: 전세→전세 갱신의 종전 대비 인상률 분포(인하/동결/4.5% 미만/5% 상한/5% 초과)와, 같은 단지·평형에서 신규가 갱신보다 비싼 정도(신규-갱신 격차).

### 데이터 특성상 주의

- 실거래 신고기한은 계약 후 **30일**입니다. 그래서 최근 2~4주 구간은 건수가 계속 늘어납니다(차트 점선 구간). 이 때문에 매일 최근 3개월을 다시 수집합니다.
- 계약이 정정되거나 삭제돼 API에서 사라진 건은 `removed=1`로 표시하고 지표에서 뺍니다.
- API에는 거래 고유 ID가 없습니다. 그래서 거래 내용의 해시로 중복을 판별합니다.

## 구조

```
config.toml               지역·수집·분석 설정
run_daily.py              수집 → 분석 → 리포트 (CLI)
jeonse_tracker/api.py     data.go.kr 호출, 페이지네이션, 오류코드 처리
jeonse_tracker/db.py      SQLite 적재 (first_seen / removed 추적)
jeonse_tracker/analyze.py 지표 계산, 일별 스냅샷 저장
jeonse_tracker/report.py  정적 HTML 대시보드 (Chart.js CDN)
data/jeonse.db            누적 DB (snapshot 테이블에 날짜별 지표가 쌓임)
reports/                  jeonse_YYYY-MM-DD.html, latest.html
```

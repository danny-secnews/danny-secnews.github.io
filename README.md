# SecNews 보안정보 브리핑

국내외 보안·개인정보보호 소식을 매일 자동 수집해 정적 페이지와 RSS로 발행합니다.
GitHub Actions에서 Python 표준 라이브러리로 생성하고 GitHub Pages에서 서비스합니다.
홈과 목록은 같은 사이트의 발행 데이터만 읽습니다. 별도 API 키나 JavaScript 빌드 과정은 없습니다.

공개 주소: **https://danny-secnews.github.io**

```
새벽 첫 발행 → 08시대 보강 → GitHub Pages 공개 확인 → 오전 08:40까지 공개 목표
```

## 화면과 집계 기준

- 홈은 데이터가 있는 최신 일반호를 엽니다. 날짜나 그래프의 점을 선택해 지난 호로 이동할 수 있습니다.
  홈과 일일호는 긴급·중요·일반 순으로 정렬하며 동급이면 공식 기관, 변경, 최신순으로 보여 줍니다. 홈에서는 분야와 발행처를 선택한 뒤 긴급도로 좁혀 볼 수 있습니다.
- 긴급은 실제 악용·악용 목록 등재·즉시 조치 단서가 있는 기사, 중요는 보안 권고·취약점·사고 보도, 일반은 나머지 자료입니다. 제목과 출처, 추출한 CVE로 정한 읽기 순서이며 조직별 피해나 위험도를 판정하지 않습니다. 행사·소개, 부인·추정 표현과 단독 CVE 언급을 구분합니다. 분류 근거는 기사 아래에 표시합니다.
- 최근 7일 수록 이력과 추적용 매개변수를 제외한 주소, 제목, CVE 목록이 같으면 별도로 접습니다. 제목이나 CVE가 달라진 기사는 변경 표시와 함께 다시 싣습니다. 원문 본문만 바뀌면 탐지하지 못합니다. 서로 다른 주소의 보도는 제목이 같아도 보존합니다. 지난 호의 원래 기사와 그래프 합계는 보존하며 홈의 과거 분류에는 검색 색인을 사용합니다.
- 한 분야의 정원이 차면 긴급 기사를 먼저 싣고 공식 기관과 발행처별로 기회를 배분합니다. 같은 발행처의 여러 피드는 묶어서 셉니다. [정보원 선정과 점검 기록](tools/feed-sources.md)을 참고하세요.
- 그래프는 선택한 발행일과 앞선 6일 동안의 일반호 수록 건수를 합산합니다. 한 기사가 여러 호에 실리면
  각 호에 한 번씩 셉니다. 미발행일은 빈칸이며 두 주에 모두 값이 있을 때만 증감률을 표시합니다.
  주말·연휴 통합판은 분석 자료 아래에 따로 모읍니다.
- `/`로 통합 검색을 엽니다. 선택일 기준 7일·90일·1년 범위에서 기사와 분석을 제품명, CVE, 출처 또는 정책으로 찾습니다. 원문 주소가 같으면 한 번만 표시합니다. 월별 색인을 읽지 못하면 가능한 범위와 함께 기존 7일 뉴스 검색을 제공합니다.
- 홈의 **오늘 확인할 조치**는 공식 출처와 분석 글이 연결되고 검토 기한이 남은 조치를 3개까지 보여 줍니다. 운영자용·관리자용 문구를 복사할 수 있습니다.
- [주제별 보기](https://danny-secnews.github.io/topics/)에서 제품·정책 이력과 RSS를 확인할 수 있습니다. 관심 주제와 키워드 최대 10개는 브라우저에만 저장합니다. 검색어·구독 목록을 서버로 보내지 않습니다.
  북마크와 테마는 현재 브라우저의 로컬 저장소에만 보관합니다.
- KISA 주간과 법령·제도 페이지는 최근 발행분에서 각각 KISA 자료와 국내 정책 소식을 추려 표시합니다.
  자동 선별은 발행일 기준이고 각 행에는 원문 날짜를 표시합니다. 수동 작성 자료는 별도의 목록으로 유지합니다.
- 최신 일반호가 한국 날짜로 이틀 이상 지났거나 일부 데이터를 읽지 못하면 홈에 안내를 표시합니다.
  이 경우 Actions의 발행 로그와 `docs/data/manifest.json`, 해당 일자의 JSON을 확인하세요.

## 처음 설치할 때

1. **저장소 생성** — GitHub 계정 `danny-secnews`로 로그인한 뒤,
   저장소 이름을 정확히 **`danny-secnews.github.io`** 로 만듭니다. **Public**이어야 합니다.
   (이 이름이어야 주소에 `/저장소이름/` 경로가 붙지 않습니다.)

2. **파일 업로드**

   ```bash
   git init
   git add .
   git commit -m "init: 오늘의 보안이슈"
   git branch -M main
   git remote add origin https://github.com/danny-secnews/danny-secnews.github.io.git
   git push -u origin main
   ```

3. **Actions 쓰기 권한** — `Settings → Actions → General → Workflow permissions`
   → **Read and write permissions** → Save

4. **Pages 활성화** — `Settings → Pages`
   → Source: **Deploy from a branch** / Branch: **main** / 폴더: **/docs** → Save

5. **첫 발행** — `Actions → 오늘의 보안이슈 발행 → Run workflow`

`base_url`은 Actions에서 저장소 정보로 자동 보정되므로 손댈 필요가 없습니다.
나중에 커스텀 도메인을 붙이면 `feeds.json`의 `base_url`에 그 주소를 넣으면 되고,
그때는 자동 보정이 비활성화되어 입력한 값이 그대로 쓰입니다.

## 매일 하는 일

홈의 **링크 복사** 또는 데일리의 **카카오톡 공유용 링크 복사**를 누르면 해당 날짜의 고정 링크가 복사됩니다.

### 검색·주제·편집 운영

- [분석 자료의 변경 사항](https://danny-secnews.github.io/reviews/)은 매일 13시 27분(한국 시간)에 공식 근거 대조를 예약합니다. 기존 글 상단의 보충 정보와 근거 목록을 한 번에 갱신합니다. [자동 갱신과 변경 검토](tools/official-review.md)에 대상 추가, 오류 복구 및 확인 방법을 정리했습니다.
- 최신호 화면에서는 당일 뉴스보다 일찍 올라온 분석도 검색합니다. 이전 날짜로 이동하면 해당 날짜까지의 자료만 보여 줍니다. 각 분야에서 같은 날 발행한 새 분석은 홈에 최대 3건 표시합니다.
- 매월 1일 14시 43분에는 [유사 사이트 7곳 비교와 개선 계획](tools/peer-review.md)의 메뉴 변화와 SecNews 최근 30일 지표를 [Actions 요약](https://github.com/danny-secnews/danny-secnews.github.io/actions/workflows/official-review.yml)에 기록합니다. 비교 결과가 편집 권고로 자동 반영되지 않습니다.

- [편집 지침](tools/desk-guide.md)에 따라 검토한 근거와 정정·철회를 관리합니다. 기존 글의 주소와 전체 RSS는 유지합니다.
- [편집과 복원](tools/operations-guide.md)에 4주 편집 주기, 비공개 평가, 복원 훈련 절차가 있습니다. 한국 시간 목요일 10시 17분 예약 점검과 수동 실행에서 일정과 후보 수를 Actions 요약에 표시합니다. 편집 초안은 공개하지 않습니다.
- 새 일반호는 발행 과정에서 검색과 주제별 피드도 갱신합니다. 이 부가 작업이 실패하면 기존 색인과 피드를 보존하고 일반호를 먼저 발행합니다. 오류를 고친 뒤 `portal-manifest`를 수동 실행해 동기화합니다.
- 일반호·분석을 추가한 복사본에서 아래 순서로 다시 만듭니다. 각각 `--check`를 붙이면 일치 여부만 확인합니다. PR 검사는 새 분석 글의 필수 항목과 내부 경로도 확인합니다.

```text
python tools/build_manifest.py --no-nav
python scripts/desk.py
python scripts/search_index.py
python scripts/hub.py
python scripts/operations.py --verify-restore
```

- `node tools/search_quality.cjs`는 2026-12-30 기준 질문을 시험합니다. 색인 보관 기간이 지나면 해당 시점의 복사본을 사용하거나 표본을 갱신합니다. 실제 독자 평가와 장기 운영은 별도 집계합니다.
- 화면 변경에 문제가 생기면 홈과 공통 탐색 변경만 되돌리는 PR을 먼저 검증합니다. 이전 기사와 추가된 주제·구독 주소는 그대로 유지합니다.

### 아침 발행 운영

모두 한국 시간입니다. [GitHub 예약](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)은
부하에 따라 지연되거나 누락될 수 있습니다. 08:40은 독자가 사이트에서 읽을 수 있도록 정한 목표입니다.

| 시각 | 동작 |
|---|---|
| 02:17, 04:43 | GitHub Actions에서 오늘 호가 없으면 발행합니다. |
| 08:07 | GitHub Actions에서 새벽 호를 보강하거나 미발행 호를 만듭니다. |
| 08:12, 08:22, 08:32 | 등록된 Windows PC가 공개본과 main을 확인합니다. 둘 다 미발행이거나 보강이 필요하면 같은 Actions를 요청합니다. |
| 08:38, 08:40 | PC에서 공개 여부를 재확인합니다. 미발행이면 복구를 요청합니다. |
| 08:40 | GitHub에서도 누락 복구를 예약합니다. |

- 실제 실행 시점의 한국 날짜와 최신 main을 사용합니다. 08:00부터 08:35 전까지, 08:00 이전에 수집한 호만 한 번 보강합니다.
  이후에는 누락을 복구하며 완성된 호를 덮어쓰지 않습니다. 첫 생성 시각과 RSS 식별자는 보강해도 그대로입니다.
- 수집 0건, 보강 시 기존 분야 누락 또는 건수 절반 미만이면 자동 발행을 중단합니다. 다음 실행에서 다시 시도합니다.
  일자별 JSON, 본문과 최신호, 두 목록, RSS가 일치해야 커밋합니다. Pages에서도 같은 항목과 생성 시각을 확인합니다.
- [실행 내역](https://github.com/danny-secnews/danny-secnews.github.io/actions/workflows/daily.yml)에서
  `schedule`과 `workflow_dispatch`를 구분합니다. PC 요청도 후자로 기록됩니다.
  공개 확인이 실패하면 Pages 배포 상태를 먼저 봅니다. 이미 main이 최신이면 배포를 확인한 뒤 재시도합니다.
- 수동 실행은 기본 `auto`로 재점검합니다. `test`는 실제 피드로 생성·검증하고 커밋하지 않습니다.
  `force`는 수집 건수 감소 보호를 해제하고 오늘자 호를 다시 만듭니다. 0건은 추가로 `allow_empty`를 명시해야 허용됩니다.
- Windows 보조 실행은 별도 등록된 PC의 로그인 세션, 인터넷, 기존 GitHub 인증에 의존합니다.
  이 저장소를 복제하는 것만으로 작업이 설치되지 않습니다. PC가 꺼져 있어도 GitHub 예약 자체는 작동합니다.

### 발행·수집 상태 확인

홈에서 **발행·수집 상태**를 열면 최근 7일의 일별 기록, 최근 30일의 정시 확인 일수, 수집원별 결과를 볼 수 있습니다.
발행일을 바꾸면 해당 일자의 기록이 열립니다. 첫 화면에서는 오늘자 호가 없더라도 오늘의 실패 기록을 우선 표시합니다.

- 한국 시간 08:40:00까지 실제 사이트에서 기사 JSON, 본문, 최신호와 두 목록, RSS를 대조한 첫 성공을 정시로 셉니다.
  같은 날 보강해도 최초 수집·공개 확인 시각은 유지됩니다. 확인이 늦었다고 실제 발행도 늦었다고 단정할 수 없습니다.
  기록이 없으면 미확인으로 남깁니다. 2026년 12월 30일 초기 기록은 [수동 확인](https://github.com/danny-secnews/danny-secnews.github.io/actions/runs/52651272108)과
  [예약 확인](https://github.com/danny-secnews/danny-secnews.github.io/actions/runs/52673150148)의 검증 로그를 사용했습니다.
- 수집 주소별로 마지막 응답을 **정상·신규 없음·시간 초과·연결 오류·HTTP 오류·형식 오류**로 구분합니다.
  같은 주소는 한 차례 수집해 분야별로 분류합니다. 요청 실패 시 한 번 더 시도하며 두 번의 요청은 한 차례로 셉니다.
  읽음은 해석한 항목 수, 후보는 기간 내 기사 수, 선정은 분류·중복 제거·분야별 상한을 적용한 수입니다.
  정상 응답이지만 기간 내 기사가 없으면 신규 없음으로 표시합니다. 비어 있는 응답 본문, 인식할 수 없는 게시판은 형식 오류입니다.
- 같은 주소가 두 차례 연속 실패하면 홈과 Actions 요약에서 알려 줍니다. 수집을 생략한 실행은 연속 횟수에 영향을 주지 않습니다.
  먼저 해당 수집원의 원문 서비스와 응답 형식을 확인한 뒤 수동 실행에서 `probe`를 선택해 재점검합니다.
  `probe`는 실제 수집과 현재 공개본 확인을 수행하고 상태만 갱신합니다. 선정 수가 이미 공개한 기사 수와 다를 수 있습니다.
  `test`는 발행본과 상태를 모두 변경하지 않습니다. 발행이 필요하면 기본 `auto`를 사용합니다.
- `docs/data/monitor.json`은 최신 35일과 일별 최근 실행 20건을 보관합니다. 실패 시에도 깨끗한 별도 작업 트리에서
  이 파일만 반영합니다. 원문 응답, 요청 URL, 인증 정보와 예외 내용은 넣지 않습니다.
  예약 자체가 누락되거나 GitHub에 쓰지 못한 경우에는 새 기록이 생기지 않습니다. 이때 Actions와 Pages 실행 내역을 직접 확인합니다.

## 설정

`feeds.json` 하나만 고치면 됩니다. 응답하지 않는 피드는 자동으로 건너뜁니다.

| 항목 | 설명 |
|---|---|
| `categories[].feeds` | 수집원 목록. 카테고리째 추가·삭제 가능 |
| `lookback_hours` | 몇 시간 이내 기사만 수집할지 (기본 30시간 = 전일 기준) |
| `max_items_per_category` | 카테고리당 최대 노출 건수 |
| `publisher` · `official` | 같은 기관·매체를 묶는 발행처 이름과 공식 기관 여부 |
| `require_title_keywords` | 여러 주제를 다루는 출처에서 하나 이상 제목에 포함되어야 할 단어 |

CVE 번호는 제목·요약에서 자동 추출해 배지로 표시합니다.

## 로컬 실행

이미 발행된 데이터로 화면만 확인하려면 저장소 루트에서 아래 서버를 실행하고
[홈](http://127.0.0.1:8000/)을 엽니다. HTML을 직접 열면 브라우저에서 JSON 요청을 차단할 수 있습니다.

```bash
python -m http.server 8000 --bind 127.0.0.1 --directory docs
```

아래 발행 명령은 해당 일자의 데이터, 데일리 최신호와 RSS를 바꿉니다. 샘플 확인에는 별도 복사본을 사용하세요.

```bash
python3 scripts/build.py              # 실제 수집 후 생성
python3 tools/build_manifest.py       # 발행 목록 갱신
python3 tools/build_manifest.py --check  # 목록과 페이지 일치 확인
```

`scripts/build.py`는 샘플을 사용하는 `--mock`과 0건인 호도 만드는 `--allow-empty`를 지원합니다.

## 구조

```
feeds.json                  수집원·정책 설정
scripts/collect.py          RSS/Atom 수집·파싱·중복제거 (표준 라이브러리)
scripts/build.py            HTML·RSS 렌더링
scripts/publication.py      중복 방지·발행본과 실제 공개 상태 확인
scripts/monitor.py          발행 이력·수집원 점검 결과와 Actions 요약 생성
scripts/windows_watch.py    선택 사항인 Windows 보조 실행
tools/build_manifest.py     포털용 발행 목록 생성
.github/workflows/daily.yml 한국 시간 새벽 발행·아침 보강·누락 복구
docs/                       GitHub Pages 공개 디렉터리
  ├ index.html              홈 (자동 생성 대상에서 제외)
  ├ assets/                 화면, 스크립트, 글꼴과 이미지
  ├ daily/                  최신호 및 날짜별 고정 링크
  ├ kisa-cert/              KISA 공지 및 주간 리포트
  ├ law/                    정책 소식 및 법령·제도 분석
  ├ posts/                  이전 링크 호환
  ├ rss.xml                 구독용 피드
  └ data/                   원본 JSON 보관 (재가공·통계용)
```

Pretendard Variable 1.3.9를 자체 호스팅합니다. 라이선스는
[SIL Open Font License 1.1](docs/assets/pretendard-LICENSE.txt)입니다.

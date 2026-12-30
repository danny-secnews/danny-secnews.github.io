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
  주요 이슈는 분야별로 제목에 사고 관련 단어가 있거나 주요 표시가 붙은 항목을 우선합니다.
- 그래프는 선택한 발행일과 앞선 6일 동안의 일반호 수록 건수를 합산합니다. 한 기사가 여러 호에 실리면
  각 호에 한 번씩 셉니다. 미발행일은 빈칸이며 두 주에 모두 값이 있을 때만 증감률을 표시합니다.
  주말·연휴 통합판은 분석 자료 아래에 따로 모읍니다.
- 검색은 같은 7일간 원문 주소 중복을 제거한 뒤 제목, 출처, CVE 번호를 찾습니다. 단축키는 `/`입니다.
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

## 설정

`feeds.json` 하나만 고치면 됩니다. 응답하지 않는 피드는 자동으로 건너뜁니다.

| 항목 | 설명 |
|---|---|
| `categories[].feeds` | 수집원 목록. 카테고리째 추가·삭제 가능 |
| `lookback_hours` | 몇 시간 이내 기사만 수집할지 (기본 30시간 = 전일 기준) |
| `max_items_per_category` | 카테고리당 최대 노출 건수 |
| `highlight_keywords` | 포함 시 **주요** 배지가 붙고 상단으로 정렬되는 키워드 |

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

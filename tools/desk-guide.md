# SecNews 분석 자료와 추천 조치 관리

원본은 `content/desk.json`입니다. `docs/data/desk.json`은 사이트용으로 생성합니다. 원본도 공개 저장소에 있으므로 실명, 내부 장비 정보, 고객 데이터, 비공개 메모는 넣지 마세요.

## 새 분석을 추가할 때

새 글이 목록에 들어온 뒤 [공식 자료 자동 대조](official-review.md)에서 추적할 출처도 확인합니다. 자동 점검일은 편집자가 권고를 다시 검토한 날과 별도로 표시합니다.

1. 기존 분석 글의 주소는 그대로 두고 새 글을 정식 발행 경로에 추가합니다. 새 KISA 호에 적용되는 전용 PR 규칙을 따릅니다. 분석 글이 먼저 올라와도 목록과 데일리 발행은 유지됩니다.
2. 발행 목록에 들어온 글은 `audits`에서 분류합니다. 글의 상대 주소 `report`, 공통 항목 중 보완할 부분을 담은 `missing`, 검토 범위 `note`를 남깁니다. 분류되지 않은 글은 자동으로 검토 대기에 들어갑니다. 과거 글의 발행일과 현재 자료를 다시 확인한 날을 구분합니다.
3. `topics`에 제품 또는 정책 주제, 고정 식별자와 검색어를 둡니다. `events`에는 `id`, 주제 `topic`, 사건 `case_id`, 자료 유형 `type`, 원문 게시일 `date`, 제목, 링크, 요지, 원문 확인일 `reviewed`와 확인 상태 `state`를 기록합니다.
4. 한 사건에는 공식 `original` 1건과 필요한 만큼의 후속 `update`를 연결합니다. 그중 하나는 동일 사건을 설명하는 SecNews 분석 글의 전체 URL이어야 합니다. 발행한 글의 해당 부분과 공식 자료를 대조하세요. KISA 보안공지와 개인정보위 보도자료는 게시판과 게시물 번호로 구분합니다. 검색 화면 매개변수가 바뀌어도 같은 글입니다. 글 제목만으로 사건을 연결하지 않습니다.
5. 확인이 끝나면 `actions` 항목에 공식 공지의 이벤트 ID `notice`, 분석 글의 상대 주소 `report`와 다음 표의 내용을 입력합니다. 원문을 대조할 때만 `state`를 `verified`로 둡니다. 검토 전에는 `pending`을 씁니다. `verified`는 출처 대조를 뜻하며 사람의 승인 여부를 나타내지 않습니다.

| 필드 | 기록 기준 |
|---|---|
| `id`, `title` | 바뀌지 않는 식별자, 수행할 일을 담은 짧은 제목 |
| `target`, `impact` | 해당 조직·제품과 업무 영향, 적용 조건 |
| `action`, `evidence` | 담당자가 할 일과 조치 완료를 판단할 근거 |
| `deadline` | 권장 일정과 법정 기한의 성격을 구분하는 짧은 문장 |
| `reviewed`, `expires` | 실제 근거 확인일과 재검토가 필요하기 전 마지막 표시일. 한국 날짜 YYYY-MM-DD |
| `priority` | 양의 정수로 정한 표시 순서. 1부터 우선하며 홈에는 최대 3건 표시 |

공식 원문을 확인한 기록, 해당 글의 분석 이력, 공통 필수 항목이 모두 있어야 추천됩니다. 검토 대기와 유효기간 만료 시 추천은 제외하고 기존 분석 링크와 검토를 마친 공지 이력은 유지합니다. 글이 유효한지 다시 확인한 경우에만 확인일과 표시 기한을 조정합니다.

## 신규 분석 PR 검사

`scripts/report_check.py`는 PR에서 추가된 분석 HTML만 검사합니다. 목록 `index.html`과 기존 문서는 제외합니다. KISA 새 호는 기존 호별 JSON의 `checks.kisa.checked_at`과 각 항목의 `priority.target`, 열람한 HTTPS `sources`, `remediation`, `verification`을 읽습니다. 기존 KISA 양식과 전용 검사는 유지합니다.

법령·제도 글은 독자가 보는 본문에 아래처럼 표시합니다. 실제 원문 주소, 확인일과 조치 내용으로 바꾸세요. 확인일은 한국 날짜로 오늘까지 유효합니다.

```html
<p data-report-field="target">고객정보 조회 API 운영 팀</p>
<a data-report-field="source" href="https://www.law.go.kr/법령/개인정보보호법">개인정보 보호법</a>
<p data-report-field="action">역할별 조회 권한과 승인 범위를 대조합니다.</p>
<p data-report-field="evidence">승인 범위를 벗어난 요청의 차단 기록을 확인합니다.</p>
<time data-report-field="reviewed" datetime="2026-12-30">2026년 12월 30일</time>
```

PR과 같은 범위로 확인하려면 `git diff --name-only -z --diff-filter=A --no-renames origin/main...HEAD -- docs/kisa-cert docs/law | python -B scripts/report_check.py`를 실행합니다. 검사는 누락과 형식을 확인합니다. 근거의 내용과 조치의 적절성은 별도로 대조합니다.

## 잘못 묶은 공지와 정정 처리

- 동일 주제의 다른 사건을 분리할 때 해당 기록에 새 `case_id`를 지정하고 새 묶음의 최초 공지를 `original`로 둡니다. 관련 분석 글과 권고의 연결도 확인합니다. 기존 이벤트 ID와 공개 URL은 유지합니다.
- 오류가 확인되면 같은 사건에 `correction` 이벤트를 추가합니다. 바뀐 내용과 사유를 `note`에 쓰고 실제 정정일과 확인일을 남깁니다. 기존 조치는 추천에서 빠집니다. 조치를 바로잡은 뒤 재검토하고 `revision`에 최신 정정 이벤트 ID를 기록해야 다시 표시됩니다.
- 권고가 철회되면 `withdrawal` 이벤트를 추가합니다. 해당 사건의 조치를 다시 노출하지 않습니다. 새로운 공식 권고에는 별도 사건을 사용하세요.
- 사건과 이벤트의 식별자는 영문 소문자·숫자·하이픈을 사용합니다. 다른 기관의 공지를 추가할 때는 `scripts/desk.py`의 `SOURCES`와 `official()` 규칙, 정상·오류 시험을 함께 검토합니다.

## 발행 전 검증

발행 목록까지 갱신된 작업 사본에서 실행합니다. `--check`는 생성물과 원본의 차이를 검사합니다. 기준일은 발행 목록의 최신 날짜이며, 기간 경계를 시험할 때는 별도 복사본에서 `--date YYYY-MM-DD`를 사용할 수 있습니다.

```text
python -B scripts/desk.py
python -B scripts/desk.py --check
python -B -m unittest discover -s scripts -p test_desk.py
python -B scripts/hub.py
python -B scripts/hub.py --check
```

공식 링크가 맞아도 자동 검증만으로 사실관계까지 판정할 수는 없습니다. 원문, 추천 카드, 주제별 이력, 구독 피드를 배포 전에 같은 기준일로 대조합니다.

## 최초 자료의 확인 범위

2026년 12월 30일에 KISA의 [BIG-IP 별도 공지](https://www.boho.or.kr/kr/bbs/view.do?bbsId=B0000133&menuNo=205020&nttId=73318), [BIG-IP 12월 21일 공지](https://www.boho.or.kr/kr/bbs/view.do?bbsId=B0000133&menuNo=205020&nttId=73340), [ServiceNow 공지](https://www.boho.or.kr/kr/bbs/view.do?bbsId=B0000133&menuNo=205020&nttId=73344)를 대조했습니다. 개인정보 사례는 [개인정보위 조사 결과](https://pipc.go.kr/np/cop/bbs/selectBoardArticle.do?bbsId=BS074&mCode=C020010000&nttId=12759)와 [API 보호 권고](https://pipc.go.kr/np/cop/bbs/selectBoardArticle.do?bbsId=BS074&nttId=12241)를 확인했습니다.

초기 조치의 표시 기한은 재검토를 위해 2027년 1월 12일까지로 잡았습니다. 이 날짜는 사이트 편집 일정입니다. 담당 팀, 증빙 방법과 업무 일정은 SecNews의 제안입니다.

2026년 12월 30일에 기존 7건도 보강했습니다. 9월 주간지 4건은 [별도 보완 자료](../content/kisa-reviews.json)에 원문과 조치·증빙을 모아 [주간지 생성 절차](kisa/README.md)로 반영합니다. 법령·대응 글 3건은 각 본문에 적용 시점과 증빙을 표시합니다. 기존 발행일을 유지하고 과거 자료를 홈 추천에 자동으로 올리지 않습니다.

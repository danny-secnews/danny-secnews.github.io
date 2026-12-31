# 기존 분석의 공식 자료 자동 갱신

[변경 사항 보기](https://danny-secnews.github.io/reviews/) · [실행과 결과](https://github.com/danny-secnews/danny-secnews.github.io/actions/workflows/official-review.yml) · [편집 지침](desk-guide.md) · [월간 사이트 비교](peer-review.md)

## 독자가 보는 정보

기존 글 상단에 **자동 대조일**과 바뀔 수 있는 사실을 보여 줍니다. **공식 근거 보기**에서 확인한 자료, 이전 대조와의 차이, 다시 확인할 항목과 해당 원문까지 이동합니다. 홈페이지 분석 자료와 KISA·법령 목록에서도 전체 결과를 엽니다. 목록은 자바스크립트 없이도 읽을 수 있습니다. 자동 점검일과 편집 검토일, 법령판의 시행일과 개별 의무의 적용일을 구분합니다.

- KISA 보호나라와 개인정보위 게시물은 게시판·글 번호로 대조합니다. 제목, 게시일, 본문, 참고 링크, 표시된 첨부명 변화가 대상입니다. 첨부파일 자체의 교체나 내용은 확인하지 않습니다. 조회수와 이동 메뉴는 제외합니다.
- 법령은 [국가법령정보센터](https://www.law.go.kr/)에서 현재 시행 중인 판을 찾아 법령 번호와 본문을 다시 대조합니다. 위탁·국외 이전·자동화된 결정까지 포함해 4개 법령의 41개 핵심 조문을 18개 주제로 묶었습니다. 시행일이나 공포번호만 바뀌면 요약을 교체하고, 지정 조문 내용이 바뀌면 검토 대상으로 남깁니다. 개정안, 시행 예정판, 관련 고시나 부칙 전체를 포괄하지 않습니다.
- [CISA KEV](https://github.com/cisagov/kev-data)는 분석 글과 호별 원본의 명시된 CVE 번호만 대조합니다. 9월 28일 호의 축약 범위 6건은 [Adobe 공지](https://www.adobe.com/trust/security/products/commerce/apsb26-92.html)로 확인했습니다. 수량만 나오는 다른 번호는 추측하지 않습니다. 이전 목록의 등재일, 새로 일치한 번호, 더 이상 일치하지 않는 번호를 비교합니다. 최초 발행 당시 전체 대조 기록이 있으면 그때의 개별 상태와도 비교합니다. 미등재는 안전하다는 뜻이 아닙니다.
- [PostgreSQL](https://www.postgresql.org/support/versioning/) 버전표를 연결한 분석은 지원 종료와 지원 중인 계열의 최신 버전을 표시합니다. 그 밖의 공급사 공지는 개별 검토 대상입니다.
- 점검 대상이 없는 새 글은 출처 등록 대기로 표시합니다. 최초 대조는 이후 비교의 기준입니다. 과거의 모든 원문 변경을 복원하지 않습니다.

## 실행과 복구

- 한국 시간 매일 13시 27분에 공식 근거, 매월 1일 14시 43분에 [유사 사이트 비교](peer-review.md)를 예약합니다. 아침 발행과 서로 다른 워크플로입니다. GitHub 예약 시간은 [실행 지연](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)이 있을 수 있습니다.
- `main`에서 수동으로 실행할 때 `official`은 공식 근거, `peers`는 메뉴와 30일 통계입니다. 기본 시험 모드는 요약만 남깁니다. 시험 옵션을 해제하면 검증에 성공한 지정 파일만 일반 푸시합니다. 동시 변경이 있으면 실행을 다시 시작해 최신 근거를 대조합니다. 강제 푸시하지 않습니다.
- 공식 자료의 수집 실패는 해당 출처만 마지막 확인 결과와 확인일을 유지합니다. 이미 감지한 변경도 유지합니다. 전체 실패 시 커밋하지 않습니다. 점검이 이틀 넘게 밀리면 사이트에 안내합니다. 원문이 변한 공지를 사용하는 홈·주제 추천이나 관련 조문 변경이 있는 글의 추천은 재검토까지 보류합니다. 단순 접속 실패로 권고를 철회하지 않습니다.
- 공개할 파일은 `docs/data/reviews.json`과 `docs/reviews/index.html`입니다. 두 파일이 실제 사이트와 일치하는지 확인합니다. GitHub 토큰의 푸시만으로 Pages 빌드가 [시작되지 않을 수 있어](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site), 불일치가 지속되면 기존 브랜치의 [Pages 빌드](https://docs.github.com/en/rest/pages/pages#request-a-github-pages-build)를 한 번 요청합니다. 그 뒤에도 다르면 실행 실패로 표시합니다.
- 이전 근거와 대조 기록은 `content/review-state.json`과 Git 이력에서 확인합니다. 외부 원문은 저장하지 않습니다. 월간 메뉴 기록은 `content/peer-state.json`에만 있습니다. 공개 저장소이므로 내부 메모나 개인 정보는 쓰지 않습니다.
- 문제가 있으면 자동 대조 워크플로만 일시 중지하고 문제가 생긴 커밋의 지정 파일만 되돌리는 PR을 검증합니다. 아침 발행과 이전 글 주소는 그대로 둡니다. 대조표를 읽지 못해도 본문을 볼 수 있습니다.

## 변경 확인과 처리

1. Actions 요약에서 바뀐 출처와 연결된 모든 글을 찾습니다. 같은 기관 게시물이나 조문을 쓰는 글에 동일한 검토 ID가 나옵니다. 직전 분석과 원문·개정 근거·현재 권고를 대조합니다. 오류나 철회라면 편집 지침에 따라 정정·철회 이력을 남깁니다. 자동 대조가 권고의 유효기간을 늘리지는 않습니다.
2. 확인한 변경 한 건에 대해서만 `python -B scripts/official_review.py --accept REVIEW_ID`를 실행합니다. 원문이 다시 바뀌었거나 마지막 점검에 실패한 ID는 거부합니다. 동일 원문을 공유하는 모든 글의 보류가 한 번에 풀리므로 관련 글을 전부 검토합니다. 새 대조 없이 검토일을 오늘로 바꾸지 않습니다.
3. `python -B scripts/official_review.py --check`와 아래 시험을 통과한 뒤 변경을 PR로 반영합니다. KISA 호별 원본 수정은 [별도 PR 범위 규칙](kisa/README.md)을 지킵니다.
4. 새로운 분석은 포털 목록에 추가되면 다음 점검에서 자동 인식합니다. 공식 게시물은 원문 링크를, 새 법령 주제는 `scripts/review_law.py`의 GROUPS와 REPORTS에 현행 조문을 추가합니다. 새 기관 추가 시 허용 주소, 응답 검증, 고장 및 복구 시험도 함께 갱신합니다.

```text
python -B -m unittest discover -s scripts -p "test_*review*.py"
python -B scripts/official_review.py --refresh --output ../official-summary.md
python -B scripts/official_review.py --check
python -B scripts/operations.py --verify-restore
```

`--refresh`는 외부 요청 후 현재 작업 사본에 결과를 씁니다. 나머지 시험과 `--check`는 오프라인입니다.

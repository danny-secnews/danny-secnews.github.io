# SecNews 편집과 복원

## 매주 편집 대기열 확인

저장소 최상위에서 실행합니다. 출력 폴더는 저장소 밖을 선택합니다. 기존 파일은 덮어쓰지 않습니다.

```powershell
python -B scripts/operations.py --output ../editorial.md
```

- 한국 날짜로 2027년 1월 1일부터 28일이 한 주기입니다. 7·21일차에는 KISA, 14일차에는 개인정보 사례, 28일차에는 운영 평가를 확인합니다. `--date 2027-01-21`을 붙이면 해당 날짜 기준으로 연습할 수 있습니다.
- 최근 28일 일반호에 실린 보호나라 보안공지와 개인정보위 보도자료 중 공식 게시판과 공지 번호가 일치하는 자료를 추립니다. 이미 분석에서 인용한 원문과 중복을 뺍니다. 발행 실적은 해당 주기의 KISA·법령 분석 목록 건수입니다. 법령 글이 실제 개인정보 사례인지 편집자가 확인합니다.
- 후보가 없거나 일반호가 빠졌으면 발행·수집 상태와 공식 원문을 대조합니다. 검토 전에는 추천을 보류합니다. 부재 중에도 일반호 자동화는 유지합니다. Actions 요약에는 일정과 집계, 최근 7일의 공개 확인 내역만 남습니다.
- 복귀 시 정정과 수집 실패부터 처리합니다. 원문과 대상, 기한 근거, 완료 확인 방법을 검토한 뒤 [KISA 도구](kisa/README.md)로 호를 작성하거나 법령 사례를 작성합니다. KISA 호 데이터와 발행 HTML은 두 경로만 바꾸는 별도 PR로 검사합니다. 분석이 목록에 반영된 뒤 [편집 지침](desk-guide.md)에 따라 조치와 정정 이력을 별도 검토합니다. 초안 자체를 커밋하지 않습니다.

## 4주마다 기능 유지 여부 결정

비공개 측정 파일 `../metrics.json`에 아래처럼 최근 한두 회차의 합계만 오래된 순서로 적습니다. 숫자를 확인하지 못하면 `null`을 유지합니다. 이름, 검색어, 자산 목록은 기록하지 않습니다.

```json
{"rounds":[{"editing_minutes":null,"shared_in_180s":null,"returned_two_weeks":null}]}
```

```powershell
python -B scripts/operations.py --output ../review.md --metrics ../metrics.json
```

4주 편집 480분 이내, 5명 중 4명 이상이 180초 이내 정확한 조치와 원문 공유, 5명 중 3명 이상이 서로 다른 두 주에 자발적으로 재사용하는 것이 목표입니다. 두 화면을 비교할 때는 비슷한 두 과제를 주고 참여자별로 화면 순서를 바꿉니다. 같은 지표가 개선 후에도 두 번 연속 미달하면 해당 기능 확대를 보류합니다. 미측정 값은 실패 횟수에 넣지 않습니다. 측정 파일은 로컬에서만 처리합니다.

## 7일 부재와 복원 훈련

```powershell
python -B -m unittest discover -s scripts -p test_operations.py
```

시험은 7일치 모의 입력에서 한 번의 수집 누락과 마감 후 확인, 실패 후 재확인, 검토 대기 초안과 공개 폴더 분리를 확인합니다. 실제 예약 결과는 운영 기록에서 따로 봅니다.

아래 명령은 현재 로컬 `main`을 백업합니다. 먼저 운영 커밋과 일치하는지 확인하고 기존에 없는 파일명과 전용 복원 경로를 사용합니다.

```powershell
git rev-parse main
git bundle create ../secnews-main.bundle main
git bundle verify ../secnews-main.bundle
git clone -b main ../secnews-main.bundle ../secnews-restore
git -C ../secnews-restore rev-parse HEAD
git -C ../secnews-restore fsck --full
python -B ../secnews-restore/scripts/operations.py --verify-restore
```

두 커밋이 같아야 합니다. 마지막 검사는 일반호별 데이터와 건수, 최신 본문·목록·RSS, 정적 HTML의 내부 링크와 파일 경로를 확인합니다. 외부 접속과 운영 변경은 없습니다. 복원을 시작한 시각부터 검사 종료까지 60분 이내가 목표입니다. 운영 장애가 나면 최신 기사와 수정 이력을 보존하고 문제가 생긴 변경만 별도 PR에서 되돌린 뒤 공개본과 발행 기록을 다시 확인합니다.

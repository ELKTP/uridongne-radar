# 우리동네레이다 — 프로젝트 지침

내 생활권과 관심 장소(spot)의 행사·혜택을 찾아 검증하고 지도에 보여 주는 웹 서비스다.
시범 지역은 서울 종로구(광화문 일대)다. 한 사람이 개발하고 운영한다.

## 우선순위

충돌하면 위가 이긴다.

1. 허용된 경로만 쓴다 (아래 "절대 하지 않는 것")
2. 누락을 최소화한다
3. 거짓을 막는다
4. 비용을 아낀다

수집 범위는 줄이지 않는다. 자동화가 어렵거나 막히면 그 채널을 사람 확인 경로로 돌린다.

## 세션을 시작할 때

1. `PROGRESS.md`를 읽어 지금 어느 주차의 무엇을 하는 중인지 확인한다.
2. 아래 표에서 이번 작업에 해당하는 문서만 읽는다. 전부 읽지 않는다.
3. 할 일을 3~7줄로 말하고 시작한다.

## 문서

| 문서 | 읽을 때 |
| --- | --- |
| `docs/01-제품-범위.md` | 무엇을 만들고 무엇을 만들지 않는지 헷갈릴 때 |
| `docs/02-아키텍처.md` | 폴더 구조, 실행 환경, 환경 변수, 비용 상한을 다룰 때 |
| `docs/03-데이터모델.md` | 테이블·상태값을 만들거나 바꿀 때 |
| `docs/04-수집-판정.md` | 수집기, 추출, 탐색, 판정, 재확인을 구현할 때 |
| `docs/05-화면-알림.md` | 화면, 추천, 웹 푸시, 제보·신고를 구현할 때 |
| `docs/06-일정-완료기준.md` | 주차 작업을 시작하거나 끝낼 때 |
| `docs/07-사람이-할-일.md` | 키 발급·승인처럼 사람이 해야 하는 일이 나올 때 |
| `docs/08-에이전트-구조.md` | 서브에이전트에 일을 맡기거나 서비스 내부 LLM 호출을 설계할 때 |
| `prompts/runtime/` | 서비스가 실행 중에 쓰는 LLM 프롬프트 원문 |
| `data/seed/` | 감시 목록, spot, 장소 사전의 초기 데이터 |

문서끼리 어긋나면 `docs/01-제품-범위.md`의 "결정 기록"이 기준이다. 그래도 정할 수 없으면 추측하지 말고 묻는다.

## 절대 하지 않는 것

누락을 줄이기 위해서라도 어기지 않는다. 막히면 우회하지 말고 사람 확인 경로로 돌린다.

- 접속 차단 우회: 프록시 회전, 브라우저 위장, 캡차 회피, 차단 해제 상품
- robots.txt가 불허한 호스트의 자동 수집
- 로그인·회원 전용 영역 수집, 비공개 API 호출
- 인스타그램·틱톡·당근·네이버 카페·밴드의 비공식 수집 도구, 수집 대행 서비스, 다계정 운용
- 팝업 정보 앱·예매처·당근 등 다른 서비스 목록의 복제
- 네이버·카카오 검색 API의 자동 사용 (약관 확인 전)
- 검색 요약문이나 모델 요약을 근거로 한 값 저장
- 기사 본문·사진의 저장, 개인의 후기 글·사진의 재게시
- 담당자 실명·개인 연락처, 참가자·당첨자 명단, SNS 작성자 계정명의 화면 노출
- 집회·시위의 수집, 소득·재산 정보 수집, 자격 자동 판정, 신청 대행
- 비밀값(API 키, 서비스 키)을 코드·로그·커밋에 남기기

## 사람에게 넘기는 일

외부에 영향을 주는 일은 직접 하지 않는다. 필요한 내용을 정리해 사용자에게 요청하고 `docs/07-사람이-할-일.md`에 적는다.

- 가입, 결제, API 키 발급, 앱 검수 신청
- 공공데이터 제공신청, 정보공개청구, 기관 문의
- 운영 데이터베이스의 삭제·초기화, 실제 사용자에게 가는 알림 발송
- 유료 호출의 월 상한 변경

## 일하는 방식

- 사용자는 비전공 1인 개발자다. 한국어로 설명하고, 전문 용어는 처음 나올 때 한 줄로 풀어 쓴다.
- 작게 만들고 바로 실행해 확인한다. 실행해 보지 않은 것을 됐다고 말하지 않는다.
- 확인하지 못한 것은 "미확인"이라고 적는다. 외부 API의 형식·한도·가격은 기억으로 쓰지 말고 공식 문서를 열어 확인한다.
- 수집기는 저장해 둔 표본 파일(`tests/fixtures/`)로 먼저 시험하고, 실제 사이트에는 마지막에 소량만 요청한다.
- 유료 호출(LLM, 검색, X)을 쓰는 코드는 실행 전에 예상 호출 수와 비용을 말한다.
- 날짜 계산은 모두 한국 시간(Asia/Seoul) 기준이다.
- 작업 단위가 끝나면 무엇을 바꿨는지 요약하고, 커밋할지 묻는다.
- 세션을 끝낼 때 `/wrap-up`으로 `PROGRESS.md`를 갱신한다.

## 서브에이전트

정의는 `.claude/agents/`에 있다. 쓰는 기준은 `docs/08-에이전트-구조.md`를 따른다.

- `site-surveyor`: 새 사이트를 수집 대상으로 넣기 전 실사
- `collector-dev`: 채널별 수집기 구현
- `pipeline-dev`: 추출, 검사, 탐색, 판정, 재확인 구현
- `web-dev`: 화면, 로그인, 추천, 웹 푸시 구현
- `rule-auditor`: 금지 사항과 완료 기준 점검 (읽기 전용)

작은 수정은 서브에이전트에 넘기지 않고 직접 한다.

## 명령

프로젝트를 만들면서 실제 명령으로 채운다.

Python은 프로젝트 폴더의 가상 환경(`.venv`)을 쓴다. 처음 한 번: `python -m venv .venv` 후 `.venv\Scripts\pip install -r requirements.txt`.

- 웹 실행: `cd web` 후 `npm run dev` (빌드 확인은 `npm run build`)
- 감시 목록·spot 적재: `.venv\Scripts\python -m collector.jobs.load_seed` (시범 지역은 `data/seed/registry.yaml`·`spots.yaml`, 그 밖의 지역은 `data/seed/regions/<지역 id>.yaml` 한 파일에 spot·등급 올림(promote)·공식 채널. 지역 파일이 있는 곳은 상태가 running 으로 올라감)
- 수집기 실행: `.venv\Scripts\python -m collector.jobs.collect_apis` (공공 API 11종: 서울시 문화행사·공공서비스예약·세종문화회관 공연·관광공사 축제·문화포털 공연전시·경기도 문화 행사·전국 표준데이터 3종(공연행사·문화축제·평생학습강좌)·혜택·지자체복지. 요청 약 150건에 처음 보는 행사의 상세가 더해져 5~25분. `--dry-run`은 DB에 쓰지 않음, `--cache`는 받아 둔 응답 사용, `--only <출처 id>`)
- 게시판 수집(본인 PC 전용): `.venv\Scripts\python -m collector.jobs.collect_boards` (종로구립도서관·서대문구립도서관·서울도서관·서울시립미술관 교육·행사·서대문문화체육회관 공연·경기도교육청 도서관 11곳·인천광역시교육청 도서관 8곳·인천문화재단 문화행사·인천시 온라인통합예약·안양문화예술재단·군포문화재단. 게시판마다 요청 2~90건·1~5분, 인천문화재단은 첫 실행만 상세를 모두 열어 10분 안팎. `--dry-run`, `--limit N`, `--only <출처 id>`)
- 도서관 좌표 적재: `.venv\Scripts\python -m collector.jobs.load_library_places`
- 실사용 표본 받기: `.venv\Scripts\python -m collector.jobs.survey_fetch <채널 id> <저장 이름>=<주소>`
- LLM 추출(유료, 본인 PC): `.venv\Scripts\python -m collector.jobs.extract_notices` (도서관 글의 대상·참가비·신청 방법. 30건에 약 0.1달러. `--dry-run`은 호출 없이 건수만, `--limit N`, `--force`)
- 웹 검색 탐색(유료): `.venv\Scripts\python -m collector.jobs.discover_web` (spot 11곳·검색 33회에 최대 1달러. 오늘 이미 탐색한 spot 은 건너뜀. `--dry-run`은 호출 없이 검색어와 예상 비용만, `--spot <id>`, `--force`)
- 미뤄 둔 기관 누리집 열기(유료, 본인 PC 전용): `.venv\Scripts\python -m collector.jobs.read_deferred` (정기 실행이 열지 않고 미룬 기관 누리집 주소를 열어 언급을 뽑고, 감시 목록 공식 채널의 글은 공지로 읽어 '공지확인' 항목으로 넣고, 과제를 닫음. 호스트당 3쪽·전체 30쪽까지, 밤에는 쉼, 차단 응답을 받은 호스트는 멈춤. 쪽당 약 0.003달러. `--dry-run`)
- 본인 PC 하루 작업 묶음: `scripts\pc-daily.cmd` (게시판 수집 → GitHub 이 못 받은 공공 API 다시 받기(`collect_apis --stale-hours 20`) → 장소·관심 장소 잇기 → 관심 장소 합치기 → LLM 추출 → 미뤄 둔 기관 누리집 열기. 작업 스케줄러가 09:30·13:30·19:30 에 시작하고, 낮에 한 번 끝내면 그날의 나머지는 건너뜀(`tmp\pc-daily.done`). 기록은 `tmp\pc-daily.log`)
- GitHub 실행 깨우기(본인 PC): `scripts\gh-trigger.cmd collect-apis.yml` 또는 `onboard.yml` (GitHub 의 예약 실행이 늦거나 빠져서, PC 의 작업 스케줄러가 대신 깨운다. 작업 이름: uridongne-radar-wake-collect(매일 08:50), uridongne-radar-wake-onboard(30분마다), uridongne-radar-daily(매일 09:30·13:30·19:30, PC 하루 작업, 제한 1시간). 기록은 `tmp\gh-trigger.log`)
- 문화시설로 장소·관심 장소 채우기(무료): `.venv\Scripts\python -m collector.jobs.load_facilities` (한국문화정보원 문화시설 조회서비스. 수도권의 공연장·미술관·박물관·문화회관·도서관을 장소 사전과 spot 에 넣음. 한 번에 상세 400곳·약 20분, 이미 넣은 곳은 건너뛰므로 여러 번 나눠 돌림. `--limit N`, `--dry-run`)
- 관광지로 장소·관심 장소 채우기(무료): `.venv\Scripts\python -m collector.jobs.load_attractions` (한국관광공사 관광정보 서비스의 관광지(contentTypeId 12). 수도권 약 2,500곳을 id `ta-…`, 등급 하로 넣음. 문화시설(kc-)처럼 고른 사람이 생기거나 등급을 상·중으로 올린 곳만 탐색. 이미 같은 이름의 관심 장소가 있으면 넣지 않음. 요청 약 30건, 2분. `--dry-run`)
- 행사가 열리는 장소를 관심 장소와 잇기(무료): `.venv\Scripts\python -m collector.jobs.promote_places` (관심 장소의 세부 공간은 그 관심 장소에 잇고, 어디에도 속하지 않는데 행사가 한 번이라도 열린 장소는 건물 단위 이름으로 새 관심 장소(id `pl-…`, 등급 하, 고르거나 등급을 올리기 전에는 탐색 안 함)로 올린 뒤, 항목의 빈 관심 장소 칸을 채움. PC 하루 작업에서 매일 돎. `--dry-run`, `--min N`)
- 관심 장소를 건물·공원 단위로 합치기(무료): `.venv\Scripts\python -m collector.jobs.merge_spots` (도로명주소가 같고 앞 이름이 같은 것, 다른 관심 장소 이름으로 시작하고 300m 안인 것은 바로 합침. 주소는 같은데 이름이 다른 묶음은 운영 화면 과제(merge_approval)로 올려 '끝냄'으로 닫힌 것만 합침. 합쳐진 쪽은 지우지 않고 merged 로 표시. `0007_spot_merge.sql` 적용 전에는 아무것도 바꾸지 않음. PC 하루 작업에서 매일 돎. `--dry-run`)
- 지표 집계(무료): `.venv\Scripts\python -m collector.jobs.metrics` (경로 지정률·가동률·사람 확인 대기·채널별 최종 점검일을 계산해 서비스 안내 화면에 공개. 관심 장소 등록자 수도 맞춤. 정기 실행에서 매일 돎. `--dry-run`)
- 정답 채점(무료): `.venv\Scripts\python -m collector.jobs.score_golden` (`data/golden/` 의 확정된 정답과 DB 를 비교)
- 새 지역의 첫 조사(유료): `.venv\Scripts\python -m collector.jobs.onboard_regions` (거주·관심 지역으로 고른 사람이 처음 생긴 지역에 spot 을 만들고 바로 탐색. 지역 하나에 검색 3~12회, 약 0.1~0.4달러. GitHub 에서 20분마다 돎. `--dry-run`)
- 대조·판정(무료): `.venv\Scripts\python -m collector.jobs.judge_candidates` (후보 합치기 → 공지확인 항목과 대조 → 규칙 판정. `--dry-run`은 바꿀 내용만 보여 줌. 정기 실행에서도 매일 돎)
- 운영 화면(사람 확인 입력, 본인 PC): `.venv\Scripts\python -m collector.jobs.review_app` (http://127.0.0.1:8765 이 열림. 끝낼 때 Ctrl+C. 과제 목록·새 항목 입력(공지 / 언론 보도 / 블로그)·장소 추가)
- 감시 목록 점검: `.venv\Scripts\python -m collector.jobs.check_registry`
- 시험 실행: `.venv\Scripts\python -m pytest`
- 판정 시험: `.venv\Scripts\python -m pytest tests/rules`

웹은 Next.js 16이다. 이전 판과 달라진 점이 많으므로 화면 코드를 쓰기 전에 `web/AGENTS.md`의 안내대로 `web/node_modules/next/dist/docs/`의 해당 문서를 읽는다.

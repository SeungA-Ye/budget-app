# 나만의 용돈 기입장 (budget_app)

경남 코디세이 AI 올인원 1기 · 미션 2-1 「나만의 용돈 기입장 프로그램 만들기」 결과물입니다.
Python 표준 라이브러리만으로 만든 **파일 저장 방식의 가계부 콘솔 프로그램**입니다.

- 작성자: 예승아 (GitHub: SeungA-Ye)
- 개발 환경: Python 3.10 이상, 외부 라이브러리 없음 (`pip install` 필요 없음)
- 확인한 환경: Windows + VS Code + PowerShell

---

## 1. 한눈에 보기

| 항목 | 내용 |
|---|---|
| 실행 형식 | `python -m budget_app <명령> [옵션]` |
| 기능 | add, list, search, summary, budget, category, update, delete, import, export (+ 보너스 backup) |
| 저장 형식 | JSONL (한 줄에 JSON 하나), 파일 3개 |
| 저장 위치 | 기본 `./data` 폴더, `--data-dir` 옵션으로 변경 가능 |
| 구조 | 모델 / 저장소 / 서비스 / CLI 4계층 + 데코레이터 + 오류 모듈 |
| 핵심 기술 | 제너레이터(`yield`) 스트리밍, 데코레이터, 타입 힌트, dataclass |

## 2. 실행 방법

프로젝트 폴더(이 README 가 있는 폴더)에서 PowerShell 을 열고 실행합니다.

```powershell
python --version                      # 3.10 이상인지 확인
python -m budget_app --help           # 전체 명령 보기
python -m budget_app add --help       # 명령별 사용법 보기 (모든 명령에 --help 가 있습니다)
```

설치할 것은 없습니다. 처음 실행하면 `data` 폴더와 저장 파일 3개가 자동으로 만들어집니다.

### 빠른 체험 (복사해서 순서대로 실행)

```powershell
python -m budget_app import --from samples/import_sample.csv
python -m budget_app list --limit 3
python -m budget_app budget set --month 2024-01 --amount 500000
python -m budget_app summary --month 2024-01 --top 3
python -m budget_app export --out export.csv --month 2024-01
```

## 3. 명령 예시와 실행 결과

아래 결과는 빈 상태에서 `add` 로 1건을 입력한 뒤 `samples/import_sample.csv` 를 import 한 상태(총 6건) 기준입니다.

### 3-1. add (대화형 입력)

```text
PS> python -m budget_app add
날짜(YYYY-MM-DD): 2024-01-15
타입(income/expense): expense
카테고리: food
금액(양수): 15000
메모(선택): 점심
태그(쉼표로 구분, 없으면 엔터): meal
[저장 완료] id=TX-000001
```

잘못 입력하면 오류와 힌트를 보여 주고 **같은 항목을 다시 묻습니다.**

```text
날짜(YYYY-MM-DD): 2024/01/15
[오류] 날짜 형식이 올바르지 않습니다 (YYYY-MM-DD).
[힌트] 예: 2024-01-15
날짜(YYYY-MM-DD):
```

### 3-2. list (최신순, 스트리밍)

```text
PS> python -m budget_app list --limit 3
TX-000006 | 2024-01-20 | expense | shopping | 10000 | 문구류 | #kids
TX-000001 | 2024-01-15 | expense | food | 15000 | 점심 | #meal
TX-000005 | 2024-01-12 | expense | transport | 13000 | 버스 충전
```

- 출력 형식: `id | 날짜 | 타입 | 카테고리 | 금액 | 메모 | #태그` (태그가 있을 때만 마지막 칸 표시)
- `--limit` 기본값은 10 입니다.

### 3-3. search (조건 검색, 최신순)

```powershell
python -m budget_app search --from 2024-01-01 --to 2024-01-31
python -m budget_app search --category food --type expense
python -m budget_app search --q 점심          # 메모에 '점심'이 들어 있는 거래
python -m budget_app search --tag meal        # 태그가 meal 인 거래
python -m budget_app search --type expense --limit 5
```

조건을 여러 개 쓰면 **모두 만족하는** 거래만 나옵니다.

### 3-4. summary (월별 요약 + 예산 사용률)

```text
PS> python -m budget_app summary --month 2024-01 --top 3
총 수입: 3000000원
총 지출: 230000원
잔액: 2770000원
예산: 500000원 (사용률 46.0%)
지출 TOP 3
1) rent 150000원
2) food 57000원
3) transport 13000원
```

- 지출이 예산의 80% 이상이면 `[주의]`, 예산을 넘으면 `[경고] 예산을 ○○원 초과했습니다!` 가 출력됩니다.
- 거래가 없는 달은 `[데이터 없음] 2030-01 에는 거래 내역이 없습니다.` 라고 출력합니다.
- `--top` 기본값은 3 입니다.

### 3-5. budget (월 예산)

```powershell
python -m budget_app budget set --month 2024-01 --amount 500000   # [저장 완료] 2024-01 예산 = 500000원
python -m budget_app budget list
```

같은 달에 다시 `set` 하면 새 금액으로 바뀝니다.

### 3-6. category (카테고리 관리)

```powershell
python -m budget_app category list
python -m budget_app category add hobby
python -m budget_app category remove hobby
python -m budget_app category remove hobby --move-to etc
```

- **초기 정책(안 A 선택)**: 카테고리 파일이 없거나 비어 있으면 기본 카테고리
  `salary, allowance, food, transport, rent, shopping, etc` 를 자동으로 만듭니다.
- **사용 중인 카테고리 삭제 정책**: 그 카테고리를 쓰는 거래가 있으면 삭제를 **막습니다.**
  `--move-to <대체 카테고리>` 를 주면 해당 거래들을 대체 카테고리로 옮긴 뒤 삭제합니다.
- 카테고리 이름은 앞뒤 공백을 지우고 소문자로 통일합니다 (`Food` → `food`).

### 3-7. update (옵션 방식으로 고정 — 안 A)

```powershell
python -m budget_app update --id TX-000001 --amount 20000 --memo "저녁"
python -m budget_app update --id TX-000001 --date 2024-01-16 --type expense --category food --tags "meal,dinner"
```

- 수정은 **옵션 방식**만 지원합니다: `update --id <id> [--date] [--type] [--category] [--amount] [--memo] [--tags]`
- 적어 준 항목만 바뀌고, 나머지는 그대로입니다. 메모/태그를 지우려면 `--memo ""` 처럼 빈 값을 줍니다.
- 없는 id 면 `[오류] 없는 데이터입니다: id=TX-999999` 를 출력하고 종료 코드 1 로 끝납니다.

### 3-8. delete

```powershell
python -m budget_app delete --id TX-000001
```

### 3-9. import / export (CSV)

```text
PS> python -m budget_app import --from samples/import_sample.csv
[완료] imported=5, skipped=0

PS> python -m budget_app export --out export.csv --month 2024-01
[완료] export.csv (6 records)

PS> python -m budget_app export --out q1.csv --from 2024-01-01 --to 2024-03-31
```

- export 는 `--month` 또는 `--from`/`--to` 중 **하나 이상이 꼭** 있어야 합니다.
- import 에서 규칙에 맞지 않는 줄은 저장하지 않고 건너뛰며, 몇 번째 줄이 왜 빠졌는지 알려 줍니다.
  (예: `[건너뜀] 3번째 줄: 등록되지 않은 카테고리입니다: unknown`)
- import 는 같은 파일을 두 번 넣으면 두 번 저장됩니다 (중복 검사는 하지 않습니다).

### 3-10. backup (보너스)

```powershell
python -m budget_app backup      # data/backups/20240115-093000/ 에 파일 3개 복사
```

## 4. 옵션 표기 규칙

- 이 문서의 표준 표기는 **이중 대시 `--옵션`** 입니다 (`--help`, `--limit`, `--from`, `--to`, `--month` …).
- 과제 설명문에는 "옵션 표기는 `-` 로 통일(예: -help, -limit)"이라는 문장과 `--limit`, `--month` 를 쓰는
  예시 화면이 함께 있습니다. 예시 화면과 똑같이 동작하도록 `--옵션` 을 표준으로 정했고,
  설명문 표기도 그대로 쓸 수 있도록 **단일 대시 `-옵션` 도 똑같이 동작**하게 만들었습니다.
  (`python -m budget_app list -limit 3`, `python -m budget_app -help` 모두 가능)
- 모든 명령에서 `--data-dir <폴더>` 로 저장 폴더를 바꿀 수 있습니다.
  예: `python -m budget_app --data-dir ./mydata list`

## 5. 저장 파일 위치와 형식

기본 위치는 프로그램을 실행한 폴더의 `./data` 입니다. 파일이 없으면 자동으로 만듭니다.

| 파일 | 내용 | 한 줄 예시 |
|---|---|---|
| `data/transactions.jsonl` | 거래 내역 | `{"id": "TX-000001", "type": "expense", "date": "2024-01-15", "amount": 15000, "category": "food", "memo": "점심", "tags": ["meal"]}` |
| `data/categories.jsonl` | 카테고리 목록 | `{"name": "food"}` |
| `data/budgets.jsonl` | 월별 예산 | `{"month": "2024-01", "amount": 500000}` |
| `data/app.log` | 실행 로그 (명령 이름, 성공/실패, 걸린 시간) | `2024-01-15 09:30:00,123 INFO cmd_list 완료 (1.2ms) code=0` |

- **형식: JSONL** (제이슨 라인즈). 한 줄이 거래 1건이라서 "한 줄씩 읽기(스트리밍)"와 "끝에 한 줄 덧붙이기"가 쉽습니다.
- **인코딩: UTF-8.** 윈도우에서도 한글이 깨지지 않도록 파일을 열 때마다 `encoding="utf-8"` 을 직접 적었습니다.
- **거래 항목**: `id`(유일, `TX-000001` 형식) · `type`(income/expense) · `date`(YYYY-MM-DD) · `amount`(양의 정수) · `category`(등록된 카테고리) · `memo`(선택) · `tags`(선택, 목록)
- **안전한 다시 쓰기**: 수정/삭제처럼 파일 전체를 다시 써야 할 때는 임시 파일에 먼저 다 쓴 뒤 `os.replace` 로
  한 번에 바꿉니다(원자적 교체). 쓰는 도중 프로그램이 꺼져도 원래 파일은 그대로 남습니다.
- `data/` 폴더는 개인 가계부 내용이므로 `.gitignore` 에 넣어 GitHub 에 올리지 않습니다.

## 6. import / export CSV 스키마

| 열 | 필수 | 규칙 | 예 |
|---|---|---|---|
| `date` | 필수 | YYYY-MM-DD | 2024-01-15 |
| `type` | 필수 | income 또는 expense | expense |
| `category` | 필수 | 등록된 카테고리 | food |
| `amount` | 필수 | 양의 정수 | 15000 |
| `memo` | 선택 | 자유 글 | 점심 |
| `tags` | 선택 | 쉼표로 구분 | meal,lunch |

```csv
date,type,category,amount,memo,tags
2024-01-02,income,salary,3000000,1월 월급,
2024-01-05,expense,rent,150000,관리비,"home,fixed"
```

- 첫 줄은 헤더(열 이름)이고, 열 순서는 위 표와 같습니다. 태그가 여러 개면 `"home,fixed"` 처럼 큰따옴표로 감쌉니다.
- **인코딩 선택 이유**: export 는 **UTF-8(BOM 포함, 파이썬 이름 `utf-8-sig`)** 으로 저장합니다.
  BOM 은 파일 맨 앞에 붙는 "이 파일은 UTF-8 입니다" 표식입니다. 이 표식이 없으면 윈도우 엑셀이 한글을
  깨뜨려서 보여 주기 때문에, 엑셀에서 바로 열 수 있도록 붙였습니다.
  import 는 `utf-8-sig` 로 읽어서 BOM 이 **있는 파일과 없는 파일을 모두** 읽습니다.
- 엑셀에서 CSV 를 만들 때는 **"CSV UTF-8(쉼표로 분리)"** 형식으로 저장해야 합니다.
  다른 형식이면 `[오류] CSV 파일이 UTF-8 인코딩이 아닙니다.` 안내가 나옵니다.
- export 한 파일은 그대로 다시 import 할 수 있습니다 (id 는 CSV 에 넣지 않고, import 할 때 새로 붙입니다).

## 7. 프로그램 구조 (모듈과 책임)

```text
budget_app/
├── __main__.py     시작점: python -m budget_app 으로 실행되면 cli.run() 을 부른다
├── cli.py          CLI 계층   : 명령/옵션 해석, input() 으로 묻기, print() 로 보여 주기
├── services.py     서비스 계층: 가계부 규칙 (검색 조건, 요약 계산, 예산 경고 기준, CSV 입출력)
├── storage.py      저장소 계층: JSONL 파일 읽기/쓰기, 원자적 교체
├── models.py       모델 계층  : Transaction, MonthlySummary, 입력 검증 함수
├── decorators.py   공통 기능  : 예외 처리, 실행 로그 + 시간 측정 데코레이터
└── errors.py       오류 종류  : AppError, ValidationError, NotFoundError, StorageError
samples/import_sample.csv   가져오기 연습용 CSV
tests/test_cli.py           자동 테스트 18개
```

일의 흐름은 한 방향입니다: **CLI → 서비스 → 저장소 → 파일**. (모델은 모든 계층이 함께 쓰는 "데이터 모양"입니다.)

| 계층 | 클래스/함수 | 책임 (하는 일) | 하지 않는 일 |
|---|---|---|---|
| 모델 | `Transaction`, `MonthlySummary`, `validate_date` 등 | 데이터의 모양과 규칙 | 파일, 화면 |
| 저장소 | `TransactionRepository`, `CategoryStore`, `BudgetStore` | 파일 읽기/쓰기 | 계산, 화면 |
| 서비스 | `BudgetService` | 업무 규칙과 계산 | `print`, `input`, 파일 열기 |
| CLI | `build_parser`, `cmd_*`, `run` | 입력 받기와 출력 | 계산, 파일 열기 |

이렇게 나누면 "저장 형식을 CSV 로 바꾸고 싶다"면 `storage.py` 만, "출력 모양을 바꾸고 싶다"면 `cli.py` 만 고치면 됩니다.

## 8. 핵심 기술 4가지

### 8-1. 제너레이터(yield)로 스트리밍 처리

`storage.py` 의 `read_jsonl` 은 파일을 한 줄 읽을 때마다 `yield` 로 한 건씩 내보냅니다.

```python
def read_jsonl(path: Path) -> Iterator[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as file:
        for line in file:          # 한 줄만 읽고
            yield json.loads(line) # 한 건만 내보낸 뒤, 다음 요청이 올 때까지 멈춘다
```

- 파일 전체를 리스트로 읽지 않으므로, 거래가 아무리 많아도 메모리에는 "지금 읽는 한 줄"만 있습니다.
- `list --limit N` 은 `heapq.nlargest(N, 제너레이터)` 로 **가장 최신 N건만** 들고 있으면서 파일을 끝까지 훑습니다.
- `search` 는 조건에 맞는 거래만 걸러 내는 제너레이터(`filter_transactions`)를 거치고,
  `summary` 와 `export` 도 같은 제너레이터를 한 번 훑으면서 합계를 내거나 CSV 에 씁니다.
- 수정/삭제도 "한 줄 읽기 → 바꾸기 → 임시 파일에 한 줄 쓰기"로 흘려보냅니다.
- **직접 측정한 결과** (거래 30만 건, 파일 38MB): `list --limit 10` 의 최대 메모리 사용량은 약 0.05MB,
  같은 파일을 리스트로 전부 읽으면 약 143MB 였습니다.
- 한계(솔직하게): `search` 를 `--limit` 없이 쓰면 "조건에 맞은 결과"는 최신순 정렬을 위해 메모리에 모읍니다.
  파일 전체가 아니라 결과만 모으는 것이고, `--limit` 을 주면 그만큼만 들고 있습니다.

### 8-2. 데코레이터로 공통 기능 분리

`decorators.py` 에 두 개를 만들어 실제로 적용했습니다.

| 데코레이터 | 붙인 곳 | 하는 일 |
|---|---|---|
| `@handle_errors` | `cli.run` (프로그램 시작점) | 어떤 오류든 스택트레이스 대신 `[오류]` 원인 + `[힌트]` 를 출력하고 종료 코드를 돌려준다 |
| `@log_execution` | 모든 명령 함수 `cmd_add`, `cmd_list` … (14개) | 명령 이름, 성공/실패, 걸린 시간(ms)을 `data/app.log` 에 기록한다 |

```python
@log_execution
def cmd_list(args, service) -> int:
    ...
```

명령 함수 안에는 "그 명령이 할 일"만 남고, 오류 처리와 로그/시간 측정 코드는 한 곳에만 있습니다.
명령 함수가 14개여도 `try/except` 와 시간 재는 코드를 14번 반복해서 쓰지 않아도 됩니다.

### 8-3. 타입 힌트

모든 함수에 "무엇을 받고 무엇을 돌려주는지" 적었습니다.

```python
def validate_positive_int(value: str | int, label: str = "금액") -> int: ...
def iter_all(self) -> Iterator[Transaction]: ...          # 리스트가 아니라 '하나씩 나오는 것'
def get(self, month: str) -> int | None: ...              # 예산이 없으면 None
def import_csv(self, source: Path) -> tuple[int, int, list[str]]: ...  # (가져온 수, 건너뛴 수, 이유들)
```

- `Iterator[Transaction]` 만 봐도 "스트리밍이라 `len()` 을 쓸 수 없고 한 번만 훑을 수 있다"는 것을 알 수 있습니다.
- `int | None` 을 보면 "예산이 없을 때(None)를 따로 처리해야 한다"는 것을 호출하는 쪽에서 놓치지 않습니다.
- VS Code 가 타입을 보고 자동 완성과 잘못된 사용 경고를 해 줍니다.

### 8-4. dataclass 와 클래스

- `Transaction`, `MonthlySummary` 는 `@dataclass` 로 만들었습니다 (항목 이름과 타입만 적으면 생성자가 자동으로 생깁니다).
- 클래스는 7개(+오류 클래스 4개)입니다: `Transaction`, `MonthlySummary`, `TransactionRepository`, `CategoryStore`,
  `BudgetStore`, `BudgetService`, `KoreanArgumentParser`.

## 9. 오류 처리와 종료 코드

오류가 나면 스택트레이스(영어 오류 더미) 대신 **원인과 해결 힌트**를 출력합니다.

```text
PS> python -m budget_app summary --month 2024-13
[오류] 월 형식이 올바르지 않습니다 (YYYY-MM).
[힌트] 예: 2024-01
```

| 종료 코드 | 뜻 | 예 |
|---|---|---|
| 0 | 정상 종료 | 저장/조회 성공, 데이터 없는 달 요약 |
| 1 | 실행 중 오류 | 없는 id, 잘못된 날짜/금액, 없는 CSV 파일, 깨진 저장 파일 |
| 2 | 명령/옵션 사용법 오류 | 없는 명령, 필수 옵션 빠짐 |
| 130 | 사용자가 Ctrl+C 로 중단 | add 입력 도중 취소 |

PowerShell 에서 종료 코드 확인: 명령 실행 직후 `$LASTEXITCODE` 를 입력합니다.

입력 검증 목록: 날짜 형식/없는 날짜(2024-02-30), 0 또는 음수 금액, 숫자가 아닌 금액, income/expense 가 아닌 타입,
등록되지 않은 카테고리, 시작일이 종료일보다 늦은 기간, 형식이 틀린 월.

## 10. 테스트 (검증 방법)

```powershell
python -m unittest -v
```

`tests/test_cli.py` 가 임시 폴더에서 프로그램을 실제로 실행해 18가지를 확인합니다:
10가지 기능, 잘못된 입력 재질문, 없는 id, 사용 중 카테고리 삭제 차단, CSV 왕복(export → import),
잘못된 CSV 줄 건너뛰기, 종료 코드(0/1/2), 모든 명령의 도움말, 깨진 저장 파일에서 스택트레이스가 나오지 않는지.

대화형 `add` 를 키보드 없이 시험하려면 입력을 파이프로 넣습니다.

```powershell
"2024-01-15","expense","food","15000","lunch","meal" | python -m budget_app add
```

(윈도우 PowerShell 은 파이프로 보낼 때 한글이 `?` 로 바뀔 수 있어, 파이프 시험에는 영어 메모를 씁니다.
키보드로 직접 입력할 때는 한글이 정상 저장됩니다.)

## 11. 요구사항 점검표

| 요구사항 | 구현 | 위치 |
|---|---|---|
| `python -m budget_app <command>` 실행, 모든 명령 help | 완료 | `__main__.py`, `cli.py` |
| add 대화형 입력 + id 출력 | 완료 | `cli.cmd_add` |
| list 최신순 + `--limit` 기본값 + 스트리밍 | 완료 | `services.list_recent` |
| search (기간/카테고리/타입/키워드/태그) | 완료 | `services.filter_transactions` |
| summary (수입/지출/잔액/TOP N/데이터 없음) | 완료 | `services.summarize` |
| budget set + 사용률/초과 경고 | 완료 | `storage.BudgetStore`, `cli.cmd_summary` |
| category add/list/remove (사용 중 처리) | 완료 | `services.remove_category` |
| update (옵션 방식 고정) / delete (없는 id 처리) | 완료 | `services.update_transaction` |
| import / export CSV (스키마 고정, 건수 출력) | 완료 | `services.import_csv`, `export_csv` |
| 파일 3개 이상 영구 저장, `--data-dir` | 완료 | `storage.py` |
| 초기 실행 시 자동 생성, 기본 카테고리(안 A) | 완료 | `services.initialize` |
| 입력 검증 | 완료 | `models.py` |
| 제너레이터 스트리밍 | 완료 | `storage.read_jsonl` 외 |
| 데코레이터 1개 이상 실제 적용 | 2개 | `decorators.py` |
| 타입 힌트 | 전체 함수 | 모든 모듈 |
| 클래스 2개 이상, 모듈 3개 이상 | 클래스 7개(+오류 4개), 모듈 6개(+시작 파일) | `budget_app/` |
| 스택트레이스 대신 원인+힌트, 종료 코드 | 완료 | `decorators.handle_errors` |
| 표준 라이브러리만 사용 | 완료 | argparse, csv, json, dataclasses, heapq, logging, tempfile 등 |
| 보너스 | backup, 원자적 저장 | `services.backup`, `storage.write_jsonl_atomic` |

## 12. AI 활용 내역

- 코드 초안은 요구사항을 정리해 AI(Claude)에게 맡겨 작성했습니다.
- 사람이 판단한 것: 요구사항의 선택지를 AI 제안과 이유를 검토해 확정했습니다
  (저장 형식 JSONL, 기본 카테고리 자동 생성, update 옵션 방식, 사용 중 카테고리 삭제 차단, 옵션 표기).
- 검증 방법: `python -m unittest -v` 로 자동 테스트 18개를 실행하고, 3장의 예시 명령을 직접 실행해 결과를 비교하며,
  `$LASTEXITCODE` 로 종료 코드를 확인합니다.
- 각 파일의 역할과 동작 원리(제너레이터, 데코레이터, 타입 힌트, 계층 분리)를 학습해 직접 설명할 수 있도록 준비했습니다.

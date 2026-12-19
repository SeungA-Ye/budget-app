"""CLI 계층: 사용자와 대화하는 부분.

- 명령과 옵션을 해석한다 (argparse)
- 서비스 계층에 일을 시킨다
- 결과를 화면에 출력한다
계산이나 파일 작업은 여기서 직접 하지 않는다.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Callable, NoReturn, Sequence, TypeVar

from .decorators import EXIT_OK, EXIT_USAGE, handle_errors, log_execution, print_error, setup_logging
from .errors import AppError, ValidationError
from .models import (
    normalize_category,
    parse_tags,
    validate_date,
    validate_month,
    validate_positive_int,
    validate_type,
)
from .services import BudgetService

T = TypeVar("T")
PROG = "python -m budget_app"
DEFAULT_DATA_DIR = "data"
DEFAULT_LIMIT = 10
DEFAULT_TOP = 3


# ----------------------------------------------------------------------
# 명령/옵션 해석기 만들기
# ----------------------------------------------------------------------
class KoreanArgumentParser(argparse.ArgumentParser):
    """옵션을 잘못 썼을 때 한글 [오류]/[힌트]를 보여 주는 해석기."""

    # argparse 가 영어로 만드는 대표적인 오류 문구를 한글로 바꿔 준다.
    _TRANSLATIONS = {
        "invalid choice": "없는 명령입니다",
        "the following arguments are required": "꼭 필요한 항목이 빠졌습니다",
        "unrecognized arguments": "알 수 없는 옵션/값입니다",
        "expected one argument": "옵션 뒤에 값이 필요합니다",
    }

    def error(self, message: str) -> NoReturn:
        for english, korean in self._TRANSLATIONS.items():
            if english in message:
                message = f"{korean} ({message})"
                break
        print_error(f"명령을 이해하지 못했습니다: {message}", f"사용법 보기: {self.prog} --help")
        raise SystemExit(EXIT_USAGE)


def opt(name: str) -> list[str]:
    """옵션 이름을 두 가지 표기로 등록한다: --limit (문서 표준) 과 -limit (단일 대시)."""
    return [f"--{name}", f"-{name}"]


def _common_options() -> argparse.ArgumentParser:
    """모든 명령이 함께 쓰는 옵션 (도움말, 데이터 폴더)."""
    common = KoreanArgumentParser(add_help=False)
    common.add_argument("-h", *opt("help"), action="help", help="사용법을 보여 주고 끝냅니다")
    common.add_argument(
        *opt("data-dir"), dest="data_dir", metavar="폴더", default=argparse.SUPPRESS,
        help=f"저장 파일을 둘 폴더 (기본값: ./{DEFAULT_DATA_DIR})",
    )
    return common


def build_parser() -> argparse.ArgumentParser:
    common = _common_options()
    parser = KoreanArgumentParser(
        prog=PROG, add_help=False, parents=[common],
        description="나만의 용돈 기입장: 파일에 저장하는 가계부 콘솔 프로그램",
        epilog=f"각 명령의 자세한 사용법: {PROG} <명령> --help",
    )
    commands = parser.add_subparsers(dest="command", metavar="<명령>", required=True)

    def command(group, name: str, handler: Callable, help_text: str, **kwargs) -> argparse.ArgumentParser:
        sub = group.add_parser(
            name, add_help=False, parents=[common], help=help_text, description=help_text, **kwargs
        )
        sub.set_defaults(handler=handler)
        return sub

    command(commands, "add", cmd_add, "거래 1건을 대화형으로 입력해 저장합니다")

    p = command(commands, "list", cmd_list, "거래를 최신순으로 보여 줍니다")
    p.add_argument(*opt("limit"), metavar="N", default=str(DEFAULT_LIMIT),
                   help=f"보여 줄 건수 (기본값: {DEFAULT_LIMIT})")

    p = command(commands, "search", cmd_search, "조건에 맞는 거래를 최신순으로 찾습니다")
    p.add_argument(*opt("from"), dest="date_from", metavar="YYYY-MM-DD", help="시작일(포함)")
    p.add_argument(*opt("to"), dest="date_to", metavar="YYYY-MM-DD", help="종료일(포함)")
    p.add_argument(*opt("category"), metavar="이름", help="카테고리")
    p.add_argument(*opt("type"), metavar="income|expense", help="수입/지출")
    p.add_argument(*opt("q"), metavar="키워드", help="메모에 들어 있는 글자")
    p.add_argument(*opt("tag"), metavar="태그", help="태그 (정확히 일치)")
    p.add_argument(*opt("limit"), metavar="N", help="최대 건수 (생략하면 전부)")

    p = command(commands, "summary", cmd_summary, "한 달의 수입/지출/잔액과 지출 TOP N 을 보여 줍니다")
    p.add_argument(*opt("month"), metavar="YYYY-MM", required=True, help="요약할 달")
    p.add_argument(*opt("top"), metavar="N", default=str(DEFAULT_TOP),
                   help=f"지출 상위 카테고리 수 (기본값: {DEFAULT_TOP})")

    budget = command(commands, "budget", cmd_budget_list, "월별 예산을 관리합니다")
    budget_commands = budget.add_subparsers(dest="budget_command", metavar="<set|list>", required=True)
    p = command(budget_commands, "set", cmd_budget_set, "한 달 예산을 저장합니다")
    p.add_argument(*opt("month"), metavar="YYYY-MM", required=True, help="예산을 정할 달")
    p.add_argument(*opt("amount"), metavar="금액", required=True, help="예산 금액(양수)")
    command(budget_commands, "list", cmd_budget_list, "저장된 예산을 모두 보여 줍니다")

    category = command(commands, "category", cmd_category_list, "카테고리를 관리합니다")
    category_commands = category.add_subparsers(
        dest="category_command", metavar="<add|list|remove>", required=True
    )
    p = command(category_commands, "add", cmd_category_add, "카테고리를 추가합니다")
    p.add_argument("name", metavar="이름", help="추가할 카테고리 이름")
    command(category_commands, "list", cmd_category_list, "카테고리 목록을 보여 줍니다")
    p = command(category_commands, "remove", cmd_category_remove, "카테고리를 삭제합니다")
    p.add_argument("name", metavar="이름", help="삭제할 카테고리 이름")
    p.add_argument(*opt("move-to"), dest="move_to", metavar="대체카테고리",
                   help="사용 중인 거래를 옮길 카테고리 (사용 중일 때 필요)")

    p = command(commands, "update", cmd_update, "id 로 거래를 수정합니다 (옵션 방식)")
    p.add_argument(*opt("id"), metavar="TX-000001", required=True, help="수정할 거래 id")
    p.add_argument(*opt("date"), metavar="YYYY-MM-DD", help="새 날짜")
    p.add_argument(*opt("type"), metavar="income|expense", help="새 타입")
    p.add_argument(*opt("category"), metavar="이름", help="새 카테고리")
    p.add_argument(*opt("amount"), metavar="금액", help="새 금액")
    p.add_argument(*opt("memo"), metavar="메모", help='새 메모 (지우려면 "")')
    p.add_argument(*opt("tags"), metavar="태그들", help='새 태그, 쉼표 구분 (지우려면 "")')

    p = command(commands, "delete", cmd_delete, "id 로 거래를 삭제합니다")
    p.add_argument(*opt("id"), metavar="TX-000001", required=True, help="삭제할 거래 id")

    p = command(commands, "import", cmd_import, "CSV 파일의 거래를 가져옵니다")
    p.add_argument(*opt("from"), dest="source", metavar="CSV파일", required=True, help="가져올 CSV 경로")

    p = command(commands, "export", cmd_export, "기간을 정해 거래를 CSV 로 내보냅니다")
    p.add_argument(*opt("out"), metavar="CSV파일", required=True, help="저장할 CSV 경로")
    p.add_argument(*opt("month"), metavar="YYYY-MM", help="내보낼 달")
    p.add_argument(*opt("from"), dest="date_from", metavar="YYYY-MM-DD", help="시작일(포함)")
    p.add_argument(*opt("to"), dest="date_to", metavar="YYYY-MM-DD", help="종료일(포함)")

    command(commands, "backup", cmd_backup, "저장 파일 3개를 날짜-시각 폴더에 백업합니다")
    return parser


# ----------------------------------------------------------------------
# 대화형 입력 도우미
# ----------------------------------------------------------------------
def ask(prompt: str, parse: Callable[[str], T]) -> T:
    """올바른 값이 들어올 때까지 다시 묻는다."""
    while True:
        try:
            text = input(prompt)
        except EOFError:
            raise AppError(
                "입력이 중간에 끝났습니다.", "add 명령은 6개 항목을 차례로 입력해야 합니다."
            ) from None
        try:
            return parse(text)
        except ValidationError as error:
            print_error(error.message, error.hint)


def _optional(text: str | None, parse: Callable[[str], T]) -> T | None:
    """옵션이 주어졌을 때만 검증한다."""
    return None if text is None else parse(text)


# ----------------------------------------------------------------------
# 명령 함수들: (옵션, 서비스) 를 받아서 종료 코드를 돌려준다.
# ----------------------------------------------------------------------
@log_execution
def cmd_add(args: argparse.Namespace, service: BudgetService) -> int:
    date = ask("날짜(YYYY-MM-DD): ", validate_date)
    type_ = ask("타입(income/expense): ", validate_type)
    category = ask("카테고리: ", service.require_category)
    amount = ask("금액(양수): ", validate_positive_int)
    memo = ask("메모(선택): ", str.strip)
    tags = ask("태그(쉼표로 구분, 없으면 엔터): ", parse_tags)
    tx = service.add_transaction(
        date=date, type=type_, category=category, amount=amount, memo=memo, tags=tags
    )
    print(f"[저장 완료] id={tx.id}")
    return EXIT_OK


@log_execution
def cmd_list(args: argparse.Namespace, service: BudgetService) -> int:
    limit = validate_positive_int(args.limit, "--limit")
    transactions = service.list_recent(limit)
    if not transactions:
        print("거래 내역이 없습니다. (추가: python -m budget_app add)")
    for tx in transactions:
        print(tx.to_line())
    return EXIT_OK


@log_execution
def cmd_search(args: argparse.Namespace, service: BudgetService) -> int:
    transactions = service.search(
        date_from=_optional(args.date_from, validate_date),
        date_to=_optional(args.date_to, validate_date),
        category=_optional(args.category, normalize_category),
        type=_optional(args.type, validate_type),
        keyword=args.q,
        tag=args.tag,
        limit=_optional(args.limit, lambda text: validate_positive_int(text, "--limit")),
    )
    if not transactions:
        print("조건에 맞는 거래가 없습니다.")
    for tx in transactions:
        print(tx.to_line())
    return EXIT_OK


@log_execution
def cmd_summary(args: argparse.Namespace, service: BudgetService) -> int:
    month = validate_month(args.month)
    top = validate_positive_int(args.top, "--top")
    summary = service.summarize(month)
    if summary.count == 0:
        print(f"[데이터 없음] {month} 에는 거래 내역이 없습니다.")
        if summary.budget is not None:
            print(f"예산: {summary.budget}원 (사용률 0.0%)")
        return EXIT_OK
    print(f"총 수입: {summary.income}원")
    print(f"총 지출: {summary.expense}원")
    print(f"잔액: {summary.balance}원")
    rate = summary.usage_rate
    if summary.budget is None or rate is None:
        print(f"예산: 설정 안 됨 (설정: python -m budget_app budget set --month {month} --amount 금액)")
    else:
        print(f"예산: {summary.budget}원 (사용률 {rate:.1f}%)")
        if summary.expense > summary.budget:
            print(f"[경고] 예산을 {summary.expense - summary.budget}원 초과했습니다!")
        elif rate >= 80:
            print("[주의] 예산의 80% 이상을 사용했습니다.")
    ranked = summary.top_categories(top)
    print(f"지출 TOP {top}")
    if not ranked:
        print("(지출 없음)")
    for order, (name, amount) in enumerate(ranked, start=1):
        print(f"{order}) {name} {amount}원")
    return EXIT_OK


@log_execution
def cmd_budget_set(args: argparse.Namespace, service: BudgetService) -> int:
    month = validate_month(args.month)
    amount = validate_positive_int(args.amount, "예산 금액")
    service.set_budget(month, amount)
    print(f"[저장 완료] {month} 예산 = {amount}원")
    return EXIT_OK


@log_execution
def cmd_budget_list(args: argparse.Namespace, service: BudgetService) -> int:
    budgets = service.budgets.all()
    if not budgets:
        print("저장된 예산이 없습니다. (설정: python -m budget_app budget set --month 2024-01 --amount 500000)")
    for month, amount in sorted(budgets.items()):
        print(f"{month} | {amount}원")
    return EXIT_OK


@log_execution
def cmd_category_add(args: argparse.Namespace, service: BudgetService) -> int:
    name = service.add_category(args.name)
    print(f"[저장 완료] 카테고리 추가: {name}")
    return EXIT_OK


@log_execution
def cmd_category_list(args: argparse.Namespace, service: BudgetService) -> int:
    for name in service.categories.names():
        print(name)
    return EXIT_OK


@log_execution
def cmd_category_remove(args: argparse.Namespace, service: BudgetService) -> int:
    name = normalize_category(args.name)
    moved = service.remove_category(name, args.move_to)
    if moved:
        print(f"[안내] 거래 {moved}건의 카테고리를 {normalize_category(args.move_to)} (으)로 옮겼습니다.")
    print(f"[삭제 완료] 카테고리 삭제: {name}")
    return EXIT_OK


@log_execution
def cmd_update(args: argparse.Namespace, service: BudgetService) -> int:
    tx = service.update_transaction(
        args.id.strip(),
        date=args.date, type=args.type, category=args.category,
        amount=args.amount, memo=args.memo, tags=args.tags,
    )
    print(f"[수정 완료] {tx.to_line()}")
    return EXIT_OK


@log_execution
def cmd_delete(args: argparse.Namespace, service: BudgetService) -> int:
    tx = service.delete_transaction(args.id.strip())
    print(f"[삭제 완료] {tx.to_line()}")
    return EXIT_OK


@log_execution
def cmd_import(args: argparse.Namespace, service: BudgetService) -> int:
    imported, skipped, problems = service.import_csv(Path(args.source))
    for problem in problems:
        print(f"[건너뜀] {problem}", file=sys.stderr)
    print(f"[완료] imported={imported}, skipped={skipped}")
    return EXIT_OK


@log_execution
def cmd_export(args: argparse.Namespace, service: BudgetService) -> int:
    count = service.export_csv(
        Path(args.out),
        month=_optional(args.month, validate_month),
        date_from=_optional(args.date_from, validate_date),
        date_to=_optional(args.date_to, validate_date),
    )
    print(f"[완료] {args.out} ({count} records)")
    return EXIT_OK


@log_execution
def cmd_backup(args: argparse.Namespace, service: BudgetService) -> int:
    target = service.backup()
    print(f"[완료] 백업 폴더: {target}")
    return EXIT_OK


# ----------------------------------------------------------------------
# 프로그램의 시작점
# ----------------------------------------------------------------------
@handle_errors
def run(argv: Sequence[str] | None = None) -> int:
    """명령을 해석하고 알맞은 명령 함수를 실행한 뒤 종료 코드를 돌려준다."""
    args = build_parser().parse_args(argv)
    # --data-dir 를 주지 않았으면 기본 폴더(./data)를 쓴다.
    service = BudgetService(Path(getattr(args, "data_dir", DEFAULT_DATA_DIR)))
    created_defaults = service.initialize()
    setup_logging(service.data_dir)
    if created_defaults:
        print(
            f"[안내] 기본 카테고리를 만들었습니다: {', '.join(service.categories.names())}",
            file=sys.stderr,
        )
    return args.handler(args, service)

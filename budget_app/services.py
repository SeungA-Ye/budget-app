"""서비스 계층: 가계부의 '업무 규칙'을 담당한다.

화면 출력(print)과 입력(input)은 여기서 하지 않는다. 그건 CLI 계층의 일이다.
파일을 직접 열지도 않는다. 그건 저장소 계층의 일이다.
"""

from __future__ import annotations

import csv
import heapq
import shutil
from datetime import datetime
from pathlib import Path
from typing import Iterable, Iterator

from .errors import AppError, ValidationError
from .models import (
    MonthlySummary,
    Transaction,
    normalize_category,
    parse_tags,
    validate_date,
    validate_month,
    validate_positive_int,
    validate_type,
)
from .storage import BudgetStore, CategoryStore, TransactionRepository

CSV_COLUMNS: list[str] = ["date", "type", "category", "amount", "memo", "tags"]
CSV_REQUIRED: list[str] = ["date", "type", "category", "amount"]
# utf-8-sig = UTF-8 + 맨 앞 표식(BOM). 엑셀이 한글을 깨뜨리지 않고 열 수 있다.
# 읽을 때 utf-8-sig 를 쓰면 표식이 있든 없든 둘 다 읽힌다.
CSV_ENCODING = "utf-8-sig"


def latest_first(transactions: Iterable[Transaction], limit: int | None) -> list[Transaction]:
    """최신순으로 정렬한다.

    limit 이 있으면 heapq.nlargest 를 써서 '상위 limit 개'만 메모리에 들고 있는다.
    (거래가 100만 건이어도 메모리에는 limit 건만 남는다.)
    """
    if limit is None:
        return sorted(transactions, key=Transaction.sort_key, reverse=True)
    return heapq.nlargest(limit, transactions, key=Transaction.sort_key)


class BudgetService:
    """가계부 기능 전체를 묶은 클래스."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.repo = TransactionRepository(data_dir / "transactions.jsonl")
        self.categories = CategoryStore(data_dir / "categories.jsonl")
        self.budgets = BudgetStore(data_dir / "budgets.jsonl")

    # ------------------------------------------------------------------
    # 초기화
    # ------------------------------------------------------------------
    def initialize(self) -> bool:
        """데이터 폴더와 파일 3개를 준비한다. 기본 카테고리를 새로 만들었으면 True."""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.repo.ensure()
        self.budgets.ensure()
        return self.categories.ensure()

    # ------------------------------------------------------------------
    # 카테고리
    # ------------------------------------------------------------------
    def require_category(self, text: str) -> str:
        """등록된 카테고리인지 확인하고 정리된 이름을 돌려준다."""
        name = normalize_category(text)
        if not self.categories.exists(name):
            raise ValidationError(
                f"등록되지 않은 카테고리입니다: {name}",
                f"사용 가능: {', '.join(self.categories.names())} "
                f"/ 새로 등록: python -m budget_app category add {name}",
            )
        return name

    def add_category(self, text: str) -> str:
        name = normalize_category(text)
        self.categories.add(name)
        return name

    def remove_category(self, text: str, move_to: str | None = None) -> int:
        """카테고리를 삭제한다. 사용 중이면 막고, move_to 가 있으면 옮긴 뒤 삭제한다.

        돌려주는 값: 다른 카테고리로 옮긴 거래 수.
        """
        name = normalize_category(text)
        if not self.categories.exists(name):
            self.categories.remove(name)  # NotFoundError 발생
        used = self.repo.count_by_category(name)
        moved = 0
        if used:
            if move_to is None:
                raise ValidationError(
                    f"'{name}' 카테고리를 사용하는 거래가 {used}건 있어 삭제할 수 없습니다.",
                    f"대체 카테고리를 지정하세요. 예: python -m budget_app "
                    f"category remove {name} --move-to etc",
                )
            target = self.require_category(move_to)
            if target == name:
                raise ValidationError(
                    "대체 카테고리는 삭제할 카테고리와 달라야 합니다.",
                    "다른 카테고리 이름을 --move-to 에 지정하세요.",
                )
            moved = self.repo.replace_category(name, target)
        self.categories.remove(name)
        return moved

    # ------------------------------------------------------------------
    # 거래 추가 / 수정 / 삭제
    # ------------------------------------------------------------------
    def add_transaction(
        self, *, date: str, type: str, category: str, amount: int, memo: str, tags: list[str]
    ) -> Transaction:
        tx = Transaction(
            id=self.repo.format_id(self.repo.next_number()),
            type=type, date=date, amount=amount, category=category, memo=memo, tags=tags,
        )
        self.repo.append_many([tx])
        return tx

    def update_transaction(
        self,
        tx_id: str,
        *,
        date: str | None = None,
        type: str | None = None,
        category: str | None = None,
        amount: str | None = None,
        memo: str | None = None,
        tags: str | None = None,
    ) -> Transaction:
        """값이 None 이 아닌 항목만 바꾼다."""
        tx = self.repo.get(tx_id)
        if all(value is None for value in (date, type, category, amount, memo, tags)):
            raise ValidationError(
                "바꿀 내용이 없습니다.",
                "예: python -m budget_app update --id TX-000001 --amount 20000",
            )
        if date is not None:
            tx.date = validate_date(date)
        if type is not None:
            tx.type = validate_type(type)
        if category is not None:
            tx.category = self.require_category(category)
        if amount is not None:
            tx.amount = validate_positive_int(amount)
        if memo is not None:
            tx.memo = memo.strip()
        if tags is not None:
            tx.tags = parse_tags(tags)
        self.repo.update(tx_id, tx)
        return tx

    def delete_transaction(self, tx_id: str) -> Transaction:
        return self.repo.delete(tx_id)

    # ------------------------------------------------------------------
    # 조회 / 검색
    # ------------------------------------------------------------------
    def filter_transactions(
        self,
        *,
        month: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
        category: str | None = None,
        type: str | None = None,
        keyword: str | None = None,
        tag: str | None = None,
    ) -> Iterator[Transaction]:
        """조건에 맞는 거래만 한 건씩 흘려보내는 제너레이터."""
        if date_from and date_to and date_from > date_to:
            raise ValidationError(
                "시작일(--from)이 종료일(--to)보다 늦습니다.",
                "예: --from 2024-01-01 --to 2024-01-31",
            )
        needle = keyword.lower() if keyword else None
        for tx in self.repo.iter_all():
            if month and not tx.date.startswith(month):
                continue
            if date_from and tx.date < date_from:
                continue
            if date_to and tx.date > date_to:
                continue
            if category and tx.category != category:
                continue
            if type and tx.type != type:
                continue
            if needle and needle not in tx.memo.lower():
                continue
            if tag and tag not in tx.tags:
                continue
            yield tx

    def list_recent(self, limit: int) -> list[Transaction]:
        return latest_first(self.repo.iter_all(), limit)

    def search(self, *, limit: int | None = None, **conditions: str | None) -> list[Transaction]:
        return latest_first(self.filter_transactions(**conditions), limit)

    # ------------------------------------------------------------------
    # 요약 / 예산
    # ------------------------------------------------------------------
    def summarize(self, month: str) -> MonthlySummary:
        """파일을 한 번만 훑으면서 합계를 누적한다."""
        summary = MonthlySummary(month=month, budget=self.budgets.get(month))
        for tx in self.filter_transactions(month=month):
            summary.count += 1
            if tx.type == "income":
                summary.income += tx.amount
            else:
                summary.expense += tx.amount
                summary.by_category[tx.category] = (
                    summary.by_category.get(tx.category, 0) + tx.amount
                )
        return summary

    def set_budget(self, month: str, amount: int) -> None:
        self.budgets.set(month, amount)

    # ------------------------------------------------------------------
    # CSV 가져오기 / 내보내기
    # ------------------------------------------------------------------
    def import_csv(self, source: Path) -> tuple[int, int, list[str]]:
        """CSV 를 한 줄씩 읽어 올바른 줄만 저장한다.

        돌려주는 값: (가져온 건수, 건너뛴 건수, 건너뛴 이유 목록)
        """
        if not source.is_file():
            raise ValidationError(
                f"CSV 파일을 찾을 수 없습니다: {source}",
                "파일 경로를 확인하세요. 예: python -m budget_app import --from samples/import_sample.csv",
            )
        problems: list[str] = []
        known = set(self.categories.names())
        number = self.repo.next_number()

        def valid_rows() -> Iterator[Transaction]:
            nonlocal number
            with source.open("r", encoding=CSV_ENCODING, newline="") as file:
                reader = csv.DictReader(file)
                header = [name.strip() for name in (reader.fieldnames or [])]
                missing = [column for column in CSV_REQUIRED if column not in header]
                if missing:
                    raise ValidationError(
                        f"CSV 헤더에 필수 열이 없습니다: {', '.join(missing)}",
                        f"첫 줄은 이렇게 시작해야 합니다: {','.join(CSV_COLUMNS)}",
                    )
                for row in reader:
                    clean = {
                        (key or "").strip(): (value or "")
                        for key, value in row.items()
                        if isinstance(value, str) or value is None
                    }
                    try:
                        tx = Transaction.from_raw(
                            self.repo.format_id(number),
                            date=clean.get("date", ""),
                            type=clean.get("type", ""),
                            category=clean.get("category", ""),
                            amount=clean.get("amount", ""),
                            memo=clean.get("memo", ""),
                            tags=clean.get("tags", ""),
                        )
                        if tx.category not in known:
                            raise ValidationError(f"등록되지 않은 카테고리입니다: {tx.category}")
                    except ValidationError as error:
                        problems.append(f"{reader.line_num}번째 줄: {error.message}")
                        continue
                    number += 1
                    yield tx

        try:
            imported = self.repo.append_many(valid_rows())
        except UnicodeDecodeError:
            raise ValidationError(
                "CSV 파일이 UTF-8 인코딩이 아닙니다.",
                "엑셀에서 '다른 이름으로 저장 > CSV UTF-8(쉼표로 분리)'로 저장한 뒤 다시 시도하세요.",
            ) from None
        return imported, len(problems), problems

    def export_csv(
        self,
        out: Path,
        *,
        month: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> int:
        """조건에 맞는 거래를 CSV 로 내보낸다. 내보낸 건수를 돌려준다."""
        if not (month or date_from or date_to):
            raise ValidationError(
                "내보낼 기간을 지정해야 합니다.",
                "예: --month 2024-01 또는 --from 2024-01-01 --to 2024-01-31",
            )
        if out.parent and not out.parent.exists():
            raise ValidationError(
                f"저장할 폴더가 없습니다: {out.parent}", "폴더를 먼저 만들거나 경로를 확인하세요."
            )
        count = 0
        with out.open("w", encoding=CSV_ENCODING, newline="") as file:
            writer = csv.writer(file)
            writer.writerow(CSV_COLUMNS)
            for tx in self.filter_transactions(month=month, date_from=date_from, date_to=date_to):
                writer.writerow(
                    [tx.date, tx.type, tx.category, tx.amount, tx.memo, ",".join(tx.tags)]
                )
                count += 1
        return count

    # ------------------------------------------------------------------
    # 백업 (보너스)
    # ------------------------------------------------------------------
    def backup(self) -> Path:
        """저장 파일 3개를 backups/<날짜-시각>/ 폴더에 복사한다."""
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        target = self.data_dir / "backups" / stamp
        if target.exists():
            raise AppError("같은 시각의 백업이 이미 있습니다.", "1초 뒤에 다시 실행하세요.")
        target.mkdir(parents=True)
        for path in (self.repo.path, self.categories.path, self.budgets.path):
            shutil.copy2(path, target / path.name)
        return target


__all__ = ["BudgetService", "CSV_COLUMNS", "latest_first", "validate_month"]

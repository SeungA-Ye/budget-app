"""저장소 계층: 파일을 읽고 쓰는 일만 담당한다.

저장 형식은 JSONL(제이슨 라인즈) = 한 줄에 JSON 하나.
- transactions.jsonl : 거래 내역      (TransactionRepository)
- categories.jsonl   : 카테고리 목록  (CategoryStore)
- budgets.jsonl      : 월별 예산      (BudgetStore)
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator

from .errors import NotFoundError, StorageError, ValidationError
from .models import Transaction

ENCODING = "utf-8"
DEFAULT_CATEGORIES: tuple[str, ...] = (
    "salary", "allowance", "food", "transport", "rent", "shopping", "etc",
)
_ID_PATTERN = re.compile(r"TX-(\d+)")


# ----------------------------------------------------------------------
# JSONL 공통 함수
# ----------------------------------------------------------------------
def read_jsonl(path: Path) -> Iterator[dict[str, Any]]:
    """파일을 '한 줄씩' 읽어서 딕셔너리로 내보내는 제너레이터.

    yield 덕분에 파일 전체를 메모리에 올리지 않는다.
    줄이 100만 개여도 메모리에는 지금 읽는 한 줄만 있다.
    """
    if not path.exists():
        return
    with path.open("r", encoding=ENCODING) as file:
        for line_number, line in enumerate(file, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                raise StorageError(
                    f"{path.name} 파일의 {line_number}번째 줄을 읽을 수 없습니다.",
                    "파일을 직접 고쳤다면 그 줄이 올바른 JSON 인지 확인하세요.",
                ) from None


def append_jsonl(path: Path, records: Iterable[dict[str, Any]]) -> int:
    """파일 끝에 줄을 덧붙인다. 덧붙인 줄 수를 돌려준다."""
    count = 0
    with path.open("a", encoding=ENCODING, newline="\n") as file:
        for record in records:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")
            count += 1
    return count


def write_jsonl_atomic(path: Path, records: Iterable[dict[str, Any]]) -> int:
    """파일 전체를 안전하게 다시 쓴다 (원자적 교체).

    1) 같은 폴더의 임시 파일에 먼저 전부 쓰고
    2) 다 쓴 뒤에 os.replace 로 원래 파일과 한 번에 바꿔치기한다.
    쓰는 도중에 프로그램이 꺼져도 원래 파일은 멀쩡하게 남는다.
    """
    fd, temp_name = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    count = 0
    try:
        with os.fdopen(fd, "w", encoding=ENCODING, newline="\n") as file:
            for record in records:
                file.write(json.dumps(record, ensure_ascii=False) + "\n")
                count += 1
            file.flush()
            os.fsync(file.fileno())
        os.replace(temp_name, path)
    except BaseException:
        if os.path.exists(temp_name):
            os.remove(temp_name)
        raise
    return count


# ----------------------------------------------------------------------
# 거래 저장소
# ----------------------------------------------------------------------
class TransactionRepository:
    """transactions.jsonl 을 읽고 쓰는 클래스."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def ensure(self) -> None:
        """파일이 없으면 빈 파일을 만든다."""
        if not self.path.exists():
            self.path.touch()

    def iter_all(self) -> Iterator[Transaction]:
        """모든 거래를 한 건씩 흘려보낸다 (스트리밍)."""
        for record in read_jsonl(self.path):
            yield Transaction.from_dict(record)

    def next_number(self) -> int:
        """다음에 쓸 id 번호 = 지금까지의 가장 큰 번호 + 1."""
        biggest = 0
        for tx in self.iter_all():
            match = _ID_PATTERN.fullmatch(tx.id)
            if match:
                biggest = max(biggest, int(match.group(1)))
        return biggest + 1

    @staticmethod
    def format_id(number: int) -> str:
        return f"TX-{number:06d}"

    def append_many(self, transactions: Iterable[Transaction]) -> int:
        return append_jsonl(self.path, (tx.to_dict() for tx in transactions))

    def get(self, tx_id: str) -> Transaction:
        for tx in self.iter_all():
            if tx.id == tx_id:
                return tx
        raise NotFoundError(
            f"없는 데이터입니다: id={tx_id}",
            "list 명령으로 id 를 확인하세요. 예: python -m budget_app list",
        )

    def rewrite(self, change: Callable[[Transaction], Transaction | None]) -> int:
        """모든 거래를 한 건씩 읽어 change 함수를 거친 뒤 새 파일로 쓴다.

        change 가 None 을 돌려주면 그 거래는 삭제된다.
        돌려주는 값: 새 파일에 남은 거래 수.
        """

        def changed_records() -> Iterator[dict[str, Any]]:
            for tx in self.iter_all():
                result = change(tx)
                if result is not None:
                    yield result.to_dict()

        return write_jsonl_atomic(self.path, changed_records())

    def update(self, tx_id: str, new_tx: Transaction) -> None:
        self.get(tx_id)  # 없으면 여기서 NotFoundError
        self.rewrite(lambda tx: new_tx if tx.id == tx_id else tx)

    def delete(self, tx_id: str) -> Transaction:
        target = self.get(tx_id)  # 없으면 여기서 NotFoundError
        self.rewrite(lambda tx: None if tx.id == tx_id else tx)
        return target

    def count_by_category(self, name: str) -> int:
        return sum(1 for tx in self.iter_all() if tx.category == name)

    def replace_category(self, old: str, new: str) -> int:
        """old 카테고리를 쓰는 거래를 모두 new 로 바꾼다. 바뀐 건수를 돌려준다."""
        moved = 0

        def change(tx: Transaction) -> Transaction:
            nonlocal moved
            if tx.category == old:
                tx.category = new
                moved += 1
            return tx

        self.rewrite(change)
        return moved


# ----------------------------------------------------------------------
# 카테고리 저장소
# ----------------------------------------------------------------------
class CategoryStore:
    """categories.jsonl 을 읽고 쓰는 클래스. (한 줄 예: {"name": "food"})"""

    def __init__(self, path: Path) -> None:
        self.path = path

    def ensure(self) -> bool:
        """파일이 없거나 비어 있으면 기본 카테고리를 만든다. 만들었으면 True."""
        if self.path.exists() and self.names():
            return False
        self._save(list(DEFAULT_CATEGORIES))
        return True

    def names(self) -> list[str]:
        # 카테고리는 많아야 수십 개라서 리스트로 통째로 읽어도 부담이 없다.
        return [str(record["name"]) for record in read_jsonl(self.path) if "name" in record]

    def exists(self, name: str) -> bool:
        return name in self.names()

    def add(self, name: str) -> None:
        names = self.names()
        if name in names:
            raise ValidationError(
                f"이미 있는 카테고리입니다: {name}",
                "목록 확인: python -m budget_app category list",
            )
        self._save(names + [name])

    def remove(self, name: str) -> None:
        names = self.names()
        if name not in names:
            raise NotFoundError(
                f"없는 카테고리입니다: {name}",
                "목록 확인: python -m budget_app category list",
            )
        names.remove(name)
        self._save(names)

    def _save(self, names: list[str]) -> None:
        write_jsonl_atomic(self.path, ({"name": name} for name in names))


# ----------------------------------------------------------------------
# 예산 저장소
# ----------------------------------------------------------------------
class BudgetStore:
    """budgets.jsonl 을 읽고 쓰는 클래스. (한 줄 예: {"month": "2024-01", "amount": 500000})"""

    def __init__(self, path: Path) -> None:
        self.path = path

    def ensure(self) -> None:
        if not self.path.exists():
            self.path.touch()

    def all(self) -> dict[str, int]:
        return {
            str(record["month"]): int(record["amount"])
            for record in read_jsonl(self.path)
            if "month" in record and "amount" in record
        }

    def get(self, month: str) -> int | None:
        return self.all().get(month)

    def set(self, month: str, amount: int) -> None:
        budgets = self.all()
        budgets[month] = amount  # 같은 달이 이미 있으면 덮어쓴다
        write_jsonl_atomic(
            self.path,
            ({"month": m, "amount": a} for m, a in sorted(budgets.items())),
        )

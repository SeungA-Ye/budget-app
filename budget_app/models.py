"""모델 계층: 데이터의 '모양'과 '규칙'을 정의한다.

- Transaction     : 거래 1건
- MonthlySummary  : 한 달 요약 결과
- validate_...    : 입력값 검증 함수들 (규칙에 안 맞으면 ValidationError)
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Any

from .errors import StorageError, ValidationError

TYPES: tuple[str, ...] = ("income", "expense")

_DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")
_MONTH_PATTERN = re.compile(r"\d{4}-(0[1-9]|1[0-2])")


# ----------------------------------------------------------------------
# 검증 함수: 문자열을 받아서, 올바르면 정리된 값을 돌려주고 틀리면 오류를 낸다.
# ----------------------------------------------------------------------
def validate_date(text: str) -> str:
    """'2024-01-15' 같은 날짜인지 확인한다."""
    text = text.strip()
    try:
        if not _DATE_PATTERN.fullmatch(text):
            raise ValueError
        date.fromisoformat(text)  # 2024-02-30 처럼 없는 날짜도 여기서 걸러진다
    except ValueError:
        raise ValidationError(
            "날짜 형식이 올바르지 않습니다 (YYYY-MM-DD).", "예: 2024-01-15"
        ) from None
    return text


def validate_month(text: str) -> str:
    """'2024-01' 같은 월인지 확인한다."""
    text = text.strip()
    if not _MONTH_PATTERN.fullmatch(text):
        raise ValidationError("월 형식이 올바르지 않습니다 (YYYY-MM).", "예: 2024-01")
    return text


def validate_type(text: str) -> str:
    """income(수입) 또는 expense(지출)만 허용한다."""
    text = text.strip().lower()
    if text not in TYPES:
        raise ValidationError(
            "타입은 income 또는 expense 만 쓸 수 있습니다.",
            "수입이면 income, 지출이면 expense 를 입력하세요.",
        )
    return text


def validate_positive_int(value: str | int, label: str = "금액") -> int:
    """1 이상의 정수인지 확인한다. (금액, --limit, --top 에 공통 사용)"""
    try:
        number = int(str(value).strip().replace(",", ""))
    except ValueError:
        raise ValidationError(
            f"{label} 값은 숫자(정수)여야 합니다.", "1 이상의 정수를 입력하세요. 예: 15000"
        ) from None
    if number <= 0:
        raise ValidationError(
            f"{label} 값은 0보다 큰 양수여야 합니다.", "1 이상의 정수를 입력하세요. 예: 15000"
        )
    return number


def normalize_category(text: str) -> str:
    """카테고리 이름을 정리한다 (앞뒤 공백 제거, 소문자로 통일)."""
    name = text.strip().lower()
    if not name:
        raise ValidationError("카테고리 이름이 비어 있습니다.", "예: food")
    return name


def parse_tags(text: str) -> list[str]:
    """'meal, lunch' -> ['meal', 'lunch'] (빈 칸과 중복은 버린다)."""
    tags: list[str] = []
    for piece in text.split(","):
        tag = piece.strip()
        if tag and tag not in tags:
            tags.append(tag)
    return tags


# ----------------------------------------------------------------------
# 데이터 클래스
# ----------------------------------------------------------------------
@dataclass
class Transaction:
    """거래 1건. 파일에는 이 내용이 JSON 한 줄로 저장된다."""

    id: str
    type: str
    date: str
    amount: int
    category: str
    memo: str = ""
    tags: list[str] = field(default_factory=list)

    @classmethod
    def from_raw(
        cls,
        tx_id: str,
        *,
        date: str,
        type: str,
        category: str,
        amount: str | int,
        memo: str = "",
        tags: str = "",
    ) -> Transaction:
        """사용자가 입력한 '문자열'들을 검증해서 Transaction 을 만든다."""
        return cls(
            id=tx_id,
            type=validate_type(type),
            date=validate_date(date),
            amount=validate_positive_int(amount),
            category=normalize_category(category),
            memo=memo.strip(),
            tags=parse_tags(tags),
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Transaction:
        """파일에서 읽은 딕셔너리를 Transaction 으로 바꾼다."""
        try:
            return cls(
                id=str(data["id"]),
                type=str(data["type"]),
                date=str(data["date"]),
                amount=int(data["amount"]),
                category=str(data["category"]),
                memo=str(data.get("memo", "")),
                tags=[str(tag) for tag in data.get("tags", [])],
            )
        except (KeyError, TypeError, ValueError):
            raise StorageError(
                f"거래 데이터에 필요한 항목이 빠져 있습니다: {data}",
                "transactions.jsonl 파일을 직접 고쳤다면 해당 줄을 확인하세요.",
            ) from None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def sort_key(self) -> tuple[str, str]:
        """최신순 정렬 기준: 날짜가 같으면 나중에 만든 id 가 더 최신."""
        return (self.date, self.id)

    def to_line(self) -> str:
        """화면에 보여 줄 한 줄 문자열."""
        parts = [self.id, self.date, self.type, self.category, str(self.amount), self.memo]
        if self.tags:
            parts.append(" ".join("#" + tag for tag in self.tags))
        return " | ".join(parts)


@dataclass
class MonthlySummary:
    """한 달 요약 결과."""

    month: str
    income: int = 0
    expense: int = 0
    count: int = 0
    by_category: dict[str, int] = field(default_factory=dict)
    budget: int | None = None

    @property
    def balance(self) -> int:
        return self.income - self.expense

    @property
    def usage_rate(self) -> float | None:
        """예산 사용률(%). 예산이 없으면 None."""
        if self.budget is None:
            return None
        return self.expense / self.budget * 100

    def top_categories(self, n: int) -> list[tuple[str, int]]:
        """지출이 큰 카테고리부터 n개."""
        ranked = sorted(self.by_category.items(), key=lambda item: (-item[1], item[0]))
        return ranked[:n]

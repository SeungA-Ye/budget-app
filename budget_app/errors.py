"""프로그램 전용 오류(예외) 모음.

모든 오류는 '원인(message)'과 '해결 힌트(hint)'를 함께 가진다.
화면에는 스택트레이스 대신 이 두 줄만 보여 준다.
"""

from __future__ import annotations


class AppError(Exception):
    """이 프로그램이 일부러 발생시키는 모든 오류의 부모 클래스."""

    def __init__(self, message: str, hint: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint


class ValidationError(AppError):
    """입력값이 규칙에 맞지 않을 때 (날짜 형식, 음수 금액 등)."""


class NotFoundError(AppError):
    """찾는 데이터가 없을 때 (없는 id, 없는 카테고리 등)."""


class StorageError(AppError):
    """저장 파일을 읽거나 쓰는 중 문제가 생겼을 때."""

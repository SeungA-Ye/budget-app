"""데코레이터 모음: 여러 명령에 똑같이 필요한 '공통 기능'을 한곳에 모았다.

- handle_errors : 오류가 나면 스택트레이스 대신 [오류]/[힌트]를 출력하고 종료 코드를 돌려준다.
- log_execution : 명령의 성공/실패와 걸린 시간을 로그 파일(app.log)에 남긴다.
"""

from __future__ import annotations

import functools
import logging
import os
import sys
import time
from pathlib import Path
from typing import Callable, ParamSpec

from .errors import AppError

P = ParamSpec("P")

logger = logging.getLogger("budget_app")
logger.addHandler(logging.NullHandler())
logger.propagate = False

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2
EXIT_CANCEL = 130


def setup_logging(data_dir: Path) -> None:
    """로그를 <데이터 폴더>/app.log 파일에 쌓도록 설정한다."""
    try:
        handler = logging.FileHandler(data_dir / "app.log", encoding="utf-8")
    except OSError:
        return  # 로그를 못 남겨도 프로그램 본래 기능은 계속되어야 한다
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)


def print_error(message: str, hint: str = "") -> None:
    """오류는 표준 오류(stderr)로 출력한다."""
    print(f"[오류] {message}", file=sys.stderr)
    if hint:
        print(f"[힌트] {hint}", file=sys.stderr)


def handle_errors(func: Callable[P, int]) -> Callable[P, int]:
    """예외 처리 데코레이터: 어떤 오류든 '원인 + 힌트'로 바꿔 보여 준다."""

    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> int:
        try:
            return func(*args, **kwargs)
        except AppError as error:  # 우리가 예상한 오류
            print_error(error.message, error.hint)
            return EXIT_ERROR
        except KeyboardInterrupt:  # Ctrl+C
            print("\n[취소] 사용자가 중단했습니다.", file=sys.stderr)
            return EXIT_CANCEL
        except PermissionError as error:
            print_error(
                f"파일에 접근할 권한이 없습니다: {error.filename}",
                "파일이 엑셀 등 다른 프로그램에서 열려 있으면 닫고 다시 실행하세요.",
            )
            return EXIT_ERROR
        except OSError as error:
            print_error(
                f"파일 작업 중 문제가 생겼습니다: {error}",
                "경로가 올바른지, 디스크에 여유가 있는지 확인하세요.",
            )
            return EXIT_ERROR
        except Exception as error:  # 예상하지 못한 오류
            if os.environ.get("BUDGET_APP_DEBUG"):
                raise  # 개발자용: 환경 변수를 켜면 원래 오류를 그대로 본다
            print_error(
                f"예상하지 못한 문제가 생겼습니다: {type(error).__name__}: {error}",
                "같은 문제가 반복되면 data 폴더의 app.log 를 확인하세요.",
            )
            return EXIT_ERROR

    return wrapper


def log_execution(func: Callable[P, int]) -> Callable[P, int]:
    """실행 로그 + 실행 시간 측정 데코레이터."""

    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> int:
        started = time.perf_counter()
        try:
            code = func(*args, **kwargs)
        except BaseException as error:
            elapsed_ms = (time.perf_counter() - started) * 1000
            logger.error(
                "%s 실패 (%.1fms) %s: %s",
                func.__name__, elapsed_ms, type(error).__name__, error,
            )
            raise  # 오류 처리는 handle_errors 가 맡는다
        elapsed_ms = (time.perf_counter() - started) * 1000
        logger.info("%s 완료 (%.1fms) code=%s", func.__name__, elapsed_ms, code)
        return code

    return wrapper

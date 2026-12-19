"""`python -m budget_app` 으로 실행했을 때 가장 먼저 실행되는 파일."""

import sys

from .cli import run

if __name__ == "__main__":
    # run() 이 돌려준 숫자가 프로그램의 종료 코드가 된다. (0 = 정상, 그 외 = 오류)
    sys.exit(run())

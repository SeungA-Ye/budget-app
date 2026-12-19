"""자동 테스트: 프로그램을 실제로 실행해 보고 결과를 확인한다.

실행 방법 (프로젝트 폴더에서):
    python -m unittest -v
"""

from __future__ import annotations

import csv
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
SAMPLE = PROJECT / "samples" / "import_sample.csv"


class CliTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.data = self.tmp / "data"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def run_app(self, *args: str, stdin: str = "") -> subprocess.CompletedProcess[str]:
        """python -m budget_app --data-dir <임시폴더> <args...> 를 실행한다."""
        return subprocess.run(
            [sys.executable, "-m", "budget_app", "--data-dir", str(self.data), *args],
            input=stdin, capture_output=True, text=True, encoding="utf-8",
            cwd=PROJECT, env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )

    def add(self, date: str, type_: str, category: str, amount: str, memo: str = "", tags: str = ""):
        answers = "\n".join([date, type_, category, amount, memo, tags]) + "\n"
        return self.run_app("add", stdin=answers)

    # ---- 초기 실행 ----
    def test_first_run_creates_three_files_and_default_categories(self) -> None:
        result = self.run_app("category", "list")
        self.assertEqual(result.returncode, 0)
        self.assertIn("food", result.stdout)
        for name in ("transactions.jsonl", "categories.jsonl", "budgets.jsonl"):
            self.assertTrue((self.data / name).exists(), name)

    # ---- add ----
    def test_add_saves_and_prints_id(self) -> None:
        result = self.add("2024-01-15", "expense", "food", "15000", "점심", "meal")
        self.assertEqual(result.returncode, 0)
        self.assertIn("[저장 완료] id=TX-000001", result.stdout)
        self.assertIn("[저장 완료] id=TX-000002", self.add("2024-01-16", "income", "salary", "100").stdout)

    def test_add_reasks_on_bad_input(self) -> None:
        answers = "2024/01/15\n2024-01-15\nspend\nexpense\nnope\nfood\n-5\n0\nabc\n15000\n\n\n"
        result = self.run_app("add", stdin=answers)
        self.assertEqual(result.returncode, 0)
        self.assertIn("날짜 형식이 올바르지 않습니다", result.stderr)
        self.assertIn("income 또는 expense", result.stderr)
        self.assertIn("등록되지 않은 카테고리", result.stderr)
        self.assertIn("양수", result.stderr)
        self.assertIn("[저장 완료]", result.stdout)

    def test_add_with_input_cut_off_fails_cleanly(self) -> None:
        result = self.run_app("add", stdin="2024-01-15\n")
        self.assertEqual(result.returncode, 1)
        self.assertIn("[오류]", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    # ---- list / search ----
    def test_list_is_latest_first_with_limit(self) -> None:
        self.add("2024-01-10", "expense", "food", "1000", "a")
        self.add("2024-03-01", "expense", "food", "3000", "c")
        self.add("2024-02-01", "expense", "food", "2000", "b")
        lines = self.run_app("list", "--limit", "2").stdout.strip().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertIn("2024-03-01", lines[0])
        self.assertIn("2024-02-01", lines[1])

    def test_search_conditions(self) -> None:
        self.add("2024-01-10", "expense", "food", "1000", "점심 김밥", "meal")
        self.add("2024-01-20", "expense", "transport", "2000", "버스")
        self.add("2024-02-05", "income", "salary", "5000", "월급")
        self.assertEqual(len(self.run_app("search", "--from", "2024-01-15", "--to", "2024-01-31").stdout.strip().splitlines()), 1)
        self.assertIn("TX-000001", self.run_app("search", "--q", "김밥").stdout)
        self.assertIn("TX-000001", self.run_app("search", "--tag", "meal").stdout)
        self.assertIn("TX-000003", self.run_app("search", "--type", "income").stdout)
        self.assertIn("TX-000002", self.run_app("search", "--category", "transport").stdout)
        self.assertIn("조건에 맞는 거래가 없습니다", self.run_app("search", "--q", "없는말").stdout)

    def test_single_dash_options_also_work(self) -> None:
        self.add("2024-01-10", "expense", "food", "1000")
        self.assertIn("TX-000001", self.run_app("list", "-limit", "1").stdout)
        self.assertEqual(self.run_app("list", "-help").returncode, 0)

    # ---- summary / budget ----
    def test_summary_with_budget_and_warning(self) -> None:
        self.add("2024-01-02", "income", "salary", "3000000")
        self.add("2024-01-05", "expense", "rent", "150000")
        self.add("2024-01-10", "expense", "food", "65000")
        self.assertIn("[저장 완료]", self.run_app("budget", "set", "--month", "2024-01", "--amount", "500000").stdout)
        out = self.run_app("summary", "--month", "2024-01", "--top", "3").stdout
        self.assertIn("총 수입: 3000000원", out)
        self.assertIn("총 지출: 215000원", out)
        self.assertIn("잔액: 2785000원", out)
        self.assertIn("예산: 500000원 (사용률 43.0%)", out)
        self.assertIn("1) rent 150000원", out)
        self.run_app("budget", "set", "--month", "2024-01", "--amount", "200000")
        self.assertIn("[경고]", self.run_app("summary", "--month", "2024-01").stdout)

    def test_summary_of_empty_month(self) -> None:
        result = self.run_app("summary", "--month", "2030-01")
        self.assertEqual(result.returncode, 0)
        self.assertIn("[데이터 없음]", result.stdout)

    # ---- category ----
    def test_category_add_and_remove_rules(self) -> None:
        self.assertEqual(self.run_app("category", "add", "hobby").returncode, 0)
        self.assertEqual(self.run_app("category", "add", "hobby").returncode, 1)
        self.add("2024-01-10", "expense", "hobby", "1000")
        blocked = self.run_app("category", "remove", "hobby")
        self.assertEqual(blocked.returncode, 1)
        self.assertIn("삭제할 수 없습니다", blocked.stderr)
        moved = self.run_app("category", "remove", "hobby", "--move-to", "etc")
        self.assertEqual(moved.returncode, 0)
        self.assertIn("| etc |", self.run_app("list").stdout)
        self.assertNotIn("hobby", self.run_app("category", "list").stdout)

    # ---- update / delete ----
    def test_update_and_delete(self) -> None:
        self.add("2024-01-10", "expense", "food", "1000", "원래")
        result = self.run_app("update", "--id", "TX-000001", "--amount", "2500", "--memo", "수정함")
        self.assertEqual(result.returncode, 0)
        self.assertIn("| 2500 | 수정함", self.run_app("list").stdout)
        self.assertEqual(self.run_app("update", "--id", "TX-000001", "--amount", "-5").returncode, 1)
        self.assertEqual(self.run_app("update", "--id", "TX-000001", "--category", "nope").returncode, 1)
        self.assertEqual(self.run_app("delete", "--id", "TX-000001").returncode, 0)
        self.assertIn("거래 내역이 없습니다", self.run_app("list").stdout)

    def test_missing_id_is_reported(self) -> None:
        for command in (("delete", "--id", "TX-999999"), ("update", "--id", "TX-999999", "--amount", "1")):
            result = self.run_app(*command)
            self.assertEqual(result.returncode, 1)
            self.assertIn("없는 데이터입니다", result.stderr)

    # ---- import / export ----
    def test_import_then_export_round_trip(self) -> None:
        result = self.run_app("import", "--from", str(SAMPLE))
        self.assertIn("[완료] imported=5, skipped=0", result.stdout)
        out = self.tmp / "export.csv"
        result = self.run_app("export", "--out", str(out), "--month", "2024-01")
        self.assertIn("(5 records)", result.stdout)
        with out.open(encoding="utf-8-sig", newline="") as file:
            rows = list(csv.DictReader(file))
        self.assertEqual(list(rows[0].keys()), ["date", "type", "category", "amount", "memo", "tags"])
        self.assertEqual(rows[1]["tags"], "home,fixed")
        self.assertIn("imported=5", self.run_app("import", "--from", str(out)).stdout)

    def test_import_skips_bad_rows(self) -> None:
        bad = self.tmp / "bad.csv"
        bad.write_text(
            "date,type,category,amount,memo,tags\n"
            "2024-01-01,expense,food,1000,ok,\n"
            "2024-13-01,expense,food,1000,bad date,\n"
            "2024-01-01,expense,unknown,1000,bad category,\n"
            "2024-01-01,expense,food,-1,bad amount,\n",
            encoding="utf-8",
        )
        result = self.run_app("import", "--from", str(bad))
        self.assertEqual(result.returncode, 0)
        self.assertIn("imported=1, skipped=3", result.stdout)

    def test_export_requires_period(self) -> None:
        result = self.run_app("export", "--out", str(self.tmp / "x.csv"))
        self.assertEqual(result.returncode, 1)
        self.assertIn("기간", result.stderr)

    # ---- 오류 처리 / 종료 코드 / 도움말 ----
    def test_usage_errors_and_help(self) -> None:
        self.assertEqual(self.run_app("nosuch").returncode, 2)
        self.assertEqual(self.run_app("delete").returncode, 2)
        self.assertEqual(self.run_app("summary", "--month", "2024-1").returncode, 1)
        self.assertEqual(self.run_app("list", "--limit", "0").returncode, 1)
        for command in (["--help"], ["add", "--help"], ["budget", "set", "--help"], ["category", "remove", "--help"]):
            result = self.run_app(*command)
            self.assertEqual(result.returncode, 0, command)
            self.assertIn("usage", result.stdout)

    def test_broken_data_file_gives_message_not_traceback(self) -> None:
        self.run_app("category", "list")
        (self.data / "transactions.jsonl").write_text("{broken\n", encoding="utf-8")
        result = self.run_app("list")
        self.assertEqual(result.returncode, 1)
        self.assertIn("[오류]", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_backup(self) -> None:
        result = self.run_app("backup")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(len(list((self.data / "backups").glob("*/transactions.jsonl"))), 1)


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import json
import pathlib
from decimal import Decimal

from bond_engine.cli import main
from bond_engine.io_loader import load_bonds_from_json


def test_mode_1_default_portfolio_execution() -> None:
    lines: list[str] = []
    exit_code = main([], print_fn=lines.append)
    output = "\n".join(lines)

    assert exit_code == 0
    assert "YUBI HIGH-PRECISION BOND PRICING ENGINE" in output
    assert "[IN0020240019]" in output
    assert "[US912828YV68]" in output
    assert "[IN0020250099]" in output
    assert "THROUGHPUT & LATENCY BENCHMARK" in output


def test_mode_2_custom_json_multi_and_single_bond(tmp_path: pathlib.Path) -> None:
    multi_file = tmp_path / "my_bonds.json"
    multi_payload = [
        {
            "isin": "CORP2026A",
            "face_value": "1000.00",
            "coupon_rate": "0.0850",
            "frequency": 2,
            "issue_date": "2025-01-15",
            "maturity_date": "2030-01-15",
            "day_count": "ACT/365F",
            "settlement_date": "2026-07-15",
            "ytm": "0.0800",
        },
        {
            "isin": "CORP2026B",
            "face_value": "500.00",
            "coupon_rate": "0.0600",
            "frequency": 4,
            "issue_date": "2024-06-01",
            "maturity_date": "2028-06-01",
            "day_count": "30/360_US",
            "settlement_date": "2026-12-01",
            "ytm": "0.0650",
        },
    ]
    multi_file.write_text(json.dumps(multi_payload), encoding="utf-8")

    loaded = load_bonds_from_json(multi_file)
    assert len(loaded) == 2
    assert isinstance(loaded[0].bond.face_value, Decimal)
    assert loaded[0].bond.face_value == Decimal("1000.00")

    lines: list[str] = []
    exit_code = main(["--input", str(multi_file)], print_fn=lines.append)
    output = "\n".join(lines)
    assert exit_code == 0
    assert "[CORP2026A]" in output
    assert "[CORP2026B]" in output

    single_file = tmp_path / "single_bond.json"
    single_file.write_text(json.dumps(multi_payload[0]), encoding="utf-8")
    single_lines: list[str] = []
    assert main(["--input", str(single_file)], print_fn=single_lines.append) == 0
    assert "[CORP2026A]" in "\n".join(single_lines)


def test_mode_2_custom_json_validation_errors(tmp_path: pathlib.Path) -> None:
    lines: list[str] = []
    assert main(["--input", str(tmp_path / "nonexistent.json")], print_fn=lines.append) == 1
    assert "Error: JSON input file not found" in lines[0]

    bad_syntax = tmp_path / "bad_syntax.json"
    bad_syntax.write_text("{broken json", encoding="utf-8")
    lines.clear()
    assert main(["--input", str(bad_syntax)], print_fn=lines.append) == 1
    assert "Malformed JSON" in lines[0]

    missing_field = tmp_path / "missing.json"
    missing_field.write_text(json.dumps([{"isin": "ONLY_ID"}]), encoding="utf-8")
    lines.clear()
    assert main(["--input", str(missing_field)], print_fn=lines.append) == 1
    assert "Missing required field(s)" in lines[0]

    bad_dates = tmp_path / "bad_dates.json"
    bad_dates.write_text(
        json.dumps(
            [
                {
                    "isin": "BADDATE1",
                    "face_value": "100",
                    "coupon_rate": "0.05",
                    "frequency": 2,
                    "issue_date": "2028-01-01",
                    "maturity_date": "2026-01-01",
                    "settlement_date": "2027-01-01",
                    "ytm": "0.05",
                }
            ]
        ),
        encoding="utf-8",
    )
    lines.clear()
    assert main(["--input", str(bad_dates)], print_fn=lines.append) == 1
    assert "strictly after 'issue_date'" in lines[0]

    bad_freq = tmp_path / "bad_freq.json"
    bad_freq.write_text(
        json.dumps(
            [
                {
                    "isin": "BADFREQ1",
                    "face_value": "100",
                    "coupon_rate": "0.05",
                    "frequency": 3,
                    "issue_date": "2025-01-01",
                    "maturity_date": "2030-01-01",
                    "settlement_date": "2026-01-01",
                    "ytm": "0.05",
                }
            ]
        ),
        encoding="utf-8",
    )
    lines.clear()
    assert main(["--input", str(bad_freq)], print_fn=lines.append) == 1
    assert "frequency" in lines[0]


def test_mode_3_interactive_terminal_input_multi_bond() -> None:
    responses = iter(
        [
            "INT-BOND-01",
            "-500",
            "1000.00",
            "2",
            "0.0750",
            "2024-01-15",
            "2034-01-15",
            "ACT/ACT_ICMA",
            "2026-12-05",
            "0.0700",
            "y",
            "INT-BOND-02",
            "500",
            "0",
            "0",
            "2025-01-01",
            "2028-01-01",
            "",
            "2026-06-01",
            "0.0600",
            "n",
        ]
    )
    printed: list[str] = []
    exit_code = main(
        ["--interactive"],
        input_fn=lambda _: next(responses),
        print_fn=printed.append,
    )
    output = "\n".join(printed)

    assert exit_code == 0
    assert "[Invalid Input]" in output
    assert "[INT-BOND-01]" in output
    assert "[INT-BOND-02]" in output

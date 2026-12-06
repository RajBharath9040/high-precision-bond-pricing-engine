from __future__ import annotations

import json
import pathlib
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, Callable

from .models import BondSpec, BusinessDayConvention, DayCountConvention


class BondInputError(ValueError):
    """Raised when JSON structure or bond specification fields are invalid."""


@dataclass(frozen=True)
class BondEvaluationInput:
    bond: BondSpec
    settlement_date: date
    ytm: Decimal


REQUIRED_FIELDS = (
    "isin",
    "face_value",
    "coupon_rate",
    "frequency",
    "issue_date",
    "maturity_date",
    "settlement_date",
    "ytm",
)


def parse_decimal(value: Any, field_name: str, record_idx: int | None = None) -> Decimal:
    prefix = f"Record #{record_idx}: " if record_idx is not None else ""
    if isinstance(value, bool) or value is None:
        raise BondInputError(f"{prefix}Field '{field_name}' must be a valid decimal number, got {type(value).__name__}.")
    if isinstance(value, (int, float, Decimal)):
        raw = str(value)
    elif isinstance(value, str):
        raw = value.strip()
        if not raw:
            raise BondInputError(f"{prefix}Field '{field_name}' cannot be empty.")
    else:
        raise BondInputError(f"{prefix}Field '{field_name}' must be a number or numeric string, got {type(value).__name__}.")

    try:
        dec = Decimal(raw)
    except InvalidOperation as exc:
        raise BondInputError(f"{prefix}Field '{field_name}' has invalid numeric value '{value}'.") from exc

    if not dec.is_finite():
        raise BondInputError(f"{prefix}Field '{field_name}' must be finite, got '{value}'.")
    return dec


def parse_iso_date(value: Any, field_name: str, record_idx: int | None = None) -> date:
    prefix = f"Record #{record_idx}: " if record_idx is not None else ""
    if not isinstance(value, str) or not value.strip():
        raise BondInputError(f"{prefix}Field '{field_name}' must be an ISO date string (YYYY-MM-DD).")
    try:
        return date.fromisoformat(value.strip())
    except ValueError as exc:
        raise BondInputError(f"{prefix}Field '{field_name}' has invalid date '{value}'. Expected YYYY-MM-DD.") from exc


def parse_frequency(value: Any, record_idx: int | None = None) -> int:
    prefix = f"Record #{record_idx}: " if record_idx is not None else ""
    if isinstance(value, bool):
        raise BondInputError(f"{prefix}Field 'frequency' must be an integer (0, 1, 2, 4, or 12), got bool.")
    if isinstance(value, str):
        raw = value.strip()
        if not raw.isdigit():
            raise BondInputError(f"{prefix}Field 'frequency' must be an integer (0, 1, 2, 4, or 12), got '{value}'.")
        freq = int(raw)
    elif isinstance(value, int):
        freq = value
    else:
        raise BondInputError(f"{prefix}Field 'frequency' must be an integer (0, 1, 2, 4, or 12), got {type(value).__name__}.")

    if freq not in (0, 1, 2, 4, 12):
        raise BondInputError(f"{prefix}Field 'frequency' must be one of 0, 1, 2, 4, 12; got {freq}.")
    return freq


def parse_day_count(value: Any, record_idx: int | None = None) -> DayCountConvention:
    prefix = f"Record #{record_idx}: " if record_idx is not None else ""
    if value is None:
        return DayCountConvention.ACT_ACT_ICMA
    if not isinstance(value, str) or not value.strip():
        raise BondInputError(f"{prefix}Field 'day_count' must be a non-empty string.")
    normalized = value.strip().upper().replace(" ", "_")
    aliases = {
        "ACT/ACT": DayCountConvention.ACT_ACT_ICMA,
        "ACT/ACT_ICMA": DayCountConvention.ACT_ACT_ICMA,
        "ACT_ACT_ICMA": DayCountConvention.ACT_ACT_ICMA,
        "ACT/360": DayCountConvention.ACT_360,
        "ACT_360": DayCountConvention.ACT_360,
        "ACT/365F": DayCountConvention.ACT_365F,
        "ACT/365": DayCountConvention.ACT_365F,
        "ACT_365F": DayCountConvention.ACT_365F,
        "30/360": DayCountConvention.THIRTY_360_US,
        "30/360_US": DayCountConvention.THIRTY_360_US,
        "THIRTY_360_US": DayCountConvention.THIRTY_360_US,
    }
    if normalized not in aliases:
        valid = ", ".join(c.value for c in DayCountConvention)
        raise BondInputError(f"{prefix}Unsupported 'day_count' '{value}'. Valid options: {valid}.")
    return aliases[normalized]


def parse_business_day_conv(value: Any, record_idx: int | None = None) -> BusinessDayConvention:
    prefix = f"Record #{record_idx}: " if record_idx is not None else ""
    if value is None:
        return BusinessDayConvention.MODIFIED_FOLLOWING
    if not isinstance(value, str) or not value.strip():
        raise BondInputError(f"{prefix}Field 'business_day_conv' must be a non-empty string.")
    normalized = value.strip().upper().replace(" ", "_")
    try:
        return BusinessDayConvention(normalized)
    except ValueError as exc:
        valid = ", ".join(c.value for c in BusinessDayConvention)
        raise BondInputError(f"{prefix}Unsupported 'business_day_conv' '{value}'. Valid options: {valid}.") from exc


def parse_bond_record(record: Any, record_idx: int = 1) -> BondEvaluationInput:
    if not isinstance(record, dict):
        raise BondInputError(f"Record #{record_idx}: Expected a JSON object, got {type(record).__name__}.")

    missing = [f for f in REQUIRED_FIELDS if f not in record or record[f] is None]
    if missing:
        raise BondInputError(f"Record #{record_idx}: Missing required field(s): {', '.join(missing)}.")

    isin_raw = record["isin"]
    if not isinstance(isin_raw, str) or not isin_raw.strip():
        raise BondInputError(f"Record #{record_idx}: Field 'isin' must be a non-empty string.")
    isin = isin_raw.strip()

    face_value = parse_decimal(record["face_value"], "face_value", record_idx)
    if face_value <= Decimal("0"):
        raise BondInputError(f"Record #{record_idx}: 'face_value' must be strictly positive, got {face_value}.")

    coupon_rate = parse_decimal(record["coupon_rate"], "coupon_rate", record_idx)
    if coupon_rate < Decimal("0"):
        raise BondInputError(f"Record #{record_idx}: 'coupon_rate' cannot be negative, got {coupon_rate}.")

    frequency = parse_frequency(record["frequency"], record_idx)
    if frequency == 0 and coupon_rate != Decimal("0"):
        raise BondInputError(f"Record #{record_idx}: Zero-coupon bond (frequency=0) must have coupon_rate=0.")

    issue_date = parse_iso_date(record["issue_date"], "issue_date", record_idx)
    maturity_date = parse_iso_date(record["maturity_date"], "maturity_date", record_idx)
    if maturity_date <= issue_date:
        raise BondInputError(
            f"Record #{record_idx}: 'maturity_date' ({maturity_date}) must be strictly after 'issue_date' ({issue_date})."
        )

    settlement_date = parse_iso_date(record["settlement_date"], "settlement_date", record_idx)
    if settlement_date < issue_date:
        raise BondInputError(
            f"Record #{record_idx}: 'settlement_date' ({settlement_date}) cannot precede 'issue_date' ({issue_date})."
        )

    ytm = parse_decimal(record["ytm"], "ytm", record_idx)
    freq_dec = Decimal(frequency if frequency > 0 else 1)
    if Decimal("1") + (ytm / freq_dec) <= Decimal("0"):
        raise BondInputError(f"Record #{record_idx}: 'ytm' ({ytm}) causes non-positive compounding base.")

    day_count = parse_day_count(record.get("day_count"), record_idx)
    business_day_conv = parse_business_day_conv(record.get("business_day_conv"), record_idx)

    holidays_raw = record.get("holidays", [])
    if holidays_raw is None:
        holidays_raw = []
    if not isinstance(holidays_raw, list):
        raise BondInputError(f"Record #{record_idx}: Field 'holidays' must be a list of YYYY-MM-DD strings.")
    holidays = frozenset(parse_iso_date(h, "holidays[]", record_idx) for h in holidays_raw)

    try:
        bond = BondSpec(
            isin=isin,
            face_value=face_value,
            coupon_rate=coupon_rate,
            frequency=frequency,
            issue_date=issue_date,
            maturity_date=maturity_date,
            day_count=day_count,
            business_day_conv=business_day_conv,
            holidays=holidays,
        )
    except ValueError as exc:
        raise BondInputError(f"Record #{record_idx}: {exc}") from exc

    return BondEvaluationInput(bond=bond, settlement_date=settlement_date, ytm=ytm)


def load_bonds_from_json(file_path: str | pathlib.Path) -> list[BondEvaluationInput]:
    path = pathlib.Path(file_path)
    if not path.exists():
        raise BondInputError(f"JSON input file not found: '{path}'.")
    if not path.is_file():
        raise BondInputError(f"Input path is not a file: '{path}'.")

    try:
        raw_text = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise BondInputError(f"Unable to read file '{path}': {exc}") from exc

    try:
        payload = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise BondInputError(
            f"Malformed JSON in '{path}' at line {exc.lineno}, column {exc.colno}: {exc.msg}."
        ) from exc

    if isinstance(payload, dict):
        records = [payload]
    elif isinstance(payload, list):
        records = payload
    else:
        raise BondInputError(
            f"Top-level JSON in '{path}' must be a list of bond objects or a single bond object, got {type(payload).__name__}."
        )

    if not records:
        raise BondInputError(f"JSON file '{path}' contains an empty bond list.")

    return [parse_bond_record(rec, record_idx=idx) for idx, rec in enumerate(records, start=1)]


def _prompt_valid(
    prompt_text: str,
    validator: Callable[[str], Any],
    input_fn: Callable[[str], str],
    print_fn: Callable[[str], None],
) -> Any:
    while True:
        raw = input_fn(prompt_text)
        try:
            return validator(raw)
        except BondInputError as exc:
            print_fn(f"  [Invalid Input] {exc}")


def collect_bonds_interactive(
    input_fn: Callable[[str], str] = input,
    print_fn: Callable[[str], None] = print,
) -> list[BondEvaluationInput]:
    """Prompts user interactively for one or more bond specifications with immediate validation."""
    items: list[BondEvaluationInput] = []
    print_fn("=== Interactive Bond Valuation Entry ===")
    print_fn("Day-Count Options: ACT/ACT_ICMA (default), ACT/360, ACT/365F, 30/360_US")
    print_fn("Payment Frequencies: 0 (Zero-Coupon), 1 (Annual), 2 (Semi-Annual), 4 (Quarterly), 12 (Monthly)\n")

    bond_num = 1
    while True:
        print_fn(f"--- Bond #{bond_num} ---")

        def _val_isin(s: str) -> str:
            cleaned = s.strip()
            if not cleaned:
                raise BondInputError("Bond ID cannot be empty.")
            return cleaned

        isin = _prompt_valid("Bond ID (ISIN / Identifier): ", _val_isin, input_fn, print_fn)

        def _val_face(s: str) -> Decimal:
            val = parse_decimal(s, "Face Value")
            if val <= Decimal("0"):
                raise BondInputError("Face Value must be strictly positive.")
            return val

        face_value = _prompt_valid("Face Value (e.g., 1000.00): ", _val_face, input_fn, print_fn)
        frequency = _prompt_valid(
            "Payment Frequency (0, 1, 2, 4, 12): ",
            lambda s: parse_frequency(s),
            input_fn,
            print_fn,
        )

        def _val_coupon(s: str) -> Decimal:
            val = parse_decimal(s, "Coupon Rate")
            if val < Decimal("0"):
                raise BondInputError("Coupon Rate cannot be negative.")
            if frequency == 0 and val != Decimal("0"):
                raise BondInputError("Zero-coupon bond (frequency=0) must have Coupon Rate = 0.")
            return val

        coupon_rate = _prompt_valid(
            "Coupon Rate as decimal (e.g., 0.0725 for 7.25%): ",
            _val_coupon,
            input_fn,
            print_fn,
        )

        issue_date = _prompt_valid(
            "Issue Date (YYYY-MM-DD): ",
            lambda s: parse_iso_date(s, "Issue Date"),
            input_fn,
            print_fn,
        )

        def _val_maturity(s: str) -> date:
            dt = parse_iso_date(s, "Maturity Date")
            if dt <= issue_date:
                raise BondInputError(f"Maturity Date ({dt}) must be strictly after Issue Date ({issue_date}).")
            return dt

        maturity_date = _prompt_valid("Maturity Date (YYYY-MM-DD): ", _val_maturity, input_fn, print_fn)

        def _val_dc(s: str) -> DayCountConvention:
            return parse_day_count(s if s.strip() else None)

        day_count = _prompt_valid(
            "Day-Count Convention [ACT/ACT_ICMA]: ",
            _val_dc,
            input_fn,
            print_fn,
        )

        def _val_settle(s: str) -> date:
            dt = parse_iso_date(s, "Settlement Date")
            if dt < issue_date:
                raise BondInputError(f"Settlement Date ({dt}) cannot precede Issue Date ({issue_date}).")
            return dt

        settlement_date = _prompt_valid("Settlement Date (YYYY-MM-DD): ", _val_settle, input_fn, print_fn)

        def _val_ytm(s: str) -> Decimal:
            val = parse_decimal(s, "Market Yield")
            freq_dec = Decimal(frequency if frequency > 0 else 1)
            if Decimal("1") + (val / freq_dec) <= Decimal("0"):
                raise BondInputError("Market Yield causes non-positive compounding base.")
            return val

        ytm = _prompt_valid(
            "Market Yield (YTM) as decimal (e.g., 0.0695): ",
            _val_ytm,
            input_fn,
            print_fn,
        )

        bond = BondSpec(
            isin=isin,
            face_value=face_value,
            coupon_rate=coupon_rate,
            frequency=frequency,
            issue_date=issue_date,
            maturity_date=maturity_date,
            day_count=day_count,
        )
        items.append(BondEvaluationInput(bond=bond, settlement_date=settlement_date, ytm=ytm))

        def _val_again(s: str) -> bool:
            ans = s.strip().lower()
            if ans in ("y", "yes"):
                return True
            if ans in ("n", "no", ""):
                return False
            raise BondInputError("Please enter 'y' or 'n'.")

        if not _prompt_valid("\nAdd another bond? (y/N): ", _val_again, input_fn, print_fn):
            break
        bond_num += 1
        print_fn("")

    return items

import pandas as pd
import pytest

from dvalidate import Check, Schema, ValidationError


def good_frame():
    return pd.DataFrame({
        "order_id": [1, 2, 3, 4],
        "amount": [10.0, 20.5, 0.0, 99.9],
        "status": ["paid", "paid", "refunded", "pending"],
        "email": ["a@x.com", "b@x.com", "c@x.com", "d@x.com"],
    })


SCHEMA = Schema([
    Check("order_id", kind="int", nullable=False, unique=True, min=1),
    Check("amount", kind="float", nullable=False, min=0.0, max=1000.0),
    Check("status", kind="str", nullable=False, allowed={"paid", "refunded", "pending"}),
    Check("email", kind="str", regex=r"[^@\s]+@[^@\s]+\.[a-z]+"),
])


def test_clean_frame_passes():
    report = SCHEMA.validate(good_frame())
    assert report.ok
    assert report.summary().startswith("OK:")
    report.raise_if_failed()          # must not raise


def test_missing_column_is_reported():
    df = good_frame().drop(columns=["amount"])
    report = SCHEMA.validate(df)
    assert not report.ok
    assert any(f.column == "amount" and f.rule == "missing" for f in report.failures)


def test_nulls_in_non_nullable_column():
    df = good_frame()
    df.loc[1, "amount"] = None
    report = SCHEMA.validate(df)
    assert any(f.rule == "not_null" and f.rows == 1 for f in report.failures)


def test_out_of_range_counts_rows():
    df = good_frame()
    df.loc[[0, 2], "amount"] = [-5.0, 5000.0]
    report = SCHEMA.validate(df)
    rules = {f.rule: f.rows for f in report.failures}
    assert rules[">= 0.0"] == 1
    assert rules["<= 1000.0"] == 1


def test_duplicates_are_all_flagged():
    df = good_frame()
    df.loc[3, "order_id"] = 1
    report = SCHEMA.validate(df)
    dup = [f for f in report.failures if f.rule == "unique"]
    assert dup and dup[0].rows == 2          # both members of the pair
    assert dup[0].examples == [0, 3]


def test_allowed_values_and_regex():
    df = good_frame()
    df.loc[0, "status"] = "cancelled"
    df.loc[1, "email"] = "not-an-email"
    report = SCHEMA.validate(df)
    assert any(f.rule == "allowed" and f.rows == 1 for f in report.failures)
    assert any(f.rule.startswith("regex") and f.rows == 1 for f in report.failures)


def test_wrong_dtype_is_reported():
    df = good_frame().astype({"amount": "int64"})
    report = SCHEMA.validate(df)
    assert any(f.column == "amount" and f.rule == "kind" for f in report.failures)
    # int is acceptable where "number" is asked for, float is not where "int" is asked for
    schema = Schema([Check("order_id", kind="float")])
    assert not schema.validate(good_frame()).ok


def test_extra_columns_rule():
    df = good_frame().assign(debug="x")
    assert Schema([Check("order_id")], allow_extra_columns=True).validate(df).ok
    report = Schema([Check("order_id")], allow_extra_columns=False).validate(df)
    assert any(f.rule == "extra_columns" for f in report.failures)


def test_min_rows_rule():
    report = Schema([Check("order_id")], min_rows=10).validate(good_frame())
    assert any(f.rule == "min_rows" for f in report.failures)


def test_raise_if_failed_carries_the_report():
    df = good_frame().drop(columns=["email"])
    with pytest.raises(ValidationError) as info:
        SCHEMA.validate(df).raise_if_failed()
    assert "email: missing" in str(info.value)


def test_nullable_column_with_nans_passes():
    df = good_frame()
    df["note"] = [None, "x", None, "y"]
    schema = Schema([Check("note", kind="str", nullable=True)])
    assert schema.validate(df).ok


def test_bad_kind_and_duplicate_checks_raise():
    with pytest.raises(ValueError):
        Check("x", kind="decimal")
    with pytest.raises(ValueError):
        Schema([Check("x"), Check("x")])

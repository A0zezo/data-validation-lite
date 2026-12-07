"""Declarative dataframe validation: column types, nullability, ranges,
uniqueness, allowed values, regexes and row counts, with one report.

Small on purpose - the point is a clear failure report you can log or fail a
pipeline on, not a rules engine.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

KINDS = ("int", "float", "number", "str", "bool", "datetime")


class ValidationError(AssertionError):
    def __init__(self, report):
        super().__init__(report.summary())
        self.report = report


@dataclass
class Check:
    column: str
    kind: str | None = None
    nullable: bool = True
    min: float | None = None
    max: float | None = None
    unique: bool = False
    allowed: set | None = None
    regex: str | None = None

    def __post_init__(self):
        if self.kind is not None and self.kind not in KINDS:
            raise ValueError(f"kind must be one of {KINDS}, got {self.kind!r}")


@dataclass
class Failure:
    column: str
    rule: str
    rows: int
    examples: list = field(default_factory=list)
    detail: str = ""
    unit: str = "row(s)"

    def __str__(self):
        ex = f" e.g. {self.examples}" if self.examples else ""
        return (f"{self.column}: {self.rule} ({self.rows} {self.unit})"
                f"{ex}{' - ' + self.detail if self.detail else ''}")


@dataclass
class Report:
    failures: list[Failure] = field(default_factory=list)
    n_rows: int = 0
    n_checks: int = 0

    @property
    def ok(self) -> bool:
        return not self.failures

    def summary(self) -> str:
        if self.ok:
            return f"OK: {self.n_checks} checks passed on {self.n_rows} rows"
        lines = [f"FAILED: {len(self.failures)} problem(s) in {self.n_rows} rows"]
        lines += [f"  - {f}" for f in self.failures]
        return "\n".join(lines)

    def raise_if_failed(self):
        if not self.ok:
            raise ValidationError(self)


def _matches_kind(series: pd.Series, kind: str) -> bool:
    if kind == "datetime":
        return pd.api.types.is_datetime64_any_dtype(series)
    if pd.api.types.is_bool_dtype(series):
        return kind == "bool"
    if pd.api.types.is_integer_dtype(series):
        return kind in ("int", "number")
    if pd.api.types.is_float_dtype(series):
        return kind in ("float", "number")
    if pd.api.types.is_object_dtype(series) or pd.api.types.is_string_dtype(series):
        return kind == "str"
    return False


class Schema:
    def __init__(self, checks: list[Check], allow_extra_columns: bool = True, min_rows: int = 0):
        self.checks = checks
        self.allow_extra_columns = allow_extra_columns
        self.min_rows = min_rows
        self._by_name = {c.column: c for c in checks}
        if len(self._by_name) != len(checks):
            raise ValueError("duplicate column in checks")

    def validate(self, df: pd.DataFrame) -> Report:
        report = Report(n_rows=len(df), n_checks=len(self.checks) + 2)
        if len(df) < self.min_rows:
            report.failures.append(Failure("<frame>", "min_rows", len(df),
                                           detail=f"expected at least {self.min_rows}"))

        if not self.allow_extra_columns:
            extra = [c for c in df.columns if c not in self._by_name]
            if extra:
                report.failures.append(Failure("<frame>", "extra_columns", len(extra),
                                               detail=f"not in the schema: {extra[:5]}",
                                               unit="column(s)"))

        for check in self.checks:
            if check.column not in df.columns:
                report.failures.append(Failure(check.column, "missing", 0))
                continue
            s = df[check.column]
            idx = s.index

            if check.kind and not _matches_kind(s, check.kind):
                report.failures.append(
                    Failure(check.column, "kind", len(s), detail=f"got {s.dtype}, wanted {check.kind}")
                )

            nulls = s.isna()
            if not check.nullable and nulls.any():
                report.failures.append(Failure(check.column, "not_null", int(nulls.sum()),
                                               examples=idx[nulls][:5].tolist()))

            if check.min is not None:
                bad = s.notna() & (s < check.min)
                if bad.any():
                    report.failures.append(Failure(check.column, f">= {check.min}", int(bad.sum()),
                                                   examples=idx[bad][:5].tolist()))
            if check.max is not None:
                bad = s.notna() & (s > check.max)
                if bad.any():
                    report.failures.append(Failure(check.column, f"<= {check.max}", int(bad.sum()),
                                                   examples=idx[bad][:5].tolist()))

            if check.unique:
                dup = s.notna() & s.duplicated(keep=False)
                if dup.any():
                    report.failures.append(Failure(check.column, "unique", int(dup.sum()),
                                                   examples=idx[dup][:5].tolist()))

            if check.allowed is not None:
                bad = s.notna() & ~s.isin(list(check.allowed))
                if bad.any():
                    report.failures.append(Failure(check.column, "allowed", int(bad.sum()),
                                                   examples=idx[bad][:5].tolist()))

            if check.regex is not None:
                as_str = s.astype("string")
                bad = s.notna() & ~as_str.str.fullmatch(check.regex).fillna(False).astype(bool)
                if bad.any():
                    report.failures.append(Failure(check.column, f"regex {check.regex}", int(bad.sum()),
                                                   examples=idx[bad][:5].tolist()))

        return report

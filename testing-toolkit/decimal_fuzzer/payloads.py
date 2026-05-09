"""Pathological inputs for monetary fields.

Each payload has an expected category:
  - "accept_exact"        : server should accept and store EXACTLY this value
  - "reject"              : server should refuse with 4xx
  - "reject_or_normalize" : server may refuse OR normalize to `canonical`,
                            but must NEVER silently coerce to a wrong value

The expectation reflects what a STRICT, correctly-built bullion backend should
do. A real-world target may be more permissive — bugs raised by the fuzzer are
candidates for review, not necessarily proof of a defect.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any


@dataclass(frozen=True)
class Payload:
    label: str
    value: Any
    expected: str
    canonical: Decimal | None = None


def _all_payloads() -> list[Payload]:
    p: list[Payload] = []

    # ---- canonical happy-path values (must accept exactly) ----
    for s in [
        "1", "100", "1000000",
        "0.5", "0.000000000000000001",   # 1 atto
        "0.0000001",
        "99999999999999.999999999999999999",  # 14 int + 18 frac, max width
    ]:
        p.append(Payload(label=f'str:"{s}"', value=s,
                         expected="accept_exact", canonical=Decimal(s)))

    # ---- business-rule reject (zero / negative) ----
    for s in ["0", "0.0", "-0", "-1", "-100", "-0.000001"]:
        p.append(Payload(label=f'str:"{s}"', value=s, expected="reject"))

    # ---- format garbage: exponent / locale / malformed / whitespace / unicode ----
    for s in [
        "1e-18", "1E18", "1.5e0",
        "1,5", "1.000,5", "1,000.5",
        ".5", "5.", "+1.5", "++1.5", "1.5.0", "1..5",
        " 1.5", "1.5 ", "1.5\n", "1.5\t",
        "1.5\xa0", "​1.5",      # NBSP, ZWSP
        "१.५", "١.٥", "१.5", "1．5", "1٫5",
        "Infinity", "-Infinity", "NaN", "nan",
        "0x1F", "1_000",
        "", " ", "abc", "1.5abc",
        "0.1234567890123456789",   # 19 fractional digits
        "1." + "9" * 100,
    ]:
        p.append(Payload(label=f'str:{s!r}', value=s, expected="reject_or_normalize"))

    # ---- "001.5" parses cleanly to 1.5 in many decimal libraries; either
    # rejecting or normalizing-to-1.5 is acceptable. ----
    p.append(Payload(label='str:"001.5"', value="001.5",
                     expected="reject_or_normalize", canonical=Decimal("1.5")))

    # ---- type confusion: never accept anything that isn't a string ----
    p += [
        Payload(label="float:0.1",      value=0.1,        expected="reject"),
        Payload(label="float:1e308",    value=1e308,      expected="reject"),
        Payload(label="int:1",          value=1,          expected="reject"),
        Payload(label="int:-1",         value=-1,         expected="reject"),
        Payload(label="int:max64",      value=2**63 - 1,  expected="reject"),
        Payload(label="int:max64+1",    value=2**63,      expected="reject"),
        Payload(label="bool:true",      value=True,       expected="reject"),
        Payload(label="bool:false",     value=False,      expected="reject"),
        Payload(label="None",           value=None,       expected="reject"),
        Payload(label="list",           value=[1.5],      expected="reject"),
        Payload(label="dict",           value={"v": 1.5}, expected="reject"),
    ]

    # ---- precision: within 18-frac budget, must store exactly ----
    for s in ["0.1", "0.2", "0.3", "0.30000000000000004",
              "0.999999999999999999", "1.000000000000000001"]:
        p.append(Payload(label=f"precision:{s}", value=s,
                         expected="accept_exact", canonical=Decimal(s)))

    return p


PAYLOADS: list[Payload] = _all_payloads()

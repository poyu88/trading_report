"""複委託多片段 ROUND_HALF_UP、H1／H2／W／L(N)、來源驗證與四態判定。

全程 ``Decimal``；禁止 float。不修改原始交易。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

TWOPLACES = Decimal("0.01")
HALF_CENT = Decimal("0.005")
WARNING_W = Decimal("0.05")

CbVerdictCode = Literal[
    "PASS",
    "PASS_WITH_WARNING",
    "REVIEW_REQUIRED",
    "BLOCKING",
]

SourceCheckStatus = Literal["PASS", "BLOCKING", "REVIEW_REQUIRED"]
ConfirmedRounding = Literal["nearest"]


def q2_half_up(value: Decimal) -> Decimal:
    return value.quantize(TWOPLACES, rounding=ROUND_HALF_UP)


def management_limit_l(n: int) -> Decimal:
    """階梯式管理上限 ``L(N)``（§9.3.2）。"""
    if n <= 0:
        return Decimal(0)
    if n <= 10:
        return Decimal(n) * HALF_CENT
    # N>10：0.05 + 0.005 × ceil((N-10)/2)
    extra = math.ceil((n - 10) / 2)
    return WARNING_W + Decimal(extra) * HALF_CENT


def theoretical_max_e(n: int) -> Decimal:
    return Decimal(n) * HALF_CENT


def source_difference_limit_l_s(*, quantity: int, unit_price_precision: int) -> Decimal:
    """保守來源差異上限 ``L_S = qty × 10^(-p) / 2 + 0.005``（§9.3.3）。"""
    if quantity < 0:
        raise ValueError("quantity must be non-negative")
    if unit_price_precision < 0:
        raise ValueError("unit_price_precision must be non-negative")
    step = Decimal(10) ** (-unit_price_precision)
    return Decimal(quantity) * step / Decimal(2) + HALF_CENT


@dataclass(frozen=True)
class CbSourceValidation:
    status: SourceCheckStatus
    source_diff: Decimal
    l_s: Decimal | None
    unit_price_precision: int | None
    message: str


def validate_cb_source_gross(
    *,
    source_gross: Decimal,
    quantity: int,
    unit_price: Decimal,
    unit_price_precision: int | None = None,
    unit_price_rounding: ConfirmedRounding | None = None,
) -> CbSourceValidation:
    """來源價金驗證（方案 B）：S 與 E 分離；不將 Sample HALF_UP 觀察升為強制等式。

    - 整筆 HALF_UP 完全一致 → PASS
    - 已確認 nearest＋精度 p → ``abs(S) ≤ L_S`` 否則 BLOCKING
    - 精度／捨入未確認 → REVIEW REQUIRED（不猜測、不補差）
    """
    whole_exact = Decimal(quantity) * unit_price
    source_diff = source_gross - whole_exact
    if source_gross == q2_half_up(whole_exact):
        return CbSourceValidation(
            status="PASS",
            source_diff=source_diff,
            l_s=None,
            unit_price_precision=unit_price_precision,
            message="來源價金與整筆 ROUND_HALF_UP(量×均價,0.01) 一致",
        )
    if unit_price_precision is None or unit_price_rounding != "nearest":
        return CbSourceValidation(
            status="REVIEW_REQUIRED",
            source_diff=source_diff,
            l_s=None,
            unit_price_precision=unit_price_precision,
            message="來源均價精度或捨入方式未確認；不猜測、不補差",
        )
    l_s = source_difference_limit_l_s(
        quantity=quantity, unit_price_precision=unit_price_precision
    )
    if abs(source_diff) > l_s:
        return CbSourceValidation(
            status="BLOCKING",
            source_diff=source_diff,
            l_s=l_s,
            unit_price_precision=unit_price_precision,
            message="來源差異超過適用 L_S",
        )
    return CbSourceValidation(
        status="PASS",
        source_diff=source_diff,
        l_s=l_s,
        unit_price_precision=unit_price_precision,
        message="來源差異在已確認精度之 L_S 內",
    )


@dataclass(frozen=True)
class CbRoundingVerdict:
    code: CbVerdictCode
    n: int
    e_abs: Decimal
    l_n: Decimal
    h1_ok: bool
    h2_ok: bool
    message: str


@dataclass(frozen=True)
class CbFragmentGrossResult:
    quantities: list[int]
    unit_price: Decimal
    source_gross: Decimal
    exact: list[Decimal]
    rounded: list[Decimal]
    e_i: list[Decimal]
    e_sum: Decimal
    source_diff: Decimal
    correction_c: Decimal
    final_gross: list[Decimal]
    verdict: CbRoundingVerdict
    applied_last_fragment_correction: bool
    rounding_delta: Decimal  # == C when applied；否則 0
    conservation_ok: bool
    source_validation: CbSourceValidation | None = None


def classify_cb_rounding_verdict(
    *,
    n: int,
    e_i: list[Decimal],
    e_sum: Decimal,
    h1_ok: bool,
    h2_ok: bool,
    source_anomaly: bool,
    negative_final: bool,
    source_precision_unknown: bool = False,
) -> CbRoundingVerdict:
    """依 §9.3.3 四態分類（不含最後片段相對％失真誤判）。"""
    _ = e_i
    e_abs = abs(e_sum)
    l_n = management_limit_l(n)
    tmax = theoretical_max_e(n)

    if source_anomaly or negative_final or (not h1_ok) or (not h2_ok) or e_abs > tmax:
        return CbRoundingVerdict(
            code="BLOCKING",
            n=n,
            e_abs=e_abs,
            l_n=l_n,
            h1_ok=h1_ok,
            h2_ok=h2_ok,
            message="違反 H1／H2、來源差異超 L_S、理論上限或不合理負價金",
        )
    if source_precision_unknown:
        return CbRoundingVerdict(
            code="REVIEW_REQUIRED",
            n=n,
            e_abs=e_abs,
            l_n=l_n,
            h1_ok=h1_ok,
            h2_ok=h2_ok,
            message="來源精度／捨入未確認；確認完成前不得正常匯出、不得靜默補 C",
        )
    if e_abs <= WARNING_W:
        return CbRoundingVerdict(
            code="PASS",
            n=n,
            e_abs=e_abs,
            l_n=l_n,
            h1_ok=h1_ok,
            h2_ok=h2_ok,
            message="H1／H2 通過且 |E|≤W",
        )
    if e_abs <= l_n:
        return CbRoundingVerdict(
            code="PASS_WITH_WARNING",
            n=n,
            e_abs=e_abs,
            l_n=l_n,
            h1_ok=h1_ok,
            h2_ok=h2_ok,
            message="W<|E|≤L(N)；可由實際 e_i 解釋",
        )
    # L(N) < |E| ≤ N×0.005
    return CbRoundingVerdict(
        code="REVIEW_REQUIRED",
        n=n,
        e_abs=e_abs,
        l_n=l_n,
        h1_ok=h1_ok,
        h2_ok=h2_ok,
        message="L(N)<|E|≤理論上限；確認完成前不得正常匯出",
    )


def _source_flags(
    validation: CbSourceValidation,
) -> tuple[bool, bool]:
    """回傳 (source_anomaly, source_precision_unknown)。"""
    if validation.status == "BLOCKING":
        return True, False
    if validation.status == "REVIEW_REQUIRED":
        return False, True
    return False, False


def allocate_cb_fragment_gross(
    unit_price: Decimal,
    source_gross: Decimal,
    qtys: list[int],
    *,
    trade_id: str | None = None,
    unit_price_precision: int | None = None,
    unit_price_rounding: ConfirmedRounding | None = None,
) -> CbFragmentGrossResult:
    """多片段 HALF_UP 價金分配；合理尾差由最後片段承接。

    單片段：直接採用 ``source_gross``（不計拆分 E 驅動 W／L 帶）。
    僅 PASS／PASS WITH WARNING 套用最後片段 ``C``；REVIEW／BLOCKING 不靜默補差。
    """
    _ = trade_id
    n = len(qtys)
    total_qty = int(sum(qtys))
    if n == 0:
        verdict = CbRoundingVerdict(
            code="PASS",
            n=0,
            e_abs=Decimal(0),
            l_n=Decimal(0),
            h1_ok=True,
            h2_ok=True,
            message="無片段",
        )
        return CbFragmentGrossResult(
            quantities=[],
            unit_price=unit_price,
            source_gross=source_gross,
            exact=[],
            rounded=[],
            e_i=[],
            e_sum=Decimal(0),
            source_diff=source_gross,
            correction_c=source_gross,
            final_gross=[],
            verdict=verdict,
            applied_last_fragment_correction=False,
            rounding_delta=Decimal(0),
            conservation_ok=source_gross == 0,
            source_validation=None,
        )

    source_val = validate_cb_source_gross(
        source_gross=source_gross,
        quantity=total_qty,
        unit_price=unit_price,
        unit_price_precision=unit_price_precision,
        unit_price_rounding=unit_price_rounding,
    )
    source_anomaly, source_precision_unknown = _source_flags(source_val)

    if n == 1:
        exact = [Decimal(qtys[0]) * unit_price]
        rounded = [q2_half_up(exact[0])]
        e_i = [exact[0] - rounded[0]]
        e_sum = e_i[0]
        source_diff = source_val.source_diff
        correction_c = source_gross - rounded[0]
        if correction_c != source_diff + e_sum:
            raise AssertionError("C must equal S + E")
        # 單片段：最終仍＝來源價金
        final = [source_gross]
        negative = final[0] < 0
        verdict = classify_cb_rounding_verdict(
            n=1,
            e_i=e_i,
            e_sum=Decimal(0),
            h1_ok=True,
            h2_ok=True,
            source_anomaly=source_anomaly,
            negative_final=negative,
            source_precision_unknown=source_precision_unknown,
        )
        if negative and verdict.code != "BLOCKING":
            verdict = CbRoundingVerdict(
                code="BLOCKING",
                n=1,
                e_abs=abs(e_sum),
                l_n=management_limit_l(1),
                h1_ok=True,
                h2_ok=True,
                message="單片段來源價金為不合理負值",
            )
        ok = (
            sum(final, Decimal(0)) == source_gross
            and not negative
            and verdict.code not in ("BLOCKING", "REVIEW_REQUIRED")
        )
        return CbFragmentGrossResult(
            quantities=list(qtys),
            unit_price=unit_price,
            source_gross=source_gross,
            exact=exact,
            rounded=rounded,
            e_i=e_i,
            e_sum=e_sum,
            source_diff=source_diff,
            correction_c=correction_c,
            final_gross=final,
            verdict=verdict,
            applied_last_fragment_correction=True,
            rounding_delta=correction_c,
            conservation_ok=ok,
            source_validation=source_val,
        )

    exact = [Decimal(q) * unit_price for q in qtys]
    rounded = [q2_half_up(x) for x in exact]
    e_i = [ex - rd for ex, rd in zip(exact, rounded, strict=True)]
    e_sum = sum(e_i, Decimal(0))
    source_diff = source_val.source_diff
    correction_c = source_gross - sum(rounded, Decimal(0))
    if correction_c != source_diff + e_sum:
        raise AssertionError("C must equal S + E")

    h1_ok = all(abs(e) <= HALF_CENT for e in e_i)
    h2_ok = abs(e_sum) <= theoretical_max_e(n)

    trial_final = list(rounded)
    trial_final[-1] = trial_final[-1] + correction_c
    negative = any(x < 0 for x in trial_final)

    verdict = classify_cb_rounding_verdict(
        n=n,
        e_i=e_i,
        e_sum=e_sum,
        h1_ok=h1_ok,
        h2_ok=h2_ok,
        source_anomaly=source_anomaly,
        negative_final=negative,
        source_precision_unknown=source_precision_unknown,
    )

    # 僅 PASS／PASS WITH WARNING 套用 C；REVIEW／BLOCKING 禁止靜默補差
    apply_c = verdict.code in ("PASS", "PASS_WITH_WARNING")
    if apply_c:
        final_gross = trial_final
        rounding_delta = correction_c
    else:
        final_gross = list(rounded)
        rounding_delta = Decimal(0)

    conservation_ok = (
        sum(final_gross, Decimal(0)) == source_gross and apply_c and not negative
    )

    return CbFragmentGrossResult(
        quantities=list(qtys),
        unit_price=unit_price,
        source_gross=source_gross,
        exact=exact,
        rounded=rounded,
        e_i=e_i,
        e_sum=e_sum,
        source_diff=source_diff,
        correction_c=correction_c,
        final_gross=final_gross,
        verdict=verdict,
        applied_last_fragment_correction=apply_c,
        rounding_delta=rounding_delta,
        conservation_ok=conservation_ok,
        source_validation=source_val,
    )

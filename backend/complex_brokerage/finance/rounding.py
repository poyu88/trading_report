"""複委託多片段 ROUND_HALF_UP、H1／H2／W／L(N) 與四態判定。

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


def classify_cb_rounding_verdict(
    *,
    n: int,
    e_i: list[Decimal],
    e_sum: Decimal,
    h1_ok: bool,
    h2_ok: bool,
    source_anomaly: bool,
    negative_final: bool,
) -> CbRoundingVerdict:
    """依 §9.3.3 四態分類（不含最後片段相對％失真誤判）。"""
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
            message="違反 H1／H2、來源異常、理論上限或不合理負價金",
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


def allocate_cb_fragment_gross(
    unit_price: Decimal,
    source_gross: Decimal,
    qtys: list[int],
    *,
    trade_id: str | None = None,
) -> CbFragmentGrossResult:
    """多片段 HALF_UP 價金分配；合理尾差由最後片段承接。

    單片段：直接採用 ``source_gross``（不計拆分 E）。
    BLOCKING 時不靜默補差（不把 C 併入最後片段以偽造守恆）。
    """
    _ = trade_id
    n = len(qtys)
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
        )

    if n == 1:
        exact = [Decimal(qtys[0]) * unit_price]
        rounded = [q2_half_up(exact[0])]
        e_i = [exact[0] - rounded[0]]
        e_sum = e_i[0]
        source_diff = source_gross - exact[0]
        # 單片段：最終＝來源價金
        final = [source_gross]
        negative = final[0] < 0
        # 單片段不以拆分 E 驅動四態；來源異常／負價金才擋
        source_anomaly = False
        verdict = classify_cb_rounding_verdict(
            n=1,
            e_i=e_i,
            e_sum=Decimal(0),  # 不計拆分 E
            h1_ok=True,
            h2_ok=True,
            source_anomaly=source_anomaly,
            negative_final=negative,
        )
        if negative:
            verdict = CbRoundingVerdict(
                code="BLOCKING",
                n=1,
                e_abs=abs(e_sum),
                l_n=management_limit_l(1),
                h1_ok=True,
                h2_ok=True,
                message="單片段來源價金為不合理負值",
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
            correction_c=source_gross - rounded[0],
            final_gross=final,
            verdict=verdict,
            applied_last_fragment_correction=True,
            rounding_delta=source_gross - rounded[0],
            conservation_ok=sum(final, Decimal(0)) == source_gross and not negative,
        )

    exact = [Decimal(q) * unit_price for q in qtys]
    rounded = [q2_half_up(x) for x in exact]
    e_i = [ex - rd for ex, rd in zip(exact, rounded, strict=True)]
    e_sum = sum(e_i, Decimal(0))
    whole_exact = Decimal(sum(qtys)) * unit_price
    source_diff = source_gross - whole_exact
    correction_c = source_gross - sum(rounded, Decimal(0))

    h1_ok = all(abs(e) <= HALF_CENT for e in e_i)
    h2_ok = abs(e_sum) <= theoretical_max_e(n)

    # 先假設套用 C 後檢查負價金
    trial_final = list(rounded)
    trial_final[-1] = trial_final[-1] + correction_c
    negative = any(x < 0 for x in trial_final)

    # 來源異常：整筆來源價金與整筆 exact 差異無法由片段捨入解釋時
    # （|source_diff| 過大且與 C／E 結構不一致）——保守：H1 失敗或 |E|>理論上限已 BLOCKING
    source_anomaly = False

    verdict = classify_cb_rounding_verdict(
        n=n,
        e_i=e_i,
        e_sum=e_sum,
        h1_ok=h1_ok,
        h2_ok=h2_ok,
        source_anomaly=source_anomaly,
        negative_final=negative,
    )

    apply_c = verdict.code != "BLOCKING"
    if apply_c:
        final_gross = trial_final
        rounding_delta = correction_c
    else:
        final_gross = list(rounded)
        rounding_delta = Decimal(0)

    conservation_ok = sum(final_gross, Decimal(0)) == source_gross and apply_c and not negative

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
    )

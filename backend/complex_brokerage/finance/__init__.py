"""FR-14 Stage 4：複委託財務投影（HALF_UP 尾差／八費／四態）。"""

from __future__ import annotations

from backend.complex_brokerage.finance.projection import (
    CbFinanceProjection,
    project_cb_finance_for_account,
)
from backend.complex_brokerage.finance.rounding import (
    CbFragmentGrossResult,
    CbRoundingVerdict,
    allocate_cb_fragment_gross,
    classify_cb_rounding_verdict,
    management_limit_l,
)

__all__ = [
    "CbFinanceProjection",
    "CbFragmentGrossResult",
    "CbRoundingVerdict",
    "allocate_cb_fragment_gross",
    "classify_cb_rounding_verdict",
    "management_limit_l",
    "project_cb_finance_for_account",
]

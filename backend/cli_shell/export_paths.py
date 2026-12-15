"""共通匯出路徑準備（FR-18 D-08：安全閘先於 mkdir）。"""

from __future__ import annotations

from pathlib import Path

from backend.config import guard_operational_path
from backend.domain.exceptions import TradingReportError
from backend.services.batch_workflow_service import production_cli_mode


def ensure_output_dir(
    path: Path,
    *,
    production: bool | None = None,
    label: str = "輸出目錄",
) -> Path:
    """在建立目錄前執行路徑安全閘，再 ``mkdir(parents=True)``。

    Args:
        path: 目標輸出目錄。
        production: 正式模式旗標；``None`` 時依 ``production_cli_mode()``。
        label: 閘門錯誤標籤。

    Returns:
        已 resolve 且已確保存在的目錄路徑。

    Raises:
        TradingReportError: 路徑未通過安全閘。
    """
    prod = production_cli_mode() if production is None else production
    resolved = guard_operational_path(
        Path(path).expanduser().resolve(),
        production=prod,
        label=label,
    )
    if resolved.exists() and not resolved.is_dir():
        raise TradingReportError(f"{label}不是目錄：{resolved}")
    resolved.mkdir(parents=True, exist_ok=True)
    return resolved

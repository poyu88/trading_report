"""SQLite 備份。"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

from backend.config import formal_backup_dir, guard_operational_path


def backup_database(
    db_path: Path,
    output_dir: Path | None = None,
    *,
    readonly_source: bool = True,
    dest_name: str | None = None,
    production: bool = False,
) -> Path:
    """以 SQLite Backup API 複製資料庫。

    預設以 `mode=ro` 開啟來源，避免誤寫正式庫；仍會寫入 dest。
    未指定 ``output_dir`` 時使用 ``formal_backup_dir``（正式模式須外部根）。

    開發模式：來源、預設／明示目的地與最終解析路徑皆不得落在正式外部根內。
    正式模式：目的地不得落在開發工作區；DB 來源仍由呼叫端／CLI 閘門約束。
    檢查須在建立目錄、開啟 DB 或寫入檔案**之前**完成。
    """
    src = guard_operational_path(
        Path(db_path), production=production, label="備份來源 DB"
    )
    dest_dir = guard_operational_path(
        Path(output_dir or formal_backup_dir(production=production)),
        production=production,
        label="備份目的地",
    )
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest = guard_operational_path(
        dest_dir / (dest_name or f"trading_backup_{stamp}.db"),
        production=production,
        label="備份目的檔",
    )
    if not src.is_file():
        raise FileNotFoundError(f"資料庫不存在：{src}")
    dest_dir.mkdir(parents=True, exist_ok=True)

    if readonly_source:
        uri = f"file:{src.resolve().as_posix()}?mode=ro"
        source_cm = sqlite3.connect(uri, uri=True)
    else:
        source_cm = sqlite3.connect(src)

    with source_cm as source, sqlite3.connect(dest) as target:
        source.backup(target)
    return dest

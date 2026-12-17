"""Loading data. Phase 0 reads CSV only; SPEC-01 4.1 adds the other formats and options."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from surveyor.core.errors import ErrorCode, InputError

SUPPORTED = (".csv",)


def load(path: str | Path) -> pd.DataFrame:
    path = Path(path)
    if not path.exists():
        raise InputError(
            f"File not found: {path}",
            code=ErrorCode.INPUT_NOT_FOUND,
            hint="Check the path and try again.",
        )
    if path.is_dir() or path.suffix.lower() not in SUPPORTED:
        kind = "a folder" if path.is_dir() else f"{path.suffix or 'a file with no extension'!r}"
        raise InputError(
            f"Surveyor cannot read {kind}.",
            code=ErrorCode.UNSUPPORTED_FORMAT,
            hint=f"Convert the data to one of: {', '.join(SUPPORTED)}.",
            details={"supported": list(SUPPORTED)},
        )
    try:
        return pd.read_csv(path, low_memory=False)
    except (OSError, UnicodeError, ValueError) as exc:
        # ParserError and EmptyDataError are ValueErrors. Their text can quote the file, so only
        # the type is passed on.
        raise InputError(
            f"Could not parse {path.name} as CSV ({type(exc).__name__}).",
            code=ErrorCode.INPUT_UNREADABLE,
            hint="Check that the file is UTF-8 text with a header row and the same number of "
            "fields on every line.",
        ) from None

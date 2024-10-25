from __future__ import annotations

import pandas as pd
from typing import Any, Iterator, List, Optional, Tuple


class ErrorRaiser:
    def __init__(self, error: Exception):
        self._error = error

    def get_error(self) -> Exception:
        return self._error


class ResultSetRowGenerator:
    def __init__(
        self,
        column_names: List[str],
        query_results: pd.DataFrame,
        cursor_description: Optional[List[Tuple]] = None,
    ):
        self.column_names = column_names
        self.cursor_description = cursor_description
        self._query_results = query_results

    def __iter__(self) -> Iterator[Tuple[Any, Any]]:
        return self._query_results.itertuples(index=False, name=None)

from __future__ import annotations

from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple, Union

import pandas as pd
import pytest
from snowflake.connector import DatabaseError, DictCursor
from snowflake.connector.cursor import SnowflakeCursor
from snowflake.connector.errorcode import ER_CURSOR_IS_CLOSED

CURSOR_TYPE_TO_OUTPUT_MODE = {
    DictCursor: "dict",
    SnowflakeCursor: "tuple",
}

OutputType = Union[Tuple[Any, ...], Dict[str, Any]]
ResultSetCreatorType = Callable[[str], Iterator[OutputType]]


class _MockedCursor:
    def __init__(self, mock_snowflake: MockSnowflake, output_mode="tuple"):
        self._output_mode = output_mode
        self._mock_snowflake = mock_snowflake
        self._current_results_generator: Optional[Iterator[OutputType]] = None
        self._is_closed = False

    def execute(self, query: str) -> _MockedCursor:
        if self._is_closed:
            raise DatabaseError(f"{ER_CURSOR_IS_CLOSED}: Cursor is closed in execute.")

        result_set_creator = self._mock_snowflake.get(query)
        self._mock_snowflake.mark_query_as_executed(query)
        self._current_results_generator = result_set_creator(self._output_mode)
        return self

    def fetchone(self) -> OutputType:
        if self._current_results_generator is None:
            raise ValueError("No results set available! Did you forget to call `execute`?")
        return next(self._current_results_generator)

    def fetchmany(self, number_to_fetch: int) -> List[OutputType]:
        results = []
        try:
            for _ in range(number_to_fetch):
                results.append(self.fetchone())
        except StopIteration:
            pass
        return results

    def fetchall(self) -> List[OutputType]:
        results = []
        try:
            while True:
                results.append(self.fetchone())
        except StopIteration:
            pass
        return results

    def __iter__(self) -> Iterator[OutputType]:
        if self._current_results_generator is None:
            raise ValueError("No results set available! Did you forget to call `execute`?")
        return self._current_results_generator

    def close(self):
        self._is_closed = True


class MockSnowflake:
    def __init__(self):
        self._query_result_set_creators: Dict[str, ResultSetCreatorType] = {}
        self._queries_executed: List[str] = []

    def register_query(self, query: str, result_set_creator: ResultSetCreatorType) -> None:
        self._query_result_set_creators[query] = result_set_creator

    def register_query_from_csv(self, query: str, path: str) -> None:
        def result_set_creator(output_mode: str = "tuple") -> Iterator[OutputType]:
            df: pd.DataFrame = pd.read_csv(path)
            result_set_iter = df.itertuples(index=False, name=None)
            if output_mode == "dict":
                result_set_iter = (dict(zip(df.columns, tup)) for tup in result_set_iter)
            return result_set_iter

        self.register_query(query, result_set_creator=result_set_creator)

    def create_cursor(self, cursor_class=SnowflakeCursor) -> _MockedCursor:
        output_mode = CURSOR_TYPE_TO_OUTPUT_MODE[cursor_class]
        mocked_cursor = _MockedCursor(mock_snowflake=self, output_mode=output_mode)
        return mocked_cursor

    def get(self, query: str) -> ResultSetCreatorType:
        try:
            result_set_creator = self._query_result_set_creators.pop(query)
        except KeyError as exc:
            raise ValueError(
                "No mocked query can be found for the query provided!\n"
                "Use `add_query_result` to specify the queries expected. "
                "Note each 'added' query can only be executed once."
            ) from exc
        return result_set_creator

    @property
    def queries_executed(self) -> List[str]:
        return self._queries_executed

    def mark_query_as_executed(self, query: str) -> None:
        self._queries_executed.append(query)


@pytest.fixture
def snowfake(mocker) -> MockSnowflake:
    mocked_snowflake = MockSnowflake()
    mocker.patch("snowflake.connector.connection.SnowflakeConnection.connect")
    mocker.patch(
        "snowflake.connector.connection.SnowflakeConnection.cursor",
        mocked_snowflake.create_cursor,
    )
    return mocked_snowflake

from __future__ import annotations

import pandas as pd
import pytest
from snowflake.connector import DatabaseError, DictCursor
from snowflake.connector.cursor import SnowflakeCursor
from snowflake.connector.errorcode import ER_CURSOR_IS_CLOSED
from typing import Any, Callable, Dict, Generator, Iterator, List, Optional, Tuple, Union

CURSOR_TYPE_TO_OUTPUT_MODE = {
    DictCursor: "dict",
    SnowflakeCursor: "tuple",
}

OutputType = Union[Tuple[Any, ...], Dict[str, Any]]
ResultSetCreatorType = Callable[[str], Iterator[OutputType]]
ScalarType = Union[str, int, float]
QueryParamsType = Optional[
    Union[Tuple[ScalarType], List[ScalarType], Dict[str, ScalarType], ScalarType]
]


class _MockedCursor:
    def __init__(self, mock_snowflake: MockSnowflake, output_mode="tuple"):
        self._output_mode = output_mode
        self._mock_snowflake = mock_snowflake
        self._current_results_generator: Optional[Iterator[OutputType]] = None
        self._is_closed = False

    def execute(self, query: str, params: QueryParamsType = None) -> _MockedCursor:
        if self._is_closed:
            raise DatabaseError(f"{ER_CURSOR_IS_CLOSED}: Cursor is closed in execute.")

        result_set_creator = self._mock_snowflake.get(query, params)
        self._mock_snowflake.mark_query_as_executed(query, params)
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


def _empty_result_set_creator(
    output_type: str,  # pylint: disable=unused-argument
) -> Iterator[OutputType]:
    return iter([])


class MockSnowflake:
    def __init__(self):
        self._configurations = {
            "allow_non_registered_queries": False,
            "require_all_registered_queries_to_be_executed": True,
            "allow_query_to_be_executed_multiple_times": False,
        }
        self._query_result_set_creators: Dict[
            Tuple[str, QueryParamsType], ResultSetCreatorType
        ] = {}
        self._queries_executed: List[Tuple[str, QueryParamsType]] = []

    def register_query(
        self, query: str, result_set_creator: ResultSetCreatorType, params: QueryParamsType = None
    ) -> None:
        self._query_result_set_creators[(query, params)] = result_set_creator

    def register_query_from_csv(
        self, query: str, path: str, params: QueryParamsType = None, **csv_reader_params: Any
    ) -> None:
        def result_set_creator(output_mode: str = "tuple") -> Iterator[OutputType]:
            df: pd.DataFrame = pd.read_csv(path, **csv_reader_params)
            result_set_iter = df.itertuples(index=False, name=None)
            if output_mode == "dict":
                result_set_iter = (dict(zip(df.columns, tup)) for tup in result_set_iter)
            return result_set_iter

        self.register_query(query, result_set_creator=result_set_creator, params=params)

    def create_cursor(self, cursor_class=SnowflakeCursor) -> _MockedCursor:
        output_mode = CURSOR_TYPE_TO_OUTPUT_MODE[cursor_class]
        mocked_cursor = _MockedCursor(mock_snowflake=self, output_mode=output_mode)
        return mocked_cursor

    def get(self, query: str, params: QueryParamsType = None) -> ResultSetCreatorType:
        key = (query, params)
        try:
            result_set_creator = self._query_result_set_creators[key]

            if not self._configurations["allow_query_to_be_executed_multiple_times"]:
                del self._query_result_set_creators[key]
        except KeyError as exc:
            if self._configurations["allow_non_registered_queries"]:
                result_set_creator = _empty_result_set_creator
            else:
                raise ValueError(
                    "No mocked query can be found for the query provided!\n"
                    "Use `add_query_result` to specify the queries expected. "
                    "Note each 'added' query can only be executed once."
                ) from exc
        return result_set_creator

    @property
    def queries_executed(self) -> List[Tuple[str, QueryParamsType]]:
        return self._queries_executed

    def mark_query_as_executed(self, query: str, params: QueryParamsType = None) -> None:
        self._queries_executed.append((query, params))

    @property
    def allow_query_to_be_executed_multiple_times(self) -> bool:
        return self._configurations["allow_query_to_be_executed_multiple_times"]

    @allow_query_to_be_executed_multiple_times.setter
    def allow_query_to_be_executed_multiple_times(self, value: bool) -> None:
        if not isinstance(value, bool):
            raise ValueError(f"Configuration value must be a bool! (Got: {type(value)})")
        self._configurations["allow_query_to_be_executed_multiple_times"] = value

    @property
    def allow_non_registered_queries(self) -> bool:
        return self._configurations["allow_non_registered_queries"]

    @allow_non_registered_queries.setter
    def allow_non_registered_queries(self, value: bool) -> None:
        if not isinstance(value, bool):
            raise ValueError(f"Configuration value must be a bool! (Got: {type(value)})")
        self._configurations["allow_non_registered_queries"] = value

    @property
    def require_all_registered_queries_to_be_executed(self) -> bool:
        return self._configurations["require_all_registered_queries_to_be_executed"]

    @require_all_registered_queries_to_be_executed.setter
    def require_all_registered_queries_to_be_executed(self, value: bool) -> None:
        if not isinstance(value, bool):
            raise ValueError(f"Configuration value must be a bool! (Got: {type(value)})")
        self._configurations["require_all_registered_queries_to_be_executed"] = value

    def assert_all_registered_queries_have_been_executed(self):
        all_queries = set(self._query_result_set_creators.keys())
        executed_queries = set(self._queries_executed)

        unexecuted_queries = all_queries - executed_queries
        assert not unexecuted_queries


@pytest.fixture(scope="function")
def snowfake(mocker) -> Generator[MockSnowflake, None, None]:
    mocked_snowflake = MockSnowflake()
    mocker.patch("snowflake.connector.connection.SnowflakeConnection.connect")
    mocker.patch(
        "snowflake.connector.connection.SnowflakeConnection.cursor",
        mocked_snowflake.create_cursor,
    )
    yield mocked_snowflake

    if mocked_snowflake.require_all_registered_queries_to_be_executed:
        mocked_snowflake.assert_all_registered_queries_have_been_executed()

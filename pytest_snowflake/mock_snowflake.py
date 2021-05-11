from __future__ import annotations

import copy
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
NormalizedParamsType = Tuple[Union[Tuple[str, ScalarType], ScalarType], ...]


def _convert_params_to_tuple(params: QueryParamsType) -> NormalizedParamsType:
    converted: NormalizedParamsType
    if isinstance(params, dict):
        converted = tuple((key, value) for key, value in params.items())
    elif params is None:
        converted = tuple()
    elif isinstance(params, (str, int, float)):
        converted = (params,)
    else:
        converted = tuple(params)
    return converted


class _MockedCursor:
    def __init__(self, mock_snowflake: MockSnowflake, output_mode="tuple"):
        self._output_mode = output_mode
        self._mock_snowflake = mock_snowflake
        self._current_row_iterator: Optional[Iterator[OutputType]] = None
        self._current_results_set_row_generator: Optional[ResultSetRowGenerator] = None
        self._is_closed = False

    def execute(self, query: str, params: QueryParamsType = None) -> _MockedCursor:
        if self._is_closed:
            raise DatabaseError(f"{ER_CURSOR_IS_CLOSED}: Cursor is closed in execute.")

        result_set_row_generator = self._mock_snowflake.get(query, params)
        self._mock_snowflake.mark_query_as_executed(query, params)
        self._current_row_iterator = iter(result_set_row_generator)
        self._current_results_set_row_generator = result_set_row_generator
        return self

    def fetchone(self) -> OutputType:
        if self._current_row_iterator is None or self._current_results_set_row_generator is None:
            raise ValueError("No results set available! Did you forget to call `execute`?")
        row = next(self._current_row_iterator)
        if self._output_mode == "dict":
            row = dict(zip(self._current_results_set_row_generator.column_names, row))
        return row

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
        if self._current_row_iterator is None:
            raise ValueError("No results set available! Did you forget to call `execute`?")
        return self._current_row_iterator

    @property
    def description(self):
        """This is a partial description.
        Normally the description would be a list of tuples where each tuple contains:
        - name
        - type_code
        - display_size
        - internal_size
        - precision
        - scale
        - null_ok

        For now we include only the name.
        """
        description = [
            (column_name,) for column_name in self._current_results_set_row_generator.column_names
        ]
        return description

    def close(self):
        self._is_closed = True


class ResultSetRowGenerator:
    def __init__(self, column_names: List[str], data: pd.DataFrame):
        self.column_names = column_names
        self._data = data

    def __iter__(self):
        return self._data.itertuples(index=False, name=None)


def _empty_result_set_row_generator() -> ResultSetRowGenerator:
    result_set_row_generator = ResultSetRowGenerator([], pd.DataFrame())
    return result_set_row_generator


class MockSnowflake:
    def __init__(self):
        self._configurations = {
            "allow_non_registered_queries": False,
            "require_all_registered_queries_to_be_executed": True,
            "allow_query_to_be_executed_multiple_times": False,
        }
        self._query_result_set_row_generators: Dict[
            Tuple[str, NormalizedParamsType], ResultSetRowGenerator
        ] = {}
        self._queries_executed: List[Tuple[str, QueryParamsType]] = []

    def _register_query(
        self,
        query: str,
        result_set_row_generator: ResultSetRowGenerator,
        params: QueryParamsType = None,
    ) -> None:
        params_as_tuple = _convert_params_to_tuple(params)
        key = (query, params_as_tuple)
        self._query_result_set_row_generators[key] = result_set_row_generator

    def register_query_from_csv(
        self, query: str, path: str, params: QueryParamsType = None, **csv_reader_params: Any
    ) -> None:
        df = pd.read_csv(path, **csv_reader_params)
        self.register_query_from_dataframe(query, df, params)

    def register_query_from_dataframe(
        self, query: str, dataframe: pd.DataFrame, params: QueryParamsType = None
    ) -> None:
        result_set_row_generator = ResultSetRowGenerator(
            column_names=dataframe.columns.tolist(), data=dataframe
        )
        self._register_query(
            query, result_set_row_generator=result_set_row_generator, params=params
        )

    def create_cursor(self, cursor_class=SnowflakeCursor) -> _MockedCursor:
        output_mode = CURSOR_TYPE_TO_OUTPUT_MODE[cursor_class]
        mocked_cursor = _MockedCursor(mock_snowflake=self, output_mode=output_mode)
        return mocked_cursor

    def get(self, query: str, params: QueryParamsType = None) -> ResultSetRowGenerator:
        params_as_tuple = _convert_params_to_tuple(params)
        key = (query, params_as_tuple)
        try:
            result_set_row_generator = copy.deepcopy(self._query_result_set_row_generators[key])

            if not self._configurations["allow_query_to_be_executed_multiple_times"]:
                del self._query_result_set_row_generators[key]
        except KeyError as exc:
            if self._configurations["allow_non_registered_queries"]:
                result_set_row_generator = _empty_result_set_row_generator()
            else:
                raise ValueError(
                    "No mocked query can be found for the query provided!\n"
                    "Use `add_query_result` to specify the queries expected. "
                    "Note each 'added' query can only be executed once."
                ) from exc
        return result_set_row_generator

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
        all_query_keys = set(self._query_result_set_row_generators.keys())

        executed_query_keys = set()
        for query, params in self._queries_executed:
            params_as_tuple = _convert_params_to_tuple(params)
            executed_query_keys.add((query, params_as_tuple))

        unexecuted_queries = all_query_keys - executed_query_keys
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

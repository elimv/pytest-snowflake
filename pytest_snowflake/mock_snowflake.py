from __future__ import annotations

import copy
import pandas as pd
import pytest
from snowflake.connector import DatabaseError, DictCursor
from snowflake.connector.cursor import SnowflakeCursor
from snowflake.connector.errorcode import ER_CURSOR_IS_CLOSED
from typing import Any, Callable, Dict, Generator, Iterator, List, Optional, Sequence, Tuple, Union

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
        self.rowcount = 0

    def execute(self, query: str, params: QueryParamsType = None) -> _MockedCursor:
        if self._is_closed:
            raise DatabaseError(f"{ER_CURSOR_IS_CLOSED}: Cursor is closed in execute.")
        result_generator = self._mock_snowflake.get(query, params)

        if isinstance(result_generator, ErrorRaiser):
            raise result_generator.get_error()

        self._mock_snowflake.mark_query_as_executed(query, params)
        self._current_row_iterator = iter(result_generator)
        self._current_results_set_row_generator = result_generator
        return self

    def executemany(self, command: str, seqparams: Sequence[QueryParamsType]) -> _MockedCursor:
        for params in seqparams:
            self.execute(command, params=params)
        return self

    def fetchone(self) -> OutputType:
        if self._current_row_iterator is None or self._current_results_set_row_generator is None:
            # We raise a TypeError here with this message to match the behaviour of the
            # Snowflake connector object...
            raise TypeError("'NoneType' object is not an iterator")
        row = next(self._current_row_iterator)
        self.rowcount += 1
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
        return self

    def __next__(self) -> OutputType:
        return self.fetchone()

    @property
    def description(self) -> Optional[List[Tuple[Any, ...]]]:
        """Return description of the active cursor.

        If a cursor_description was provided when registering the query then use it, otherwise
        construct a partial description containing only the column name.

        Normally the description would be a list of tuples where each tuple contains:
        - name
        - type_code
        - display_size
        - internal_size
        - precision
        - scale
        - null_ok
        """
        if self._current_results_set_row_generator is None:
            return None
        if self._current_results_set_row_generator.cursor_description is None:
            description: List[Tuple[Any, ...]] = [
                (column_name,)
                for column_name in self._current_results_set_row_generator.column_names
            ]
        else:
            description = copy.deepcopy(self._current_results_set_row_generator.cursor_description)
        return description

    def close(self) -> None:
        self._is_closed = True

    def is_closed(self) -> bool:
        return self._is_closed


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


def _empty_result_set_row_generator() -> ResultSetRowGenerator:
    result_set_row_generator = ResultSetRowGenerator([], pd.DataFrame())
    return result_set_row_generator


RegisteredQueryOutputType = Union[ResultSetRowGenerator, ErrorRaiser]


class MockSnowflake:
    def __init__(self):
        self._configurations = {
            "allow_non_registered_queries": False,
            "require_all_registered_queries_to_be_executed": True,
            "allow_query_to_be_executed_multiple_times": False,
        }
        self._query_result_set_row_generators: Dict[
            Tuple[str, NormalizedParamsType], RegisteredQueryOutputType
        ] = {}
        self._queries_executed: List[Tuple[str, QueryParamsType]] = []
        self._connection_parameters: List[Tuple[Tuple[Any, ...], Dict[str, Any]]] = []

    def _register_query(
        self,
        query: str,
        result_set_row_generator: ResultSetRowGenerator,
        params: QueryParamsType = None,
    ) -> None:
        params_as_tuple = _convert_params_to_tuple(params)
        key = (query, params_as_tuple)
        self._query_result_set_row_generators[key] = result_set_row_generator

    def register_query_from_data(
        self,
        query: str,
        data: List[Dict[str, Any]],
        params: QueryParamsType = None,
        *,
        cursor_description: Optional[List[Tuple]] = None,
    ) -> None:
        df = pd.DataFrame(data)
        self.register_query_from_dataframe(query, df, params, cursor_description=cursor_description)

    def register_query_from_csv(
        self,
        query: str,
        path: str,
        params: QueryParamsType = None,
        *,
        cursor_description: Optional[List[Tuple]] = None,
        **csv_reader_params: Any,
    ) -> None:
        df = pd.read_csv(path, **csv_reader_params)
        self.register_query_from_dataframe(query, df, params, cursor_description=cursor_description)

    def register_query_from_dataframe(
        self,
        query: str,
        dataframe: pd.DataFrame,
        params: QueryParamsType = None,
        *,
        cursor_description: Optional[List[Tuple]] = None,
    ) -> None:
        result_set_row_generator = ResultSetRowGenerator(
            column_names=dataframe.columns.tolist(),
            query_results=dataframe,
            cursor_description=cursor_description,
        )
        self._register_query(
            query,
            result_set_row_generator=result_set_row_generator,
            params=params,
        )

    def create_cursor(self, cursor_class=SnowflakeCursor) -> _MockedCursor:
        output_mode = CURSOR_TYPE_TO_OUTPUT_MODE[cursor_class]
        mocked_cursor = _MockedCursor(mock_snowflake=self, output_mode=output_mode)
        return mocked_cursor

    def get(self, query: str, params: QueryParamsType = None) -> RegisteredQueryOutputType:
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
        self._validate_configuration(value)
        self._configurations["allow_query_to_be_executed_multiple_times"] = value

    @staticmethod
    def _validate_configuration(value) -> None:
        if not isinstance(value, bool):
            raise ValueError(f"Configuration value must be a bool! (Got: {type(value)})")

    @property
    def allow_non_registered_queries(self) -> bool:
        return self._configurations["allow_non_registered_queries"]

    @allow_non_registered_queries.setter
    def allow_non_registered_queries(self, value: bool) -> None:
        self._validate_configuration(value)
        self._configurations["allow_non_registered_queries"] = value

    @property
    def require_all_registered_queries_to_be_executed(self) -> bool:
        return self._configurations["require_all_registered_queries_to_be_executed"]

    @require_all_registered_queries_to_be_executed.setter
    def require_all_registered_queries_to_be_executed(self, value: bool) -> None:
        self._validate_configuration(value)
        self._configurations["require_all_registered_queries_to_be_executed"] = value

    def assert_all_registered_queries_have_been_executed(self) -> None:
        all_query_keys = set(self._query_result_set_row_generators.keys())

        executed_query_keys = set()
        for query, params in self._queries_executed:
            params_as_tuple = _convert_params_to_tuple(params)
            executed_query_keys.add((query, params_as_tuple))

        unexecuted_queries = all_query_keys - executed_query_keys
        assert not unexecuted_queries

    def _store_connection_parameters(self, *args, **kwargs) -> None:
        self._connection_parameters.append((args, kwargs))

    @property
    def connection_parameters(self) -> List[Tuple[Tuple[Any, ...], Dict[str, Any]]]:
        return copy.deepcopy(self._connection_parameters)


@pytest.fixture(scope="function")
def snowfake(mocker) -> Generator[MockSnowflake, None, None]:
    mocked_snowflake = MockSnowflake()
    mocker.patch(
        "snowflake.connector.connection.SnowflakeConnection.connect",
        side_effect=mocked_snowflake._store_connection_parameters,
    )
    mocker.patch(
        "snowflake.connector.connection.SnowflakeConnection.cursor",
        mocked_snowflake.create_cursor,
    )
    yield mocked_snowflake

    if mocked_snowflake.require_all_registered_queries_to_be_executed:
        mocked_snowflake.assert_all_registered_queries_have_been_executed()

from __future__ import annotations

from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple, Union

from pytest_snowflake.query_results import ErrorRaiser, ResultSetRowGenerator

OutputType = Union[Tuple[Any, ...], Dict[str, Any]]
ResultSetCreatorType = Callable[[str], Iterator[OutputType]]
ScalarType = Union[str, int, float]
QueryParamsType = Optional[
    Union[Tuple[ScalarType], List[ScalarType], Dict[str, ScalarType], ScalarType]
]
NormalizedParamsType = Tuple[Union[Tuple[str, ScalarType], ScalarType], ...]
RegisteredQueryOutputType = Union[ResultSetRowGenerator, ErrorRaiser]

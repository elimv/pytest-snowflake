from __future__ import annotations

import pandas as pd

from pytest_snowflake.query_results import ResultSetRowGenerator
from pytest_snowflake.types import NormalizedParamsType, QueryParamsType


def convert_params_to_tuple(params: QueryParamsType) -> NormalizedParamsType:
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


def empty_result_set_row_generator() -> ResultSetRowGenerator:
    result_set_row_generator = ResultSetRowGenerator([], pd.DataFrame())
    return result_set_row_generator

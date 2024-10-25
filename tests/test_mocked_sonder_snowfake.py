import io
import pandas as pd
import pytest
import snowflake
import textwrap
from snowflake.connector import DatabaseError, DictCursor, ProgrammingError
from snowflake.connector.cursor import SnowflakeCursor


@pytest.fixture
def query():
    return "SELECT * FROM test_table"


@pytest.fixture
def another_query():
    return "SELECT * FROM another_test_table"


@pytest.fixture
def query_with_param():
    return "SELECT * FROM TABLE(%s)"


@pytest.fixture
def sample_data():
    data = [
        {"index": 1, "name": "Alice", "age": "39"},
        {"index": 2, "name": "Bob", "age": "24"},
        {"index": 3, "name": "Charlie", "age": "7"},
        {"index": 4, "name": "Elisabeth", "age": "54"},
    ]
    return data


@pytest.fixture
def sample_csv_data(sample_data):
    csv_string = "index,name,age\n"
    for record in sample_data:
        csv_string += f"{record['index']},{record['name']},{record['age']}\n"
    return csv_string


@pytest.fixture
def sample_data_cursor_description():
    description = [
        ("INDEX", 0, None, None, 38, 0, True),
        ("NAME", 2, None, 16777216, None, None, True),
        ("AGE", 0, None, None, 38, 0, True),
    ]
    return description


@pytest.fixture
def csv_file(tmp_path, sample_csv_data):
    csv_path = tmp_path / "test-data.csv"
    csv_path.write_text(sample_csv_data)
    return str(csv_path)


@pytest.fixture
def other_sample_csv_data():
    csv_string = textwrap.dedent(
        """
        index,country,capital
        1,Canada,Ottawa
        2,France,Paris
        3,Germany,Berlin
        """
    )
    return csv_string


@pytest.fixture
def other_csv_file(tmp_path, other_sample_csv_data):
    csv_path = tmp_path / "other-test-data.csv"
    csv_path.write_text(other_sample_csv_data)
    return str(csv_path)


@pytest.fixture
def csv_data_with_comment():
    csv_string = textwrap.dedent(
        """
        # This is a comment
        index,country,capital
        1,Canada,Ottawa
        2,France,Paris
        #3,Germany,Berlin
        """
    )
    return csv_string


@pytest.fixture
def csv_file_with_comment(tmp_path, csv_data_with_comment):
    csv_path = tmp_path / "test-data-with-comment.csv"
    csv_path.write_text(csv_data_with_comment)
    return str(csv_path)


@pytest.fixture
def csv_data_with_date():
    csv_string = textwrap.dedent(
        """
        index,name,birth
        1,Simon,1990-01-07
        2,Carl,2002-04-08
        """
    )
    return csv_string


@pytest.fixture
def csv_file_with_date(tmp_path, csv_data_with_date):
    csv_path = tmp_path / "test-data-with-date.csv"
    csv_path.write_text(csv_data_with_date)
    return str(csv_path)


def test_mocked_cursor_returns_data_from_dataframe_when_queried(snowfake, query, sample_csv_data):
    buffer = io.StringIO(sample_csv_data)
    df = pd.read_csv(buffer)

    snowfake.register_query_from_dataframe(query=query, dataframe=df)

    connection = snowflake.connector.connect(user="user", password="password")
    cursor = connection.cursor()

    cursor.execute(query)
    results = cursor.fetchall()
    assert len(results) == 4


def test_mocked_cursor_returns_data_read_from_csv_file_when_queried(snowfake, query, csv_file):
    snowfake.register_query_from_csv(query=query, path=csv_file)

    connection = snowflake.connector.connect(user="user", password="password")
    cursor = connection.cursor()

    cursor.execute(query)
    results = cursor.fetchall()
    assert len(results) == 4


def test_mocked_cursor_returns_data_from_list_when_queried(snowfake, query, sample_data):
    snowfake.register_query_from_data(query=query, data=sample_data)

    connection = snowflake.connector.connect(user="user", password="password")
    cursor = connection.cursor()

    cursor.execute(query)
    results = cursor.fetchall()
    assert len(results) == 4


def test_mocked_cursor_raises_registered_exception_when_executing_query(snowfake, query):
    error_message = "Query is bad"
    error = ProgrammingError(error_message)
    snowfake.register_failing_query(query=query, error=error)

    connection = snowflake.connector.connect(user="user", password="password")
    cursor = connection.cursor()

    with pytest.raises(ProgrammingError, match=error_message):
        cursor.execute(query)


def test_mocked_cursor_returns_empty_list_when_calling_fetchall_more_than_once(
    snowfake, query, csv_file
):
    snowfake.register_query_from_csv(query=query, path=csv_file)

    connection = snowflake.connector.connect(user="user", password="password")
    cursor = connection.cursor()

    cursor.execute(query)
    _ = cursor.fetchall()
    results = cursor.fetchall()
    assert len(results) == 0


@pytest.mark.parametrize(
    "num_rows_requested,expected_num_rows_returned",
    [(1, [1, 1, 1, 1, 0]), (2, [2, 2, 0]), (3, [3, 1, 0])],
)
def test_mocked_cursor_returns_number_of_rows_requested_when_calling_fetchmany(
    snowfake, query, csv_file, num_rows_requested, expected_num_rows_returned
):
    snowfake.register_query_from_csv(query=query, path=csv_file)

    connection = snowflake.connector.connect(user="user", password="password")
    cursor = connection.cursor()

    cursor.execute(query)

    rows = cursor.fetchmany(num_rows_requested)
    num_rows_returned = [len(rows)]
    while num_rows_returned[-1] > 0:
        rows = cursor.fetchmany(num_rows_requested)
        num_rows_returned.append(len(rows))

    assert num_rows_returned == expected_num_rows_returned


def test_mocked_cursor_returns_single_tuple_when_calling_fetchone(snowfake, query, csv_file):
    snowfake.register_query_from_csv(query=query, path=csv_file)

    connection = snowflake.connector.connect(user="user", password="password")
    cursor = connection.cursor()

    cursor.execute(query)
    result = cursor.fetchone()
    assert isinstance(result, tuple)


def test_mocked_cursor_raises_error_when_no_result_set_provided_for_query(
    snowfake,  # pylint:disable=unused-argument
):
    query = "no result set"

    connection = snowflake.connector.connect(user="user", password="password")
    cursor = connection.cursor()

    with pytest.raises(
        ValueError,
        match=r"^No mocked query can be found for the query provided",
    ):
        cursor.execute(query)


def test_mocked_cursor_returns_tuple_when_using_default_cursor(snowfake, query, csv_file):
    snowfake.register_query_from_csv(query=query, path=csv_file)

    connection = snowflake.connector.connect(user="user", password="password")
    cursor = connection.cursor()

    cursor.execute(query)
    result = cursor.fetchone()
    assert isinstance(result, tuple)


def test_mocked_cursor_returns_dictionary_when_using_dict_cursor(snowfake, query, csv_file):
    snowfake.register_query_from_csv(query=query, path=csv_file)

    connection = snowflake.connector.connect(user="user", password="password")
    cursor = connection.cursor(cursor_class=DictCursor)

    cursor.execute(query)
    result = cursor.fetchone()
    assert isinstance(result, dict)


def test_mocked_cursor_can_be_iterated_over_to_get_rows(snowfake, query, csv_file):
    snowfake.register_query_from_csv(query=query, path=csv_file)

    connection = snowflake.connector.connect(user="user", password="password")
    cursor = connection.cursor()

    cursor.execute(query)
    rows = []
    for row in cursor:
        rows.append(row)

    assert len(rows) == 4


def test_mocked_cursor_cannot_be_used_after_it_is_closed(snowfake, query, csv_file):
    snowfake.require_all_registered_queries_to_be_executed = False
    snowfake.register_query_from_csv(query=query, path=csv_file)

    connection = snowflake.connector.connect(user="user", password="password")
    cursor = connection.cursor()

    cursor.close()

    with pytest.raises(DatabaseError, match="252006: Cursor is closed in execute."):
        cursor.execute(query)


def test_mocked_cursor_tracks_queries(snowfake, query, csv_file):
    snowfake.register_query_from_csv(query=query, path=csv_file)

    connection = snowflake.connector.connect(user="user", password="password")
    cursor = connection.cursor()

    cursor.execute(query)

    executed_queries = snowfake.queries_executed
    assert len(executed_queries) == 1
    assert executed_queries[0] == (query, None)


def test_mocked_cursor_execute_uses_query_params_to_differentiate_registered_queries(
    snowfake, query, query_with_param, csv_file, other_csv_file
):
    snowfake.require_all_registered_queries_to_be_executed = False

    table_name = "people"
    query_params = (table_name,)

    snowfake.register_query_from_csv(query=query_with_param, params=query_params, path=csv_file)
    snowfake.register_query_from_csv(query=query, params=("countries",), path=other_csv_file)

    connection = snowflake.connector.connect(user="user", password="password")
    cursor = connection.cursor()

    cursor.execute(query_with_param, params=query_params)

    executed_queries = snowfake.queries_executed
    assert len(executed_queries) == 1
    assert executed_queries[0] == (query_with_param, query_params)
    assert cursor.fetchone() == (1, "Alice", 39)


def test_mocked_cursor_single_query_param_can_be_passed_as_scalar(
    snowfake, query_with_param, csv_file
):
    table_name = "people"
    query_params = table_name

    snowfake.register_query_from_csv(query=query_with_param, params=query_params, path=csv_file)

    connection = snowflake.connector.connect(user="user", password="password")
    cursor = connection.cursor()

    cursor.execute(query_with_param, params=query_params)

    executed_queries = snowfake.queries_executed
    assert len(executed_queries) == 1
    assert executed_queries[0] == (query_with_param, query_params)
    assert cursor.fetchone() == (1, "Alice", 39)


def test_mocked_cursor_can_allow_non_registered_queries(snowfake):
    snowfake.allow_non_registered_queries = True

    connection = snowflake.connector.connect(user="user", password="password")
    cursor = connection.cursor()

    non_registered_query = "CREATE TABLE some_table"
    cursor.execute(non_registered_query)

    result = cursor.fetchall()
    assert result == []

    executed_queries = snowfake.queries_executed
    assert len(executed_queries) == 1
    assert executed_queries[0] == (non_registered_query, None)


def test_mocked_cursor_does_not_raise_assertion_error_if_all_have_been_executed(
    snowfake, query, another_query, csv_file, other_csv_file
):
    snowfake.register_query_from_csv(query=query, path=other_csv_file)
    snowfake.register_query_from_csv(query=another_query, path=csv_file)

    connection = snowflake.connector.connect(user="user", password="password")
    cursor = connection.cursor()

    cursor.execute(query)
    cursor.execute(another_query)

    snowfake.assert_all_registered_queries_have_been_executed()


def test_mocked_cursor_raises_assertion_error_if_not_all_have_been_executed(
    snowfake, query, another_query, csv_file, other_csv_file
):
    snowfake.require_all_registered_queries_to_be_executed = False

    snowfake.register_query_from_csv(query=query, path=other_csv_file)
    snowfake.register_query_from_csv(query=another_query, path=csv_file)

    connection = snowflake.connector.connect(user="user", password="password")
    cursor = connection.cursor()

    cursor.execute(query)

    with pytest.raises(AssertionError):
        snowfake.assert_all_registered_queries_have_been_executed()


def test_mocked_cursor_only_allows_each_query_to_be_executed_once_by_default(
    snowfake, query, csv_file
):
    snowfake.register_query_from_csv(query=query, path=csv_file)

    connection = snowflake.connector.connect(user="user", password="password")
    cursor = connection.cursor()

    cursor.execute(query)
    with pytest.raises(ValueError, match="No mocked query can be found for the query provided!"):
        cursor.execute(query)


def test_mocked_cursor_can_be_configured_to_allow_same_query_multiple_times(
    snowfake, query, csv_file
):
    snowfake.allow_query_to_be_executed_multiple_times = True

    snowfake.register_query_from_csv(query=query, path=csv_file)

    connection = snowflake.connector.connect(user="user", password="password")
    cursor = connection.cursor()

    cursor.execute(query)
    first = cursor.fetchall()

    cursor.execute(query)
    second = cursor.fetchall()

    assert first == second


def test_cvs_reading_can_be_configured_with_additional_arguments(
    snowfake, query, csv_file_with_comment
):
    snowfake.register_query_from_csv(query=query, path=csv_file_with_comment, comment="#")

    connection = snowflake.connector.connect(user="user", password="password")
    cursor = connection.cursor(cursor_class=DictCursor)

    cursor.execute(query)
    results = cursor.fetchall()
    assert len(results) == 2
    assert results[0] == {"index": 1, "country": "Canada", "capital": "Ottawa"}


@pytest.mark.parametrize(
    "params", [("north east",), {"region": "north east"}, "north east", None, 10, 10.5]
)
def test_mocked_cursor_execute_selects_query_based_on_params(snowfake, query, csv_file, params):
    snowfake.register_query_from_csv(query=query, path=csv_file, params=params)

    connection = snowflake.connector.connect(user="user", password="password")
    cursor = connection.cursor()

    cursor.execute(query, params)
    assert (query, params) in snowfake.queries_executed


def test_snowfake_properly_mocks_pandas_read_query_function(snowfake, query, csv_file):
    snowfake.register_query_from_csv(query=query, path=csv_file)

    connection = snowflake.connector.connect(user="user", password="password")

    df = pd.read_sql_query(query, connection)

    expected_dataframe = pd.read_csv(csv_file)
    pd.testing.assert_frame_equal(df, expected_dataframe)


def test_data_wth_dates_do_not_cause_pickling_errors(snowfake, query, csv_file_with_date):
    datetime_columns = ["birth"]
    snowfake.register_query_from_csv(
        query=query,
        path=csv_file_with_date,
        parse_dates=datetime_columns,
    )

    connection = snowflake.connector.connect(user="user", password="password")

    df = pd.read_sql_query(query, connection)

    expected_dataframe = pd.read_csv(csv_file_with_date, parse_dates=datetime_columns)
    pd.testing.assert_frame_equal(df, expected_dataframe)


def test_iterate_over_cursor_returns_dictionaries_when_output_mode_is_dict(
    snowfake, query, csv_file
):
    snowfake.register_query_from_csv(query=query, path=csv_file)

    connection = snowflake.connector.connect(user="user", password="password")
    cursor = connection.cursor(cursor_class=snowflake.connector.DictCursor)

    cursor.execute(query)
    for row in cursor:
        assert isinstance(row, dict)


@pytest.mark.parametrize(
    "params", [{}, {"cursor_class": SnowflakeCursor}, {"cursor_class": DictCursor}]
)
def test_mocked_cursor_is_closed_property_is_false_after_cursor_close_method_is_called(
    snowfake, params
):
    connection = snowflake.connector.connect(user="user", password="password")
    cursor = connection.cursor(**params)

    assert not cursor.is_closed()

    cursor.close()
    assert cursor.is_closed()


def test_mocked_cursor_provides_partial_description_by_default(snowfake, query, sample_csv_data):
    buffer = io.StringIO(sample_csv_data)
    df = pd.read_csv(buffer)

    snowfake.register_query_from_dataframe(query=query, dataframe=df)

    connection = snowflake.connector.connect(user="user", password="password")
    cursor = connection.cursor()

    cursor.execute(query)
    assert cursor.description == [(name,) for name in df.columns]


def test_mocked_cursor_returns_description_provided_to_register_query(
    snowfake, query, sample_csv_data, sample_data_cursor_description
):
    buffer = io.StringIO(sample_csv_data)
    df = pd.read_csv(buffer)

    snowfake.register_query_from_dataframe(
        query=query, dataframe=df, cursor_description=sample_data_cursor_description
    )

    connection = snowflake.connector.connect(user="user", password="password")
    cursor = connection.cursor()

    cursor.execute(query)
    assert cursor.description == sample_data_cursor_description


def test_cursor_description_is_none_if_no_query_executed_yet(snowfake):
    connection = snowflake.connector.connect(user="user", password="password")
    cursor = connection.cursor()
    assert cursor.description is None


@pytest.mark.parametrize(
    "configuration_name",
    [
        "allow_query_to_be_executed_multiple_times",
        "allow_non_registered_queries",
        "require_all_registered_queries_to_be_executed",
    ],
)
def test_snowflake_configurations_raise_error_if_not_set_to_boolean(snowfake, configuration_name):
    with pytest.raises(ValueError, match=r"^Configuration value must be a bool!"):
        setattr(snowfake, configuration_name, 1)


@pytest.mark.parametrize(
    "configuration_name",
    [
        "allow_query_to_be_executed_multiple_times",
        "allow_non_registered_queries",
        "require_all_registered_queries_to_be_executed",
    ],
)
def test_snowflake_configuration_values_can_be_accessed_via_properties(
    snowfake, configuration_name
):
    value = getattr(snowfake, configuration_name)
    assert isinstance(value, bool)


def test_fetching_results_before_executing_query_results_in_an_error(snowfake):
    connection = snowflake.connector.connect(user="user", password="password")
    cursor = connection.cursor()
    with pytest.raises(TypeError, match=r"^'NoneType' object is not an iterator"):
        assert cursor.fetchone()


def test_executemany_executes_query_for_each_param_provided(snowfake):
    snowfake.allow_non_registered_queries = True

    connection = snowflake.connector.connect(user="user", password="password")
    cursor = connection.cursor()

    query = "insert into table (name, age) values (?, ?)"
    sequence_of_params = [("Alice", 39), ("Bob", 24)]

    cursor.executemany(command=query, seqparams=sequence_of_params)

    assert len(snowfake.queries_executed) == len(sequence_of_params)


def test_snowfake_fixture_stores_connection_parameters(snowfake):
    snowflake.connector.connect(user="usr", password="pw")
    args, kwargs = snowfake.connection_parameters[0]

    assert len(snowfake.connection_parameters) == 1
    assert args == tuple()
    assert kwargs == {"user": "usr", "password": "pw"}


def test_snowfake_fixture_stores_connection_parameters_for_each_connection(snowfake):
    snowflake.connector.connect(user="usr", password="pw", database="db1")
    snowflake.connector.connect(user="another_usr", password="another_pw", database="db2")

    assert len(snowfake.connection_parameters) == 2
    args, kwargs = snowfake.connection_parameters[0]
    assert args == ()
    assert kwargs == {"user": "usr", "password": "pw", "database": "db1"}

    args, kwargs = snowfake.connection_parameters[1]
    assert args == ()
    assert kwargs == {"user": "another_usr", "password": "another_pw", "database": "db2"}


def test_snowflake_fixture_connection_parameters_is_empty_if_no_connection_has_been_made(snowfake):
    assert snowfake.connection_parameters == []

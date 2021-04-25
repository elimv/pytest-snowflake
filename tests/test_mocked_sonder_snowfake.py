import textwrap

import pytest
import snowflake


@pytest.fixture
def query():
    return "xyz"


@pytest.fixture
def sample_csv_data():
    csv_string = textwrap.dedent(
        """
        index,name,age
        1,Alice,39
        2,Bob,24
        3,Charlie,7
        5,Elisabeth,54
        """
    )
    return csv_string


@pytest.fixture
def csv_file(tmp_path, sample_csv_data):
    csv_path = tmp_path / "test-data.csv"
    csv_path.write_text(sample_csv_data)
    return str(csv_path)


def test_mocked_cursor_returns_data_read_from_csv_file_when_queried(snowfake, query, csv_file):
    snowfake.register_query_from_csv(query=query, path=csv_file)

    connection = snowflake.connector.connect(user="user", password="password")
    cursor = connection.cursor()

    cursor.execute(query)
    results = cursor.fetchall()
    assert len(results) == 4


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

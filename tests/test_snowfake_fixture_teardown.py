import pytest
import textwrap


@pytest.fixture
def conftest(testdir):
    # create a temporary conftest.py file
    contents = textwrap.dedent(
        """
        import pytest


        @pytest.fixture
        def csv_data():
            csv_lines = [
                "index,name,age",
                "1,Alice,39",
                "2,Bob,24",
                "3,Charlie,7",
                "5,Elisabeth,54",
            ]
            return "\\n".join(csv_lines)


        @pytest.fixture
        def csv_file(csv_data, tmp_path):
            csv_path = tmp_path / "test-data.csv"
            csv_path.write_text(csv_data)
            return str(csv_path)
        """
    )
    testdir.makeconftest(contents)


@pytest.mark.usefixtures("conftest")
def test_mocked_cursor_requires_all_registered_queries_to_be_executed_by_default(testdir):
    # Make a temporary pytest file to check the snowfake fixture's teardown
    testdir.makepyfile(
        """
        import snowflake


        def test_snowfake_teardown_fails_if_not_all_registered_queries_are_executed(
            snowfake, csv_file
        ):
            query = "SELECT * FROM table_name"
            another_query = "SELECT * FROM another_table"

            snowfake.register_query_from_csv(query=query, path=csv_file)
            snowfake.register_query_from_csv(query=another_query, path=csv_file)

            connection = snowflake.connector.connect(user="user", password="password")
            cursor = connection.cursor()

            cursor.execute(query)
        """
    )

    # Run all tests
    result = testdir.runpytest()

    result.assert_outcomes(errors=1, passed=1)


@pytest.mark.usefixtures("conftest")
def test_mocked_cursor_succeeds_when_all_registered_queries_have_been_executed(testdir):
    # Make a temporary pytest file to check the snowfake fixture's teardown
    testdir.makepyfile(
        """
        import snowflake


        def test_snowfake_teardown_passes_if_all_registered_queries_are_executed(
            snowfake, csv_file
        ):
            query = "SELECT * FROM table_name"
            another_query = "SELECT * FROM another_table"

            snowfake.register_query_from_csv(query=query, path=csv_file)
            snowfake.register_query_from_csv(query=another_query, path=csv_file)

            connection = snowflake.connector.connect(user="user", password="password")
            cursor = connection.cursor()

            cursor.execute(query)
            cursor.execute(another_query)
        """
    )

    # Run all tests
    result = testdir.runpytest()

    result.assert_outcomes(passed=1)


@pytest.mark.usefixtures("conftest")
def test_mocked_cursor_can_be_configured_to_allow_registered_queries_to_be_not_executed(testdir):
    # Make a temporary pytest file to check the snowfake fixture's teardown
    testdir.makepyfile(
        """
        import snowflake


        def test_snowfake_teardown_passes_if_configured_to_allow_unexecuted_registered_queries(
            snowfake, csv_file
        ):
            snowfake.require_all_registered_queries_to_be_executed = False

            query = "SELECT * FROM table_name"
            another_query = "SELECT * FROM another_table"

            snowfake.register_query_from_csv(query=query, path=csv_file)
            snowfake.register_query_from_csv(query=another_query, path=csv_file)

            connection = snowflake.connector.connect(user="user", password="password")
            cursor = connection.cursor()

            cursor.execute(query)
        """
    )

    # Run all tests
    result = testdir.runpytest()

    result.assert_outcomes(passed=1)


@pytest.mark.usefixtures("conftest")
def test_registered_queries_are_not_coupled_between_tests(testdir):
    # Make a temporary pytest file to check the snowfake fixture's teardown
    testdir.makepyfile(
        """
        import pytest
        import snowflake


        @pytest.fixture
        def query():
            return "SELECT * FROM table_name"


        def test_snowfake(snowfake, query, csv_file):
            # Ensure the query will be kept in the snowfake object
            snowfake.require_all_registered_queries_to_be_executed = False

            snowfake.register_query_from_csv(query=query, path=csv_file)

            connection = snowflake.connector.connect(user="user", password="password")
            cursor = connection.cursor()

            cursor.execute(query)


        def test_snowfake_again(snowfake, query):
            connection = snowflake.connector.connect(user="user", password="password")
            cursor = connection.cursor()

            cursor.execute(query)
        """
    )

    # Run all tests
    result = testdir.runpytest()

    result.assert_outcomes(passed=1, failed=1)


@pytest.mark.usefixtures("conftest")
def test_registered_queries_are_not_coupled_between_tests_when_using_shared_fixture(testdir):
    # Make a temporary pytest file to check the snowfake fixture's teardown
    testdir.makepyfile(
        """
        import pytest
        import snowflake


        @pytest.fixture
        def query():
            return "SELECT * FROM table_name"


        @pytest.fixture
        def prepared_snowfake(snowfake):
            # Ensure the query will be kept in the snowfake object
            snowfake.require_all_registered_queries_to_be_executed = False
            return snowfake


        def test_snowfake(prepared_snowfake, query, csv_file):
            prepared_snowfake.register_query_from_csv(query=query, path=csv_file)

            connection = snowflake.connector.connect(user="user", password="password")
            cursor = connection.cursor()

            cursor.execute(query)


        def test_snowfake_again(prepared_snowfake, query):
            connection = snowflake.connector.connect(user="user", password="password")
            cursor = connection.cursor()

            cursor.execute(query)
        """
    )

    # Run all tests
    result = testdir.runpytest()

    result.assert_outcomes(passed=1, failed=1)


def test_snowfake_fixture_must_have_function_scope(testdir):
    # Make a temporary pytest file to check the snowfake fixture's teardown
    testdir.makepyfile(
        """
        import pytest


        @pytest.fixture(scope="module")
        def prepared_snowfake(snowfake):
            # Ensure the query will be kept in the snowfake object
            snowfake.require_all_registered_queries_to_be_executed = False
            return snowfake


        def test_snowfake(prepared_snowfake):
            assert True
        """
    )

    # Run all tests
    result = testdir.runpytest()
    result.ret = pytest.ExitCode.TESTS_FAILED

    # Require the error is due to fixture scope mismatch
    result.stdout.re_match_lines(
        [
            ".*ScopeMismatch: You tried to access the 'function' scoped fixture "
            "'snowfake' with a 'module' scoped request object.*"
        ]
    )


@pytest.mark.usefixtures("conftest")
def test_configurations_are_not_coupled_between_tests(testdir):
    # Make a temporary pytest file to check the snowfake fixture's teardown
    testdir.makepyfile(
        """
        import pytest
        import snowflake


        @pytest.fixture
        def query():
            return "SELECT * FROM table_name"

        @pytest.fixture
        def prepared_snowfake(snowfake, query, csv_file):
            snowfake.register_query_from_csv(query=query, path=csv_file)
            return snowfake

        def test_snowfake(prepared_snowfake, query):
            prepared_snowfake.allow_query_to_be_executed_multiple_times = True

            connection = snowflake.connector.connect(user="user", password="password")
            cursor = connection.cursor()

            cursor.execute(query)
            cursor.execute(query)


        def test_snowfake_again(prepared_snowfake, query):
            connection = snowflake.connector.connect(user="user", password="password")
            cursor = connection.cursor()

            cursor.execute(query)
            cursor.execute(query)
        """
    )
    result = testdir.runpytest()
    result.assert_outcomes(passed=1, failed=1)

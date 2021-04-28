def test_mocked_cursor_requires_all_registered_queries_to_be_executed_by_default(testdir):
    # Make a temporary pytest file to check the snowfake fixture's teardown
    testdir.makepyfile(
        """
        import snowflake

        
        def test_snowfake_teardown_fails_if_not_all_registered_queries_are_executed(snowfake):
            query = "SELECT * FROM table_name"
            another_query = "SELECT * FROM another_table"
            
            snowfake.register_query(query=query, result_set_creator=lambda mode: iter([1]))
            snowfake.register_query(query=another_query, result_set_creator=lambda mode: iter([1]))
            
            connection = snowflake.connector.connect(user="user", password="password")
            cursor = connection.cursor()
        
            cursor.execute(query)
        """
    )

    # Run all tests
    result = testdir.runpytest()

    result.assert_outcomes(errors=1, passed=1)


def test_mocked_cursor_succeeds_when_all_registered_queries_have_been_executed(testdir):
    # Make a temporary pytest file to check the snowfake fixture's teardown
    testdir.makepyfile(
        """
        import snowflake


        def test_snowfake_teardown_passes_if_all_registered_queries_are_executed(snowfake):
            query = "SELECT * FROM table_name"
            another_query = "SELECT * FROM another_table"

            snowfake.register_query(query=query, result_set_creator=lambda mode: iter([1]))
            snowfake.register_query(query=another_query, result_set_creator=lambda mode: iter([1]))

            connection = snowflake.connector.connect(user="user", password="password")
            cursor = connection.cursor()

            cursor.execute(query)
            cursor.execute(another_query)
        """
    )

    # Run all tests
    result = testdir.runpytest()

    result.assert_outcomes(passed=1)


def test_mocked_cursor_can_be_configured_to_allow_registered_queries_to_be_not_executed(testdir):
    # Make a temporary pytest file to check the snowfake fixture's teardown
    testdir.makepyfile(
        """
        import snowflake


        def test_snowfake_teardown_passes_if_configured_to_allow_unexecuted_registered_queries(
            snowfake
        ):
            snowfake.require_all_registered_queries_to_be_executed = False
            
            query = "SELECT * FROM table_name"
            another_query = "SELECT * FROM another_table"

            snowfake.register_query(query=query, result_set_creator=lambda mode: iter([1]))
            snowfake.register_query(query=another_query, result_set_creator=lambda mode: iter([1]))

            connection = snowflake.connector.connect(user="user", password="password")
            cursor = connection.cursor()

            cursor.execute(query)
        """
    )

    # Run all tests
    result = testdir.runpytest()

    result.assert_outcomes(passed=1)

# pytest-snowflake
The `pytest-snowflake` package defines a pytest plugin to mock connections to the Snowflake
data warehouse as well as provides pre-defined mocked responses to specific queries
that can be used to verify the code under test.

## Installation
The `pytest-snowflake` plugin will be made availaable to `pytest` in other repositories 
when the package is installed.

Downloading the package requires providing credentials to the private PyPI repository.

When using `poetry` for dependency management, you will need to set two environment 
variables for this to work:
```bash
POETRY_HTTP_BASIC_SONDER_USERNAME=<username>
POETRY_HTTP_BASIC_SONDER_PASSWORD=<password>
```
The values for these variables are stored in LastPass. Look for "Nexus PyPI Repository"
in the "Data Engineering" folder. 

You can find instructions to access to LastPass here:
https://sonder.help/en/Engineering/DEng/GettingStarted/Accounts

Add the following to the `pyproject.toml` file:

```toml
[[tool.poetry.source]]
name = "sonder"
url = "https://nexus.infra.sndr.to/repository/sonder-python/simple"
```

Notice the name of the source repository, "sonder", must be the same as is included in the names of
environment variables that need to be set (see above).

The `pytest-snowflake` plugin can then be installed with:
```bash
poetry add --dev pytest-snowflake
```
Note: This will install the plugin as a development-only dependency.

## Using pytest-snowflake
The `pytest-snowflake` plugin defines a `pytest` fixture called `snowfake` (note that
there is no "L"). The `snowfake` fixture will prevent connections from being made to
Snowflake. Further `snowfake` allows the developer to register queries that will be
executed by the code under test. The fixture will return pre-defined data when the 
query is executed:

```python
def test_mocked_snowflake_query(snowfake):
    snowfake.register_query_from_csv(
        query="SELECT * FROM cities", 
        path=path_to_csv_file_of_city_data
    )

    # Run code to be tested 
    # (normally the following lines would be imported from another file)
    
    # Connection to Snowflake is attempted and mocked
    connection = snowflake.connector.connect(user="user", password="password")
    
    # The fixture will return a `MockedCursor` object
    cursor = connection.cursor()
    cursor.execute("SELECT * FROM cities")
    
    # The MockedCursor object will return data from the CSV file
    rows = cursor.fetchall()
    
    # Make assertions about behaviour of tested code given data from CSV file
    assert len(rows) == expected_number_or_rows
    assert (expected_query, expected_query_params) in snowfake.queries_executed
    # other relevant assertions
```

### Configurations
The behaviour of the `snowfake` fixture can be configured with specific properties:

---

**Configuration:** `allow_query_to_be_executed_multiple_times`

By default, each registered query can be executed only once. If the query is executed additonal
times the fixture will raise an exception.

By setting `snowflake.allow_query_to_be_executed_multiple_times = True` the `snowfake` fixture
will not raise an exception. 

What data are returned when the query ie executed multiple times depends on how the
query is registered:
* Using `snowfake.register_query_from_csv` will cause the same data to be returned 
  each time the query is executed
* The method `snowfake.register_query` can be used to specify a callable that generates
  the data to return. The callable should accept a single parameter that defines how the
  data should be formatted (tuple or dict), and the callable should return an iterator of
  objects (of the specified type)
  
---

**Configuration:** `allow_non_registered_queries

By default, the `snowfake` fixture will raise an error if an unregistered query is executed
by the code being tested.

By setting `snowfake.allow_non_registered_queries` non-reigstered queries will be tolerated,
however there will be no rows returned when trying to retrieve query results (e.g. by calling
the `fetchone()`,`fetchall()` methods).

This setting is useful when the code under test executes insertions, creates database objects, etc.

You can verify that a specific query is executed, whether registered or not, by checking
it is contained in the `snowfake.queries_executed` property. This property returns a list
of tuples, one for each executed query. The tuples consiste of 2 elements: the query string
and the query parameters provided to execute (or None, if none were provided).

---

**Configuration:** `require_all_registered_queries_to_be_executed`

By default, the tear-down of the `snowfake` fixture verfies that all registered queries were
executed.

By setting `snowfake.require_all_registered_queries_to_be_executed = False` this check will be
skipped, accepting the case where the code being tested didn't execute all registered queries.

Again, you can verify what queries are executed by asserting on the contents of 
the `snowfake.queries_executed` property.

Also, you can explicitly assert that all registered queries have been executed by
using the `snowfake.assert_all_registered_queries_have_been_executed()` method.


## Development
A new version of the `pytest-snowflake` package is built and published automatically by CircleCI
when a new git tag is pushed to github. The tag must have the format `<major>.<minor>.<patch>`.
This tag format is specified in tag filters of workflows section of the `.circleci/config.yml` file.

To create a push a tag:
```bash
git tag 0.1.0
git push origin 0.1.0
```

To delete a tag locally and on github:
_This may be helpful if CircleCI was unable to build and publish the package - don't do this if the
package was already published!_
```bash
git tag --delete 0.1.0
git push --delete origin 0.1.0
```

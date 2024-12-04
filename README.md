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

## Using the `pytest-snowflake` plugin
The `pytest-snowflake` plugin defines a `pytest` fixture called `snowfake` (note that
there is no "L"). The `snowfake` fixture will prevent connections from being made to
Snowflake. In addition, `snowfake` allows the developer to register queries that will be
executed by the code under test. The fixture will return pre-defined data when the 
query is executed.

### Features
* Prevent tests from connecting to Snowflake
* Provide "canned" responses to specific queries
* Check what queries were executed and with what params
* Fail if any unexpected queries, or queries with unexpected params, are executed (configurable)
* After the test runs ensure that all registered queries were executed (configurable)

### Basic usage
1. Include the `snowfake` fixture as an argument to your `pytest`
2. Configure the `snowfake` fixture (if necessary - see below)
3. Register queries along with the data to be returned
4. Run the code you wish to test
5. `assert` that your code did what was expected
6. `assert` that the expected queries were executed

### Documentation
#### Registering Queries
There are 2 `snowfake` methods to register queries:
* `snowfake.register_query_from_csv` - provide the SQL query, query params, and path to a CSV file
  * Additional parameters are passed on to `pands.read_csv` to control how the CSV file is parsed
* `snowfake.register_query_from_dataframe` - provide the SQL query, query params, and the dataframe
  * This case is helpful when you want to combine data from multiple CSV files, modify the data in a CSV,
  read data from another file format, generate data programmatically, etc.

#### Inspection and Assertion
In addition to your usual test assertions to verify the code being tested produced the expected
results, etc, you can make assertions about what queries were executed (along with their query 
params) by accessing the `snowfake.queries_executed`property. 

Also, if you want to confirm that all registered queries were executed with the expected params 
you can use the `snowfake.assert_all_registered_queries_have_been_executed` method.

#### Default Behaviour
The default behaviour of the `snowfake` fixture is:
* Allow each registered query/param combination to be executed only once
* Require all registered query/param combinations be executed
* Raise an error if any non-expected query/param combination is executed

All of these behaviours can be turned off/on by setting properties of the `snowfake`
fixture (see details below).

### Example
In `do_stuff.py`:
```python
import snowflake
from snowflake.connector.cursor import DictCursor

def do_one_thing():
    connection = snowflake.connector.connect(user="user", password="password")
    cursor = connection.cursor(cursor_class=DictCursor)
    
    cursor.execute("SELECT name, country FROM cities")
    
    rows = cursor.fetchall()

    output = []
    for row in rows:
        if len(row["name"]) > 5:
            output.append(row["name"])

    return output
```

In `test_do_stuff.py`:
```python
from textwrap import dedent

from do_stuff import do_one_thing


def test_do_one_thing(snowfake, tmp_path):
    csv_file = tmp_path / "cities.csv"
    csv_file.write_text(dedent("""
    name,country
    nyc,usa
    montreal,canada
    toronto,canada
    rome,italy
    """))
    snowfake.register_query_from_csv(query="SELECT name FROM cities", path=str(csv_file))
    output = do_one_thing()
    assert output == ["montreal", "toronto"]


def test_do_one_thing_with_data_that_will_be_completely_filtered_out(snowfake, tmp_path):
    csv_file = tmp_path / "cities.csv"
    csv_file.write_text(dedent("""
    name,country
    nyc,usa
    rome,italy
    """))
    snowfake.register_query_from_csv(query="SELECT name FROM cities", path=str(csv_file))
    output = do_one_thing()
    assert output == []
```

Refactoring `do_stuff.py` to use a helper library to connect to Snowflake and manage the cursor:
```python
from dengbase.sonder_snowflake import SonderSnowflake


def do_one_thing():
    sonder_snowflake = SonderSnowflake()
    rows = sonder_snowflake.ret_query("SELECT name FROM cities")

    output = []
    for row in rows:
        if len(row["name"]) > 5:
            output.append(row["name"])

    return output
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
A new version of the `pytest-snowflake` package is built and published automatically by CircleCI.
### Publishing the package
#### Beta versions
Beta versions of the packages are only build when a new git tag is pushed to github.
The tag must have the format `<major>.<minor>.<patch>b<number>`.
This tag format is specified in tag filters of workflows section of the `.circleci/config.yml` file.

To create a push a tag:
```bash
git tag 0.1.0b0
git push origin 0.1.0b0
```

To delete a tag locally and on github:
_This may be helpful if CircleCI was unable to build and publish the package - don't do this if the
package was already published!_
```bash
git tag --delete 0.1.0b0
git push --delete origin 0.1.0b0
```

#### Regular releases
Regular releases of the package are built when a new version is pushed to the `main` branch. This
is controlled by the version number in the `pyproject.toml` file and managed with the `bubble-wrap`
package.

Upon merge into `main`, if the version number in `pyproject.toml` is already published in the
private PyPI, nothing will be done. However, if the version number has been updated then a new
version of the package will be published.

Note that version numbers must follow semver and cannot skip versions (for example, publishing
version 2.0.0 _must_ require a 1.x.x series version to have already been published - you cannot
go from 0.9.9 to 2.0.0).

## Dependency Management
This project uses `Dependabot` to manage dependencies and keep them up-to-date. 
`Dependabot` is configured to check for updates daily and will first try to resolve dependencies
using the public `PyPI` registry then it will check the private `AWS CodeArtifact` registry.

To access the private registry, Dependabot authenticates using a token stored in the `CODE_ARTIFACT_TOKEN` GitHub secret.
This token is automatically refreshed, ensuring uninterrupted access to the private registry. [Here is the repo for dependabot-secret-updater](https://github.com/Flatbook/dependabot-secret-updater)

The `Dependabot` configuration is defined in the `.github/dependabot.yml` file. 

For more details about `Dependabot`, check the [official documentation](https://docs.github.com/en/code-security/dependabot/dependabot-version-updates/configuration-options-for-the-dependabot.yml-file#assignees).

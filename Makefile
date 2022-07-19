init: export POETRY_HTTP_BASIC_SONDER_USERNAME=${ARTIFACTORY_EMAIL}
init: export POETRY_HTTP_BASIC_SONDER_PASSWORD=${ARTIFACTORY_API_KEY}
init:
	poetry install
	pre-commit install
	pre-commit install -c .pre-push-config.yaml -t pre-push

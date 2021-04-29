init:
	poetry install
	pre-commit install
	pre-commit install -c .pre-push-config.yaml -t pre-push

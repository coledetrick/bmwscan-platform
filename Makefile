.PHONY: setup run test

setup:
	./scripts/setup-dev.sh

run:
	./scripts/run-dev.sh

test:
	PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v

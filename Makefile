.PHONY: setup run test check

setup:
	./scripts/setup-dev.sh

run:
	./scripts/run-dev.sh

test:
	PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v

check:
	.venv/bin/python -m compileall -q src
	$(MAKE) test

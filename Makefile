PYTHON ?= python3
VENV := .venv
BIN := $(VENV)/bin

.PHONY: setup run test eval deepeval integrations docker clean
setup:
	$(PYTHON) -m venv $(VENV)
	$(BIN)/python -m pip install -U pip
	$(BIN)/python -m pip install -e '.[test]'

run:
	bash scripts/dev.sh

test:
	$(BIN)/python -m pytest

eval:
	$(BIN)/python -m fintech_agent.evaluation

deepeval:
	$(BIN)/python -m fintech_agent.deepeval_runner

integrations:
	$(BIN)/python -m pip install -e '.[all,test]'

docker:
	docker compose up --build

clean:
	rm -rf .venv .pytest_cache

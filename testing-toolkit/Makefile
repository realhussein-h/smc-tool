PY ?= python3
VENV := .venv
BIN := $(VENV)/bin

.PHONY: install test demo clean lint help

help:
	@echo "Targets:"
	@echo "  make install   - create venv and install all toolkit packages"
	@echo "  make test      - run all pytest suites (proxy_replay + reference_backend + decimal_fuzzer)"
	@echo "  make demo      - boot reference backend on :8000, then run decimal_fuzzer + proxy_replay against it"
	@echo "  make clean     - remove venv and caches"

$(VENV)/pyvenv.cfg:
	$(PY) -m venv $(VENV)
	$(BIN)/pip install --upgrade pip wheel

install: $(VENV)/pyvenv.cfg
	$(BIN)/pip install -e ".[dev]"

test: install
	$(BIN)/pytest -v

demo: install
	@echo "Starting reference backend on :8000..."
	@$(BIN)/uvicorn reference_backend.app.main:app --host 127.0.0.1 --port 8000 & echo $$! > .demo.pid; sleep 2; \
	echo "--- Decimal fuzzer demo ---"; \
	$(BIN)/python -m decimal_fuzzer --target http://127.0.0.1:8000/wallet/deposit --field amount --account demo || true; \
	echo "--- Proxy replay demo ---"; \
	$(BIN)/python -m proxy_replay --capture proxy_replay/tests/fixtures/sample_capture.json --base http://127.0.0.1:8000 --concurrency 50 --mutators idempotency,decimal,idor || true; \
	kill $$(cat .demo.pid); rm -f .demo.pid

clean:
	rm -rf $(VENV) .pytest_cache **/__pycache__ **/*.egg-info .demo.pid demo.db

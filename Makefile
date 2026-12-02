# the first Python 3.11+ found (macOS ships 3.9 as python3)
PY ?= $(shell for p in python3.13 python3.12 python3.11 python3; do command -v $$p >/dev/null 2>&1 && $$p -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null && echo $$p && break; done)
VENV = .venv
BIN = $(VENV)/bin

.PHONY: setup lint test eval data-check site serve clean

setup:            ## create .venv and install the package with test tools (no keys needed)
	@test -n "$(PY)" || { echo "Python 3.11 or newer is needed (python3 --version)"; exit 1; }
	$(PY) -m venv $(VENV)
	$(BIN)/pip install -q --upgrade pip
	$(BIN)/pip install -q -c constraints.txt -e ".[dev]"   # exact versions from constraints.txt

lint:             ## ruff: pycodestyle, pyflakes, import order, bugbear
	$(BIN)/ruff check src tests

test:             ## offline unit tests
	$(BIN)/pytest -q

data-check:       ## the committed synthetic data is exactly what the seed produces
	$(BIN)/ahr generate --check

eval:             ## replay the saved model outputs and the held-out test; check they match and pass the bar
	$(BIN)/ahr tag --brain replay --replay-from tags-haiku-5-5 --run tags-replay-check
	$(BIN)/ahr test --tags tags-replay-check --name replay-check --model final --check-against final \
		--compare-tags keywords tags-sonnet-5-5 none --min-recall-30d 0.6 --min-lift 4
	$(BIN)/ahr briefs --set reference --brain replay --replay-from briefs-reference
	$(BIN)/ahr briefs --set today --brain replay --replay-from briefs-today
	$(BIN)/ahr qbr --brain replay --replay-from qbr

site:             ## rebuild the static demo data from saved results
	$(BIN)/ahr build-site

serve: site       ## open the demo at http://localhost:8000
	cd site && $(PY) -m http.server 8000

clean:
	rm -rf results/runs/replay-check results/evals/replay-check*.json results/evals/test-replay-check.json \
		results/tags/tags-replay-check.json work

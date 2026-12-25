PY ?= python3

.PHONY: install install-postgres install-browser lint test test-unit test-integration test-e2e test-web privacy ci serve-fixtures validate-map next hooks

install:
	$(PY) -m pip install -e ".[dev]"

# With the Postgres driver, for the Postgres migration test (CI's integration job).
install-postgres:
	$(PY) -m pip install -e ".[dev,postgres]"

# Playwright and its Chromium, for the browser test only. The app itself uses no npm package.
install-browser:
	cd tests/e2e/browser && npm ci --ignore-scripts && npx playwright install --with-deps chromium

lint:
	$(PY) -m ruff check .

test:
	$(PY) -m pytest -q

# Fast, no servers or subprocesses. Runs on every PR.
test-unit:
	$(PY) -m pytest -q -m "not integration and not e2e"

# Real local components together: fixture site, sqlite, the CLI as a subprocess.
test-integration:
	$(PY) -m pytest -q -m integration

# Whole workflows from the outside. The browser test needs `make install-browser`, or it is skipped.
test-e2e:
	$(PY) -m pytest -q -m e2e

# The web app's own tests, on a fake page. Needs Node 22 or later, and installs nothing.
test-web:
	npm test --prefix web

privacy:
	$(PY) -m pytest -q -m privacy

# One command, same on a clean clone, locally and in CI.
ci: lint test-unit test-integration test-e2e test-web privacy validate-map

serve-fixtures:
	$(PY) fixtures/serve.py

validate-map:
	$(PY) tools/issue_map.py validate

next:
	$(PY) tools/issue_map.py next

hooks:
	git config core.hooksPath tools/hooks
	@echo "commit-msg hook installed: commits get the project owner as co-author"

# Shortcuts for common repo tasks. `make` lists targets.
PY := db/.venv/bin/python
PORT ?= 1600

.PHONY: help dashboard dashboard-prod

help: ## List targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-16s %s\n", $$1, $$2}'

dashboard: ## Run dashboard dev server (PORT=1600, hot reload)
	$(PY) -m training dashboard --port $(PORT)

dashboard-prod: ## Build dashboard and run node server
	$(PY) -m training dashboard --build --port $(PORT)

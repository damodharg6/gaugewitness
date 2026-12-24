# Optional: keep tools and caches on an external disk. Write the path of a settings file in local.mk
# (Git ignores it), for example:  STORAGE_ENV := /Volumes/MyDisk/gaugewitness-env.sh
-include local.mk
ifneq ($(and $(STORAGE_ENV),$(if $(STORAGE_LOADED),,first)),)

# First run: load the settings, then run make again with them. If the disk is missing, stop here.
ifeq ($(wildcard $(STORAGE_ENV)),)
$(error The external disk is not connected: $(STORAGE_ENV) is missing. Connect it and try again)
endif
GOALS := $(or $(MAKECMDGOALS),help)
.PHONY: $(GOALS)
$(GOALS):
	@. "$(STORAGE_ENV)" && $(MAKE) --no-print-directory STORAGE_LOADED=yes $@

else

# Works with both the "docker compose" plugin and the separate "docker-compose" command.
export COMPOSE := $(shell docker compose version >/dev/null 2>&1 && echo "docker compose" || echo "docker-compose")
ML := uv run -q --all-packages --all-extras python -m gaugewitness_ml
READER ?= vit-tiny

.PHONY: help setup up watch install-camera down reset logs e2e check test test-python test-web web data dials advice train export experiments site results
help: ## Show the commands
	@grep -hE '^[a-z0-9-]+:.*##' $(MAKEFILE_LIST) | sed -E 's/:.*## /\t/' | expand -t 14

setup: ## Create .env with random passwords
	@python3 backend/scripts/make_env.py

up: setup web ## Start the plant and the witness: http://127.0.0.1:8030
	$(COMPOSE) up --build --detach --wait
	@echo "Control room:    http://127.0.0.1:8030/live.html"
	@echo "Simulated plant: http://127.0.0.1:8031/docs (attack it there)"

watch: setup ## Start Prometheus too: http://127.0.0.1:8032
	$(COMPOSE) --profile watch up --detach --wait

down: ## Stop everything and keep the data
	$(COMPOSE) --profile watch down

reset: ## Stop everything and DELETE its data (the log of the simulated plant)
	$(COMPOSE) --profile watch down --volumes

logs: ## Follow the logs
	$(COMPOSE) logs --follow

install-camera: ## Compare the camera with the screen for five minutes and write backend/deploy/site.json
	$(COMPOSE) run --rm --no-deps install > backend/deploy/site.new && mv backend/deploy/site.new backend/deploy/site.json

e2e: ## Attack the running plant and check the alarm, the report and the log
	python3 backend/scripts/e2e.py

check: ## Style and types
	uv run -q --all-packages --all-extras ruff check .
	uv run -q --all-packages --all-extras ruff format --check .
	uv run -q --all-packages --all-extras mypy

test: test-python test-web ## All tests

test-python:
	uv run -q --all-packages --all-extras pytest -q

test-web:
	cd frontend && npm run check && npm test

web: ## Build the website
	cd frontend && npm ci --no-fund --no-audit && npm run build

data: ## Download the recordings and photos (about 1.5 GB)
	$(ML).get_data

dials: ## Draw the training pictures
	$(ML).make_dials

advice: ## Cut the official advice into passages and describe them with numbers
	$(ML).make_advice
	$(ML).score_advice

train: ## Train both networks (about 2 hours on a laptop with a GPU)
	$(ML).train_reader $(READER)
	$(ML).train_plant

export: ## Write the networks for the services and the browser
	$(ML).export --reader $(READER) --plant

experiments: ## Measure everything again
	$(ML).score $(READER)
	$(ML).score_plant
	$(ML).attack_runs $(READER)

results: ## Write the measured numbers into the README, the website and the paper
	$(ML).make_results
	python3 docs/paper/fill_in.py

site: ## Write the website's recording, camera views and test values
	$(ML).make_story
	$(ML).make_web

endif

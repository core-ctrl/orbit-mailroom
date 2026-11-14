# ==============================================================================
# Open Support Desk - Makefile
# ==============================================================================

.PHONY: setup test test-cov lint format run clean docker-up docker-down help

PYTHON := python
PIP := pip
VENV := venv
SRC := src
TESTS := tests

# Default target
help: ## Show this help message
	@echo "Available targets:"
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-15s\033[0m %s\n", $$1, $$2}'

setup: ## Create virtual environment and install dependencies
	$(PYTHON) -m venv $(VENV)
	$(VENV)/Scripts/pip install --upgrade pip
	$(VENV)/Scripts/pip install -r requirements.txt
	@mkdir -p data/chroma_db logs reports
	@echo "Setup complete. Activate venv with: source $(VENV)/Scripts/activate"

test: ## Run all tests
	$(VENV)/Scripts/pytest $(TESTS) -v

test-cov: ## Run tests with coverage report
	$(VENV)/Scripts/pytest $(TESTS) --cov=$(SRC) --cov-report=html --cov-report=term-missing

lint: ## Run pylint on source code
	$(VENV)/Scripts/pylint $(SRC) --rcfile=.pylintrc --fail-under=8.0

format: ## Format code with black
	$(VENV)/Scripts/black $(SRC) $(TESTS) --line-length 99

run: ## Run the application
	$(VENV)/Scripts/python $(SRC)/main.py

clean: ## Remove cache, build artifacts, and temporary files
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name "htmlcov" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name "*.egg-info" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true
	rm -rf dist/ build/ .coverage coverage.xml

docker-up: ## Build and start Docker containers
	docker compose up --build -d
	@echo "Services starting. Check status with: docker compose ps"

docker-down: ## Stop and remove Docker containers
	docker compose down -v
	@echo "All services stopped."

.PHONY: help up down build sandbox-images seed test lint clean logs

help:
	@echo "Targets:"
	@echo "  make sandbox-images  — build the per-language sandbox runtimes"
	@echo "  make up              — boot the full stack (docker compose up)"
	@echo "  make seed            — insert demo problems"
	@echo "  make test            — run api + runner test suites"
	@echo "  make logs            — follow logs of all services"
	@echo "  make down            — tear it all down"

sandbox-images:
	./scripts/build-sandbox-images.sh

up: sandbox-images
	docker compose up --build -d

down:
	docker compose down -v

seed:
	docker compose exec api python manage.py migrate --noinput
	docker compose exec api python manage.py seed_demo

logs:
	docker compose logs -f --tail=100

test:
	docker compose exec api pytest -x tests/
	docker compose exec runner pytest -x tests/

lint:
	docker compose exec api ruff check . && docker compose exec api mypy .
	docker compose exec runner ruff check . && docker compose exec runner mypy .

clean:
	docker compose down -v --remove-orphans
	docker image prune -f

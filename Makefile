# Atajos para operar el stack. Equivalente al lab.sh del laboratorio Yii.
# Uso: make <target>    o    make help    para ver la lista.

# Carga .env si existe (para que algunos targets puedan usar sus variables)
-include .env
export

SHELL := /bin/bash
DC    := docker compose

.DEFAULT_GOAL := help

# ------------------------------------------------------------------
# Operación básica
# ------------------------------------------------------------------

.PHONY: help
help:  ## Lista todos los comandos disponibles
	@awk 'BEGIN {FS = ":.*?## "} /^[a-zA-Z0-9_-]+:.*?## / {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST) | sort

.PHONY: debug
debug:  ## Backend con debugpy en :5678 (en VS Code: F5 -> "Backend (Docker)"). Sin reload
	$(DC) -f docker-compose.yml -f docker-compose.debug.yml up -d --force-recreate backend
	@echo ">>> Conectá VS Code al puerto 5678. Tras cambiar código: make debug de nuevo."

.PHONY: up
up: check-env  ## Levanta todo el stack en segundo plano (espera a ONLYOFFICE listo)
	@echo ">>> Levantando stack. ONLYOFFICE tarda ~2:30 min la primera vez."
	$(DC) up -d --build
	@echo ">>> Esperando a que ONLYOFFICE esté healthy..."
	@until [ "$$($(DC) ps --format json onlyoffice 2>/dev/null | grep -o '\"Health\":\"healthy\"')" = '"Health":"healthy"' ]; do \
		echo "   ...todavía arrancando"; sleep 10; \
	done
	@echo ""
	@echo ">>> Listo! URLs:"
	@echo "    Frontend:   http://localhost:$${FRONTEND_PORT:-3000}"
	@echo "    Backend:    http://localhost:$${BACKEND_PORT:-8000}/docs"
	@echo "    ONLYOFFICE: http://localhost:$${ONLYOFFICE_PORT:-8081}"
	@echo "    Postgres:   localhost:$${DB_PORT:-5432} (dev / dev / blog)"

.PHONY: down
down:  ## Detiene todos los servicios (los datos se conservan)
	$(DC) down

.PHONY: restart
restart:  ## Reinicia todos los servicios
	$(DC) restart

.PHONY: build
build:  ## Rebuildea las imágenes sin levantar
	$(DC) build

.PHONY: estado
estado:  ## Muestra el estado de los contenedores
	@$(DC) ps
	@echo ""
	@echo "--- Conexión backend -> onlyoffice:"
	@$(DC) exec -T backend sh -c "curl -fsS http://onlyoffice/healthcheck && echo || echo 'FAIL'" || true

# ------------------------------------------------------------------
# Logs
# ------------------------------------------------------------------

.PHONY: logs
logs:  ## Logs de todos los servicios (ctrl+c para salir)
	$(DC) logs -f

.PHONY: logs-app logs-backend
logs-app logs-backend:  ## Logs del backend
	$(DC) logs -f backend

.PHONY: logs-docs logs-onlyoffice
logs-docs logs-onlyoffice:  ## Logs del Document Server
	$(DC) logs -f onlyoffice

.PHONY: logs-front logs-frontend
logs-front logs-frontend:  ## Logs del frontend
	$(DC) logs -f frontend

.PHONY: logs-db
logs-db:  ## Logs de Postgres
	$(DC) logs -f db

# ------------------------------------------------------------------
# Shells y DB
# ------------------------------------------------------------------

.PHONY: shell-backend bash
shell-backend bash:  ## Shell dentro del contenedor backend
	$(DC) exec backend sh

.PHONY: shell-db psql
shell-db psql:  ## Cliente psql dentro del contenedor de Postgres
	$(DC) exec db psql -U dev -d blog

# ------------------------------------------------------------------
# Migraciones
# ------------------------------------------------------------------

.PHONY: migrate
migrate:  ## Aplica migraciones pendientes
	$(DC) exec backend uv run alembic upgrade head

.PHONY: migrate-down
migrate-down:  ## Revierte la última migración
	$(DC) exec backend uv run alembic downgrade -1

.PHONY: migration
migration:  ## Genera una migración con autogenerate (uso: make migration m="descripcion")
	@[ -n "$(m)" ] || (echo "Uso: make migration m=\"descripcion del cambio\""; exit 1)
	$(DC) exec backend uv run alembic revision --autogenerate -m "$(m)"

.PHONY: admin
admin:  ## Marca un usuario como administrador (uso: make admin email="x@y.com")
	@[ -n "$(email)" ] || (echo "Uso: make admin email=\"usuario@dominio\""; exit 1)
	$(DC) exec backend uv run python -m app.cli admin "$(email)"

# ------------------------------------------------------------------
# Limpieza
# ------------------------------------------------------------------

.PHONY: limpiar
limpiar:  ## Borra TODO: contenedores, volúmenes (datos, uploads, escritos) y la red
	@echo ">>> Esto borra la base de datos, uploads, escritos y caché de ONLYOFFICE."
	@read -p "Seguro? (y/N) " ans && [ "$$ans" = "y" ] || exit 1
	$(DC) down -v

.PHONY: limpiar-force
limpiar-force:  ## Como 'limpiar' pero sin pedir confirmación (para CI)
	$(DC) down -v

# ------------------------------------------------------------------
# Tests / lint
# ------------------------------------------------------------------

.PHONY: test
test:  ## Corre pytest en el backend
	$(DC) exec backend uv run pytest -v

.PHONY: lint
lint:  ## Corre ruff check en el backend
	$(DC) exec backend uv run ruff check .

.PHONY: fmt
fmt:  ## Formatea el código del backend con ruff
	$(DC) exec backend uv run ruff format .

# ------------------------------------------------------------------
# Setup inicial
# ------------------------------------------------------------------

.PHONY: setup
setup:  ## Primera vez: crea .env con un secreto nuevo y arranca todo
	@[ -f .env ] || (cp .env.example .env && \
		sed -i "s|ONLYOFFICE_JWT_SECRET=.*|ONLYOFFICE_JWT_SECRET=$$(openssl rand -hex 32)|" .env && \
		sed -i "s|APP_JWT_SECRET=.*|APP_JWT_SECRET=$$(openssl rand -hex 32)|" .env && \
		echo ">>> .env creado con secretos nuevos.")
	@[ -f backend/.env ] || cp backend/.env.example backend/.env
	@[ -f frontend/.env.local ] || cp frontend/.env.local.example frontend/.env.local
	@$(MAKE) up

.PHONY: check-env
check-env:
	@[ -f .env ] || (echo "ERROR: no existe .env en la raiz. Correr: make setup"; exit 1)
	@grep -q "^ONLYOFFICE_JWT_SECRET=.\{32,\}" .env || \
		(echo "ERROR: ONLYOFFICE_JWT_SECRET en .env debe tener al menos 32 caracteres."; exit 1)

#!/usr/bin/env bash
set -Eeuo pipefail

psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  --set=ON_ERROR_STOP=1 \
  --set=db_name="$POSTGRES_DB" \
  --set=app_password="$(cat /run/secrets/db_app_password)" <<'SQL'
BEGIN;
CREATE ROLE portal_app LOGIN PASSWORD :'app_password';
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
CREATE SCHEMA portal AUTHORIZATION portal_app;
GRANT CONNECT ON DATABASE :"db_name" TO portal_app;
ALTER ROLE portal_app IN DATABASE :"db_name" SET search_path TO portal, public;
COMMIT;
SQL

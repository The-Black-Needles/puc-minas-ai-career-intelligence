#!/bin/sh
set -eu
psql --username "$POSTGRES_USER" --dbname postgres -v ON_ERROR_STOP=1 <<'SQL'
\getenv metapw META_PASSWORD
\getenv datapw DATA_PASSWORD
CREATE ROLE prefect_meta LOGIN PASSWORD :'metapw';
CREATE ROLE aici_data LOGIN PASSWORD :'datapw';
CREATE DATABASE prefect_meta OWNER prefect_meta;
CREATE DATABASE aici_data OWNER aici_data;
REVOKE ALL ON DATABASE prefect_meta FROM PUBLIC;
REVOKE ALL ON DATABASE aici_data FROM PUBLIC;
SQL

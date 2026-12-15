-- First initialization of a new Compose database. The application uses a non-admin role.
\set ON_ERROR_STOP on
\getenv app_password FUNATLAS_PASSWORD
CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;
CREATE ROLE funatlas LOGIN PASSWORD :'app_password';
GRANT CONNECT, CREATE ON DATABASE funatlas TO funatlas;

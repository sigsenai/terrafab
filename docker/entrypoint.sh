#!/bin/sh
set -e

if [ ! -e terrafab/templates/terrafab ] && [ -d terrafab/templates/mapit ]; then
    ln -s mapit terrafab/templates/terrafab
fi

if [ ! -e terrafab/static/terrafab ] && [ -d terrafab/static/mapit ]; then
    ln -s mapit terrafab/static/terrafab
fi

if [ ! -e bin/terrafab_make_css ] && [ -f bin/mapit_make_css ]; then
    ln -s mapit_make_css bin/terrafab_make_css
fi

if [ -n "${MAPIT_DB_HOST:-}" ]; then
    db_port="${MAPIT_DB_PORT:-5432}"
    export PGPASSWORD="${MAPIT_DB_PASS:-}"

    until pg_isready -h "$MAPIT_DB_HOST" -p "$db_port" -U "${MAPIT_DB_USER:-terrafab}" -d "${MAPIT_DB_NAME:-terrafab}"; do
        sleep 1
    done

    psql \
        -h "$MAPIT_DB_HOST" \
        -p "$db_port" \
        -U "${MAPIT_DB_USER:-terrafab}" \
        -d "${MAPIT_DB_NAME:-terrafab}" \
        -v ON_ERROR_STOP=1 \
        -c 'CREATE EXTENSION IF NOT EXISTS postgis; CREATE EXTENSION IF NOT EXISTS postgis_topology;'
fi

python manage.py migrate --noinput

if [ -d theme/sass ]; then
    bin/terrafab_make_css
elif [ ! -f terrafab/static/terrafab/css/terrafab.css ]; then
    mkdir -p terrafab/static/terrafab/css
    touch terrafab/static/terrafab/css/terrafab.css
fi

python manage.py collectstatic --noinput

exec "$@"

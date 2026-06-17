FROM python:3.10-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    CFLAGS="-O0"

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential \
        gdal-bin \
        libgdal-dev \
        libgeos-dev \
        libmemcached-dev \
        libpq-dev \
        libproj-dev \
        postgresql-client \
        zlib1g-dev \
    && rm -rf /var/lib/apt/lists/*

RUN python -m pip install --upgrade pip wheel \
    && python -m pip install \
        "Django>=4.2,<6.0" \
        "celery[redis]>=5.3" \
        "django-allauth[mfa]>=65.0,<66.0" \
        "PyJWT>=2.0" \
        "dj-stripe>=2.9" \
        "libsass>=0.13.3" \
        pylibmc \
        psycopg2 \
        PyYAML \
        Shapely \
        stripe \
        uk-postcode-utils

COPY . /app

RUN ln -sfn mapit /app/terrafab/templates/terrafab \
    && ln -sfn mapit /app/terrafab/static/terrafab \
    && ln -sfn mapit_make_css /app/bin/terrafab_make_css \
    && chmod +x /app/docker/entrypoint.sh \
    && python -m pip install -e . --no-deps

EXPOSE 8000

ENTRYPOINT ["docker/entrypoint.sh"]
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]

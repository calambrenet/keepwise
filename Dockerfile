ARG PYTHON_IMAGE
FROM ${PYTHON_IMAGE}

ARG REQUIREMENTS=requirements.txt

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends gettext \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements*.txt ./
RUN pip install --no-cache-dir -r ${REQUIREMENTS}
COPY . .

CMD ["sh", "-c", "gunicorn keepwise.wsgi:application --bind 0.0.0.0:${APP_PORT}"]

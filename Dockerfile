ARG PYTHON_IMAGE
FROM ${PYTHON_IMAGE}

ARG REQUIREMENTS=requirements.txt
ARG TARGETARCH
ARG TAILWIND_VERSION=4.3.3

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends gettext \
    && rm -rf /var/lib/apt/lists/*

RUN set -eux; \
    case "${TARGETARCH}" in \
        amd64) tailwind_arch=linux-x64; tailwind_sha256=dc61b3ac6b8c9ca874c0cc4c57b2409791a64c5540404ca5f5367360babc313a ;; \
        arm64) tailwind_arch=linux-arm64; tailwind_sha256=55fd0b241214eff3de1e8ee4f22796662f2d2e7a49bcfca7477cfd0bac398195 ;; \
        *) echo "Unsupported architecture: ${TARGETARCH}" >&2; exit 1 ;; \
    esac; \
    python -c "from urllib.request import urlretrieve; urlretrieve('https://github.com/tailwindlabs/tailwindcss/releases/download/v${TAILWIND_VERSION}/tailwindcss-${tailwind_arch}', '/usr/local/bin/tailwindcss')"; \
    echo "${tailwind_sha256}  /usr/local/bin/tailwindcss" | sha256sum -c -; \
    chmod +x /usr/local/bin/tailwindcss

WORKDIR /app
COPY requirements*.txt ./
RUN pip install --no-cache-dir -r ${REQUIREMENTS}
COPY . .
RUN tailwindcss -i apps/panel/static_src/panel.css -o apps/panel/static/panel/css/panel.css --minify

CMD ["sh", "-c", "uvicorn keepwise.asgi:application --host 0.0.0.0 --port ${APP_PORT} --workers ${WEB_WORKERS:-2} --proxy-headers"]

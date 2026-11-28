FROM python:3.12-slim

# No .pyc files and no output buffering: in the cluster the root filesystem is read-only.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Security fixes of the Debian packages that are not yet in the base image (the build stops on
# fixable findings, Scan images in the Jenkinsfile). The package lists are not kept in the image.
RUN apt-get update \
 && apt-get upgrade -y --no-install-recommends \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY backend/requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY backend/app ./app

# Image tag from Jenkins (--build-arg), shown by /api/version. Declared after the code, so a new tag
# does not rebuild the layers above.
ARG APP_VERSION=dev
ENV APP_VERSION=$APP_VERSION

# Unprivileged user: a numeric UID is enough, no account is needed. Above 10000, so it never
# matches a user of the host (the same UID is set in the Helm chart of atmos-k8s).
USER 10001:10001

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

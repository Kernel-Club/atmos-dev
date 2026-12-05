FROM node:22-alpine

# Security fixes of the Alpine packages that are not yet in the base image (the build stops on
# fixable findings, Scan images in the Jenkinsfile). --no-cache keeps no package index in the image.
RUN apk upgrade --no-cache

WORKDIR /app

COPY frontend/package*.json ./

RUN npm ci

COPY frontend/ .

# npm is needed only to build: it is removed from the final image. The running app does not use it,
# and the copy of npm in the base image brings its own vulnerable libraries.
RUN npm run build \
 && rm -rf /usr/local/lib/node_modules/npm /usr/local/bin/npm /usr/local/bin/npx

# Unprivileged user: a numeric UID is enough, no account is needed. Above 10000, so it never
# matches a user of the host (the same UID is set in the Helm chart of atmos-k8s).
USER 10001:10001

EXPOSE 5173

# Vite directly, not through npm (npm writes logs to the home folder), and the config loaded in
# memory (--configLoader runner) instead of a temporary file next to it: in the cluster the root
# filesystem is read-only.
CMD ["node_modules/.bin/vite", "preview", "--configLoader", "runner", "--host", "0.0.0.0", "--port", "5173"]

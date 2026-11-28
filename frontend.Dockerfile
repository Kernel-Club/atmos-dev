FROM node:22-alpine

WORKDIR /app

COPY frontend/package*.json ./

RUN npm ci

COPY frontend/ .

RUN npm run build

# Unprivileged user: a numeric UID is enough, no account is needed. Above 10000, so it never
# matches a user of the host (the same UID is set in the Helm chart of atmos-k8s).
USER 10001:10001

EXPOSE 5173

# Vite directly, not through npm (npm writes logs to the home folder), and the config loaded in
# memory (--configLoader runner) instead of a temporary file next to it: in the cluster the root
# filesystem is read-only.
CMD ["node_modules/.bin/vite", "preview", "--configLoader", "runner", "--host", "0.0.0.0", "--port", "5173"]

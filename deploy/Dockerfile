FROM node:24-alpine AS frontend
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
ENV VITE_DEPLOYMENT_MODE=true
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
COPY backend/requirements.lock ./requirements.lock
RUN pip install --no-cache-dir --require-hashes -r requirements.lock
COPY backend backend
COPY mcp_server mcp_server
COPY alembic.ini .
COPY data data
COPY deploy deploy
COPY --from=frontend /web/dist /app/public
RUN useradd -m deskpilot
USER deskpilot
CMD ["python", "-m", "deploy.start"]

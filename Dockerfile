FROM python:3.13-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY requirements-etape2.txt .
RUN pip install --no-cache-dir -r requirements-etape2.txt "pydantic-settings>=2.6,<3" "httpx>=0.28,<1" "redis>=6,<9"

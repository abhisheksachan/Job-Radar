FROM python:3.11-slim

WORKDIR /app

# System deps for Playwright and pdfplumber
RUN apt-get update && apt-get install -y \
    curl \
    wget \
    gnupg \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Install Poetry
RUN pip install poetry==1.8.3

# Copy deps first for layer caching
COPY pyproject.toml poetry.lock* ./
RUN poetry config virtualenvs.create false \
    && poetry install --no-interaction --no-ansi --no-root

# Install Playwright browsers
RUN playwright install chromium --with-deps

COPY . .

RUN poetry install --no-interaction --no-ansi

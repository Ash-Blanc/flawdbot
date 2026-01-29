FROM python:3.13-slim

WORKDIR /app

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv

# Copy dependency files
COPY pyproject.toml uv.lock ./

# Install dependencies
RUN uv sync --frozen

# Use the virtual environment
ENV PATH="/app/.venv/bin:$PATH"

# Copy application code
COPY . .

# Expose ports
EXPOSE 8000 8001

# Default command (can be overridden)
CMD ["python", "main.py"]

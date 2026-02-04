# Trading Rails Backend

FastAPI backend for the AI Trading Agent Infrastructure.

## Setup

```bash
# Create virtual environment
python -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -e ".[dev]"

# Run database migrations
alembic upgrade head

# Start development server
uvicorn src.main:app --reload
```

## Testing

```bash
pytest
pytest --cov=src
```

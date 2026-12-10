# library-agent

## Download the project dependencies
```powershell
uv sync
```

## Start the service
```powershell
uv run uvicorn app.main:create_app --factory --reload
```

## Review code quality
Comprehensive code quality
```powershell
uv run ruff check app --fix
uv run ruff format app
uv run mypy app
```

## Docker
```powershell
docker-compose up -d --build
```
## TEST
```powershell
docker compose -f compose.test.yaml up -d --wait
```
Comprehensive code quality
```powershell
uv run ruff check tests --fix
uv run ruff format tests
uv run mypy tests
```

Execute tests
```powershell
uv run python -m pytest -v


uv run python -m pytest tests/integration/test_products.py::test_list_books_returns_empty_page -v
uv run python -m pytest tests/integration/test_products.py::test_list_books_excludes_inactive -v
uv run python -m pytest tests/integration/test_products.py -v
uv run python -m pytest tests/integration/test_auth.py -v
uv run python -m pytest tests/integration/test_loan_routes.py -v

uv run python -m pytest tests/unit/test_auth.py -v
uv run python -m pytest tests/unit/test_user_credentials.py -v
uv run python -m pytest tests/unit/test_assistant_http.py -v
```

## Accounts
Create the first accounts <br>
Administrator:
```powershell
uv run python -m scripts.create_user --email admin@example.com --role admin
```
Customer:
```powershell
uv run python -m scripts.create_user --email cliente@example.com --role customer
```

## Verify the local API
- Swagger UI: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- Doc: [http://127.0.0.1:8000/redoc](http://127.0.0.1:8000/redoc)
- Process status: [http://127.0.0.1:8000/health](http://127.0.0.1:8000/health)

# Structured Responses.
We will use the following categories:

| `kind` | Meaning |
|---|---|
| `general_guidance` | General guidance or a response based on the conversation |
| `clarification` | Requires additional information from the user |
| `requires_store_data` | Requires querying the catalog, inventory, or store documents |

| Campo | Uso |
|---|---|
| `assistant_message` | Text used to reconstruct the conversation history |
| `assistant_payload` | Complete response used for retries |

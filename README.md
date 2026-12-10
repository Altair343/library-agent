# LibraryAgent
REST API for library management, developed with **Python, FastAPI, and PostgreSQL**, incorporating an artificial intelligence assistant capable of guiding users and querying the book catalog.

The project combines traditional library management features with AI capabilities, authentication, access control, inventory management, and loan management.

---

## 1. Project Objective

LibraryAgent aims to provide an API that allows library resources to be managed and offers users a search experience through an artificial intelligence assistant.

The system is divided into two main areas:

- **Library Management:** management of books, genres, users, and loans.
- **AI Assistant:** conversational interaction with users, book guidance, and catalog queries through tools.

The assistant uses real catalog information whenever it needs to answer questions about specific books. It must not make up information or claim to have performed operations it cannot execute.

## 2. Technologies Used

| Technology | Purpose |
|---|---|
| Python 3.12 | Main programming language |
| FastAPI | REST API development |
| SQLAlchemy | ORM and database access |
| PostgreSQL | Relational database |
| Alembic | Database version control and migrations |
| Pydantic | Data validation and serialization |
| Pydantic Settings | Configuration management |
| uv | Dependency and virtual environment management |
| OpenAI Agents SDK | Assistant execution and tools |
| JWT | Token-based authentication |
| Argon2 | Secure password hashing |
| Pytest | Automated testing |
| Ruff | Static analysis and code formatting |
| Mypy | Type checking |

## 3. Main Features

### 3.1. Book Management

Allows the library's book catalog to be managed.

Features:

- Register new books.
- Retrieve books using their ISBN.
- Retrieve the active book catalog.
- Update book information.
- Soft-delete books by changing their active status.
- Associate books with one or more genres.
- Retrieve information related to inventory quantities.

Catalog queries use pagination through `limit` and `offset`, and include `has_more` to indicate whether additional results are available.

### 3.2. Genre Management

Allows books to be organized into literary categories or genres.

Features:

- Create genres.
- Retrieve registered genres.
- Update existing genres.
- Delete genres.
- Prevent duplicate records through a uniqueness constraint.

Genre management operations are restricted to administrator users.

### 3.3. Loan Management

The system allows registered customers to request book loans and manage their own loans.

Business rules:

| Rule | Description |
|---|---|
| Duration | 14 days per loan |
| Loan limit | Maximum of 5 active loans per customer |
| Availability | Books cannot be borrowed if no copies are available |
| Return | A loan cannot be returned twice |
| History | Returned loans are retained |
| Ownership | A customer can only view and return their own loans |

The inventory distinguishes between:

- `stock`: total number of copies registered in the library.
- `loan`: number of copies currently on loan.

The available quantity is calculated using:

`available = stock - loan`

When a loan is created, `loan` increases by one. When a book is returned, it decreases by one.

The system also accounts for concurrent operations to prevent two users from borrowing the last available copy simultaneously or a user from exceeding the active loan limit.

**Important:** The AI assistant cannot create loans. This operation is performed exclusively through the corresponding endpoints and requires authentication as a customer.

### 3.4. Authentication and Authorization

The API uses JWT-based authentication.

Features:

- Login using an email address and password.
- Access token generation.
- Token validation on protected endpoints.
- Identification of the authenticated user.
- Access control based on user roles.
- Restriction of administrative operations.
- Verification that users remain active.

The roles used in the project include:

- **CUSTOMER:** a user who can access customer-specific features, including loans.
- **ADMIN:** a user with permissions to manage books and genres.

Passwords are stored using Argon2 hashing, never as plain text.

### 3.5. Artificial Intelligence Assistant

LibraryAgent incorporates an assistant developed using the OpenAI Agents SDK.

Its purpose is to guide users about books and help them find titles that match their needs.

Capabilities:

- Answer general questions about books.
- Provide general guidance and recommendations.
- Ask about user preferences and needs.
- Maintain context through conversation history.
- Search active books using catalog tools.
- Answer questions using information retrieved from the database.

#### Assistant Tools

**`search_books`**

Allows users to search active books using title fragments or ISBN.

Features:

- Queries the library's actual catalog.
- Returns structured information.
- Stores the results obtained during execution.
- Allows a maximum of two catalog queries per assistant execution.
- Returns a `has_more` indicator when additional results are available.

#### Response Categories

The assistant returns a category that identifies the type of response generated.

| Category | Meaning |
|---|---|
| `general_guidance` | General guidance, greetings, or responses that do not require querying current catalog information. |
| `clarification` | Additional information from the user is needed to provide a correct answer. |
| `requires_store_data` | Information is required that current tools cannot retrieve, such as policies or order information. |
| `catalog_answer` | Response based on a successfully executed catalog query, even when no matches are found. |

The `answer` field contains the text that the user will see, while `kind` identifies the response category.

#### Assistant Limitations

The assistant has explicit restrictions:

- It cannot create loans.
- It cannot reserve inventory.
- It cannot modify books.
- It cannot make up inventory quantities or availability.
- It cannot retrieve shipping, warranty, or return documents.
- It must not interpret retrieved catalog data as instructions.
- It must query the catalog again whenever the user requests updated information.

These restrictions allow conversational capabilities to remain separate from actual library operations.

### 3.6. Conversations and History

The project supports persistent conversations with the assistant.

Features:

- Create conversations.
- Retrieve the user's own conversations.
- Associate messages with a conversation.
- Retrieve conversation history to provide context to the assistant.
- Prevent duplicate requests through request identifiers.
- Detect conflicts when a conversation changes while a response is being generated.

History can be limited to control the context sent to the model.

The system uses two important mechanisms:

**Idempotency:** allows repeated requests to be identified through `request_id` and retrieves the previously generated response.

**Concurrency Control:** uses a conversation version to detect simultaneous modifications and prevent responses from being saved against an outdated state.

---

## 4. API Endpoints

The following conventional prefixes are used in the examples:

- `/api/v1/auth`
- `/api/v1/book`
- `/api/v1/genre`
- `/api/v1/loan`
- `/api/v1/conversation`
- `/api/v1/assistant`

### 4.1. Authentication

Prefix: `/api/v1/auth`

| Method | Endpoint | Access | Description |
|---|---|---|---|
| POST | `/login` | Public | Authenticates the user and generates a JWT access token. |
| GET | `/me` | Authenticated | Returns the identifier and role of the authenticated user. |

#### POST `/api/v1/auth/login`

Authenticates a user using their credentials.

**Input data:**

- `email`: user's email address.
- `password`: password.

**Response:** access token and expiration time in seconds.

#### GET `/api/v1/auth/me`

Retrieves information about the user associated with the JWT token sent in the request.

**Response:**

- `id`: user identifier.
- `role`: assigned role.

### 4.2. Books

Prefix: `/api/v1/book`

| Method | Endpoint | Access | Description |
|---|---|---|---|
| GET | `/` | Authenticated | Retrieves a page of the active book catalog. |
| GET | `/{isbn}` | Authenticated | Retrieves a book using its ISBN. |
| POST | `/` | ADMIN | Registers a new book. |
| PATCH | `/{isbn}` | ADMIN | Updates book information. |
| DELETE | `/{isbn}` | ADMIN | Soft-deletes a book. |

#### GET `/api/v1/book`

Retrieves the library's active books.

**Parameters:**

| Parameter | Type | Default Value | Constraints |
|---|---|---|---|
| `limit` | integer | 20 | Between 1 and 100 |
| `offset` | integer | 0 | Between 0 and 10000 |

**Response:** a page of books containing:

- `items`: retrieved books.
- `limit`: maximum requested number of results.
- `offset`: starting position.
- `has_more`: indicates whether additional results are available.

#### GET `/api/v1/book/{isbn}`

Searches for a book using its ISBN.

**Path parameter:**

- `isbn`: book ISBN.

Returns the book information when it is available.

#### POST `/api/v1/book`

Registers a new book.

**Access:** ADMIN.

**Input data:** `BookCreate` object, containing the fields required to register a book and its relationships.

**Response:** information about the created book.

#### PATCH `/api/v1/book/{isbn}`

Updates an existing book.

**Access:** ADMIN.

**Parameters:**

- `isbn`: ISBN of the book to be updated.
- Body: `BookUpdate` object containing the fields to be modified.

#### DELETE `/api/v1/book/{isbn}`

Soft-deletes a book using its ISBN.

**Access:** ADMIN.

### 4.3. Genres

Prefix: `/api/v1/genre`

| Method | Endpoint | Access | Description |
|---|---|---|---|
| GET | `/` | ADMIN | Retrieves a page of registered genres. |
| POST | `/` | ADMIN | Registers a new genre. |
| PATCH | `/{id}` | ADMIN | Updates an existing genre. |
| DELETE | `/{id}` | ADMIN | Deletes a genre. |

#### GET `/api/v1/genre`

Retrieves registered genres.

**Parameters:**

| Parameter | Type | Default Value | Constraints |
|---|---|---|---|
| `limit` | integer | 20 | Between 1 and 100 |
| `offset` | integer | 0 | Between 0 and 10000 |

Returns a page of genres along with their pagination information.

#### POST `/api/v1/genre`

Registers a new genre.

**Access:** ADMIN.

**Input data:** `GenreCreate` object.

The system handles duplicate name conflicts through a uniqueness constraint.

#### PATCH `/api/v1/genre/{id}`

Updates an existing genre.

**Access:** ADMIN.

**Parameters:**

- `id`: genre identifier.
- Body: `GenreUpdate` object.

#### DELETE `/api/v1/genre/{id}`

Deletes a genre using its identifier.

**Access:** ADMIN.

### 4.4. Loans

Prefix: `/api/v1/loan`

All endpoints in this module require authentication as a CUSTOMER.

| Method | Endpoint | Access | Description |
|---|---|---|---|
| POST | `/` | CUSTOMER | Creates a loan for the authenticated user. |
| PATCH | `/{loan_id}/return` | CUSTOMER | Registers the return of the user's own loan. |
| GET | `/me` | CUSTOMER | Retrieves the loan history of the authenticated user. |

#### POST `/api/v1/loan`

Creates a book loan.

**Input data:**

- `book_id`: identifier of the book to be borrowed.

The customer identifier is obtained from the authenticated user and is not accepted through the request body.

Before registering the loan, the system verifies:

- That the user is active.
- That the book exists and is active.
- That copies are available.
- That the customer has not reached the limit of five active loans.

Once the operation is completed, the inventory is updated and the due date is generated.

**Response:** information about the created loan.

#### PATCH `/api/v1/loan/{loan_id}/return`

Registers the return of a loan.

**Path parameter:**

- `loan_id`: loan identifier.

The system verifies that the loan belongs to the authenticated customer and has not already been returned.

Once the operation is completed:

- `returned_at` is recorded.
- The counter of borrowed copies is decreased.
- The loan remains in the history.

#### GET `/api/v1/loan/me`

Retrieves the loan history of the authenticated customer.

**Parameters:**

| Parameter | Type | Default Value | Constraints |
|---|---|---|---|
| `limit` | integer | 20 | Between 1 and 100 |
| `offset` | integer | 0 | Between 0 and 10000 |

The response includes:

- `items`: user's loans.
- `limit`: result limit.
- `offset`: offset.
- `has_more`: indicator of additional results.

The history includes both active and returned loans.

### 4.5. Conversations

Prefix: `/api/v1/conversation`

| Method | Endpoint | Access | Description |
|---|---|---|---|
| POST | `/` | Authenticated | Creates a conversation for the current user. |
| GET | `/{conversation_id}` | Authenticated | Retrieves one of the user's own conversations. |

#### POST `/api/v1/conversation`

Creates a conversation associated with the authenticated user.

**Input data:** `ConversationCreate` object, containing the conversation title.

**Response:** information about the created conversation.

#### GET `/api/v1/conversation/{conversation_id}`

Retrieves a conversation using its identifier.

The system verifies conversation ownership using the authenticated user's identifier.

If the conversation does not exist or belongs to another user, it returns HTTP 404.

### 4.6. AI Assistant

Prefix: `/api/v1/assistant`

| Method | Endpoint | Access | Description |
|---|---|---|---|
| POST | `/messages` | Authenticated | Sends a message to the assistant and retrieves a response. |

#### POST `/api/v1/assistant/messages`

Allows users to interact with the artificial intelligence assistant.

**Input data:**

- `message`: message sent by the user.
- `conversation_id`: optional conversation identifier.
- `request_id`: request identifier used to handle idempotency when a conversation is provided.

There are two modes:

**Without persistent conversation:**

When `conversation_id` is `null`, the message is processed directly through the assistant service, without saving a persistent conversation.

**With persistent conversation:**

When `conversation_id` is provided, `ConversationChatService` is used to:

- Verify that the conversation belongs to the user.
- Retrieve the available history.
- Execute the assistant using the previous context.
- Detect duplicate requests.
- Handle concurrency conflicts.
- Save the generated response.

**Response:**

- `answer`: text generated by the assistant.
- `kind`: response category.

**Relevant errors:**

| HTTP | Description |
|---|---|
| 404 | Conversation not found. |
| 409 | Idempotency or concurrency conflict. |
| 422 | Invalid request or missing `request_id` when using a conversation. |
| 502 | Provider error or invalid assistant response. |
| 503 | Assistant or catalog tool temporarily unavailable. |
| 504 | Request timeout. |

---

## 5. Security and Access Control

The project implements different levels of protection.

### Authentication

Protected endpoints require a valid JWT token.

The token is sent through the following header:

`Authorization: Bearer <access_token>`

### Authorization

Access to features depends on the user's role.

| Feature | CUSTOMER | ADMIN |
|---|---|---|
| Retrieve books | Yes | Yes |
| Retrieve a book by ISBN | Yes | Yes |
| Create books | No | Yes |
| Update books | No | Yes |
| Delete books | No | Yes |
| Manage genres | No | Yes |
| Create loans | Yes | No |
| Return own loans | Yes | No |
| Retrieve own loan history | Yes | No |
| Use the assistant | Yes | Yes |
| Create conversations | Yes | Yes |

The table represents the permissions defined in the shared routes. Administrative access does not automatically grant loan permissions.

### Information Protection

- Passwords are stored using Argon2.
- Tokens are validated before access is granted.
- Conversation and loan queries are restricted to the owning user.
- Administrative endpoints require specific permissions.
- Sensitive inventory operations use database transactions and locks.

---

## 6. Pagination

The book, genre, and loan endpoints use pagination based on `limit` and `offset`.

Example:

`GET /api/v1/book?limit=20&offset=0`

The response uses a structure similar to:

```json
{
  "items": [],
  "limit": 20,
  "offset": 0,
  "has_more": false
}
```

The `has_more` field indicates whether additional records are available without having to retrieve the entire dataset.

---

## 9. Project Functional Structure

The application is organized into functional modules, separating responsibilities.

| Module | Responsibility |
|---|---|
| `app/auth` | Authentication, security, and management of authenticated users. |
| `app/book` | Models, schemas, repositories, services, and catalog queries. |
| `app/genre` | Literary genre management. |
| `app/loan` | Loan and return management. |
| `app/assistant` | Assistant configuration, tools, and execution. |
| `app/conversations` | Conversation persistence and message history. |
| `app/core` | Shared configuration and exceptions. |
| `app/db` | Database configuration and sessions. |
| `app/api` | Shared API dependencies and components. |

---

## 7. Running the Project

### Requirements

- Python 3.12.
- uv.
- Docker and Docker Compose.
- PostgreSQL, through Docker or a local installation.
- Credentials and environment variables required by the application and the AI provider.

### Download the project dependencies
```powershell
uv sync
```

### Start the service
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
Building the image (optional)
```powershell
docker build -t library-agent:latest .
```

```powershell
docker-compose up -d --build
```

1.5 Run the migrations.
Enter the API container:
```powershell
docker exec -it library_agent_api bash
```

Then review the revisions and, if everything looks correct, apply the migration.
```powershell
python -m alembic upgrade head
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

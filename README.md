# Library Service API

Online management system for book borrowings (Django REST Framework).
It replaces paper-based tracking: admins manage the book inventory, users borrow and
return books, and every borrowing automatically updates the stock.

## Features

- **Books** – CRUD; public read access, writes for admins only.
- **Users** – registration by email, JWT authentication, profile management.
- **Borrowings** – create (inventory −1), list/detail with filtering, return (inventory +1).
- **JWT with a custom header** – `Authorize: Bearer <token>` (convenient with ModHeader).
- **Swagger / OpenAPI** documentation (`drf-spectacular`).
- Pagination on list endpoints (10 items per page).
- Borrowing history is protected: books and users that have borrowings cannot be deleted.
- Password strength validation (Django `AUTH_PASSWORD_VALIDATORS`).
- Tests + coverage (99 %), flake8 clean.

## Tech stack

Python 3.12, Django 5.2, Django REST Framework, SimpleJWT, drf-spectacular,
python-dotenv, SQLite, coverage.

## Installation

```bash
git clone <your-repo-url>
cd library_service

python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt

cp .env.sample .env               # then edit the values
python manage.py migrate
python manage.py createsuperuser  # this user will be an admin (is_staff=True)
python manage.py runserver
```

### Environment variables (`.env`)

| Variable        | Description                                       |
|-----------------|---------------------------------------------------|
| `SECRET_KEY`    | Django secret key (keep it private)               |
| `DEBUG`         | `True` for development, `False` in production     |
| `ALLOWED_HOSTS` | Comma-separated hosts, e.g. `127.0.0.1,localhost` |

`.env` is in `.gitignore` and must never be committed. Use `.env.sample` as a template.

## Documentation

- Swagger UI: <http://127.0.0.1:8000/api/docs/>
- OpenAPI schema: <http://127.0.0.1:8000/api/schema/>

## Authentication

1. Register: `POST /users/`
2. Get tokens: `POST /users/token/` with `{"email": "...", "password": "..."}`
3. Send the access token in the **`Authorize`** header (not `Authorization`):

```
Authorize: Bearer <access_token>
```

In ModHeader add a request header named `Authorize` with value `Bearer <access_token>`.
With curl:

```bash
curl -H "Authorize: Bearer <access_token>" http://127.0.0.1:8000/users/me/
```

The header name is configured in `config/settings.py` (`SIMPLE_JWT["AUTH_HEADER_NAME"]`).
Access tokens live 60 minutes; use `POST /users/token/refresh/` with
`{"refresh": "<refresh_token>"}` to get a new one.

> In Swagger UI the "Authorize" button is not wired to the custom header; use ModHeader
> or curl for authenticated requests.

## API reference

### Books

| Method          | Endpoint       | Access     | Description                         |
|-----------------|----------------|------------|-------------------------------------|
| GET             | `/books/`      | everyone   | List books                          |
| GET             | `/books/<id>/` | everyone   | Book details                        |
| POST            | `/books/`      | admin only | Add a book                          |
| PUT / PATCH     | `/books/<id>/` | admin only | Update a book (also the inventory)  |
| DELETE          | `/books/<id>/` | admin only | Delete a book                       |

Deleting a book that has any borrowings (active or historical) is blocked and returns
`409 Conflict`:

```json
{ "detail": "This book cannot be deleted because it has borrowings in the history. Set its inventory to 0 instead." }
```

Book fields: `title`, `author`, `cover` (`HARD` | `SOFT`), `inventory` (copies available now,
integer ≥ 0), `daily_fee` (USD, decimal).

### Users

| Method      | Endpoint                | Access        | Description               |
|-------------|-------------------------|---------------|---------------------------|
| POST        | `/users/`               | everyone      | Register a new user       |
| POST        | `/users/token/`         | everyone      | Obtain access + refresh   |
| POST        | `/users/token/refresh/` | everyone      | Refresh the access token  |
| GET         | `/users/me/`            | authenticated | My profile                |
| PUT / PATCH | `/users/me/`            | authenticated | Update my profile         |

Fields: `email`, `password` (write-only, validated by Django's password validators:
min. 8 characters, not too similar to the user data, not a common password, not
entirely numeric; applies to registration and to `PUT/PATCH /users/me/`), `first_name`, `last_name`,
`is_staff` (read-only – users cannot make themselves admins).

### Borrowings

All endpoints require authentication. Regular users see only **their own** borrowings;
admins see everyone's.

| Method | Endpoint                    | Description                                      |
|--------|-----------------------------|--------------------------------------------------|
| POST   | `/borrowings/`              | Borrow a book                                    |
| GET    | `/borrowings/`              | List borrowings (with filters)                   |
| GET    | `/borrowings/<id>/`         | Borrowing details (with full book info)          |
| POST   | `/borrowings/<id>/return/`  | Return a book                                    |

#### `POST /borrowings/`

Body:

```json
{ "book": 1, "expected_return_date": "2026-12-31" }
```

- The current user is attached automatically; `borrow_date` is set to today.
- Fails with `400` if the book's inventory is 0 or the expected return date is in the past.
- Decreases the book's inventory by 1 (atomically, with a row lock).

#### `GET /borrowings/` – query parameters

| Parameter   | Who        | Description                                                         |
|-------------|------------|---------------------------------------------------------------------|
| `is_active` | everyone   | `true` – not returned yet; `false` – already returned               |
| `user_id`   | admins only| Show borrowings of this user only. Without it admins see all. Ignored for regular users. |

Examples: `/borrowings/?is_active=true`, `/borrowings/?user_id=3&is_active=true`.

#### `POST /borrowings/<id>/return/`

No body. Sets `actual_return_date` to today and increases the book's inventory by 1.

- `200` – borrowing returned, response contains the updated borrowing.
- `400` – the borrowing was already returned (you can't return it twice).
- `404` – the borrowing doesn't exist or belongs to another user (for non-admins).

### Pagination

`GET /books/` and `GET /borrowings/` are paginated (page size 10). Use `?page=2` to
get the next page. It can be combined with filters, e.g. `/borrowings/?is_active=true&page=2`.

```json
{
  "count": 23,
  "next": "http://127.0.0.1:8000/books/?page=2",
  "previous": null,
  "results": [ { "id": 1, "title": "Dune", "...": "..." } ]
}
```

### Borrowing response example (single item, also an element of `results` in the list)

```json
{
  "id": 1,
  "borrow_date": "2026-12-15",
  "expected_return_date": "2026-12-22",
  "actual_return_date": null,
  "is_active": true,
  "book": {
    "id": 1, "title": "Dune", "author": "Frank Herbert",
    "cover": "HARD", "inventory": 2, "daily_fee": "1.50"
  },
  "user": 2
}
```

## Data constraints

`Borrowing.book` and `Borrowing.user` use `on_delete=PROTECT`, so the borrowing history can
never be wiped by deleting a book or a user. To "remove" a user, deactivate the account
(`is_active=False` in the admin panel); to withdraw a book, set its inventory to 0.

The `Borrowing` model has database-level check constraints:
`expected_return_date >= borrow_date` and `actual_return_date` is either empty or `>= borrow_date`.

## Tests, coverage and linting

```bash
python manage.py test                       # run tests

coverage run manage.py test                 # coverage
coverage report -m
coverage html                               # open htmlcov/index.html

flake8 .                                    # linting
```

## Project structure

```
config/       settings, root urls
books/        Book model, serializer, permissions, viewset
users/        custom email-based User, registration, JWT urls, profile
borrowings/   Borrowing model, serializers, viewset (create/list/detail/return)
```

## Git workflow (Flex task)

One branch per task, e.g. `feature/books-crud`, `feature/books-permissions`,
`feature/users-jwt`, `feature/borrowings-list-detail`, `feature/borrowings-create`,
`feature/borrowings-filtering`, `feature/borrowings-return`. Open a PR for each branch.

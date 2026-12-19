from decimal import Decimal

from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from books.models import Book

BOOKS_URL = reverse("books:book-list")


def detail_url(book_id):
    return reverse("books:book-detail", args=[book_id])


def sample_book(**params):
    defaults = {
        "title": "Dune",
        "author": "Frank Herbert",
        "cover": "HARD",
        "inventory": 3,
        "daily_fee": Decimal("1.50"),
    }
    defaults.update(params)
    return Book.objects.create(**defaults)


class BookModelTests(APITestCase):
    def test_str(self):
        self.assertEqual(str(sample_book()), "Dune by Frank Herbert")


class PublicBookApiTests(APITestCase):
    def test_list_allowed_for_anonymous(self):
        sample_book()
        sample_book(title="Emma", author="Jane Austen")
        res = self.client.get(BOOKS_URL)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(res.data), 2)

    def test_retrieve_allowed_for_anonymous(self):
        book = sample_book()
        res = self.client.get(detail_url(book.id))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["title"], "Dune")

    def test_create_forbidden_for_anonymous(self):
        res = self.client.post(BOOKS_URL, {})
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_update_and_delete_forbidden_for_anonymous(self):
        book = sample_book()
        self.assertEqual(
            self.client.patch(detail_url(book.id), {"inventory": 9}).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )
        self.assertEqual(
            self.client.delete(detail_url(book.id)).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )


class UserBookApiTests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("user@test.com", "pass12345")
        self.client.force_authenticate(self.user)

    def test_list_allowed_for_regular_user(self):
        sample_book()
        res = self.client.get(BOOKS_URL)
        self.assertEqual(res.status_code, status.HTTP_200_OK)

    def test_create_update_delete_forbidden_for_regular_user(self):
        book = sample_book()
        payload = {
            "title": "X",
            "author": "Y",
            "cover": "SOFT",
            "inventory": 1,
            "daily_fee": "1.00",
        }
        self.assertEqual(
            self.client.post(BOOKS_URL, payload).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.put(detail_url(book.id), payload).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.delete(detail_url(book.id)).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(Book.objects.count(), 1)


class AdminBookApiTests(APITestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_user(
            "admin@test.com", "pass12345", is_staff=True
        )
        self.client.force_authenticate(self.admin)

    def test_create_book(self):
        payload = {
            "title": "Hobbit",
            "author": "Tolkien",
            "cover": "SOFT",
            "inventory": 5,
            "daily_fee": "0.99",
        }
        res = self.client.post(BOOKS_URL, payload)
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        book = Book.objects.get(id=res.data["id"])
        self.assertEqual(book.title, "Hobbit")
        self.assertEqual(book.daily_fee, Decimal("0.99"))

    def test_create_book_invalid_cover(self):
        payload = {
            "title": "Hobbit",
            "author": "Tolkien",
            "cover": "PAPER",
            "inventory": 5,
            "daily_fee": "0.99",
        }
        res = self.client.post(BOOKS_URL, payload)
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_negative_inventory_rejected(self):
        payload = {
            "title": "Hobbit",
            "author": "Tolkien",
            "cover": "SOFT",
            "inventory": -1,
            "daily_fee": "0.99",
        }
        res = self.client.post(BOOKS_URL, payload)
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_patch_manages_inventory(self):
        book = sample_book()
        res = self.client.patch(detail_url(book.id), {"inventory": 10})
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        book.refresh_from_db()
        self.assertEqual(book.inventory, 10)

    def test_put_book(self):
        book = sample_book()
        payload = {
            "title": "New",
            "author": "Author",
            "cover": "SOFT",
            "inventory": 2,
            "daily_fee": "2.00",
        }
        res = self.client.put(detail_url(book.id), payload)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        book.refresh_from_db()
        self.assertEqual(book.title, "New")

    def test_delete_book(self):
        book = sample_book()
        res = self.client.delete(detail_url(book.id))
        self.assertEqual(res.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Book.objects.filter(id=book.id).exists())

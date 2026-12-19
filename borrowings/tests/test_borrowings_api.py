from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from books.models import Book
from borrowings.models import Borrowing

User = get_user_model()

BORROWINGS_URL = reverse("borrowings:borrowing-list")


def detail_url(pk):
    return reverse("borrowings:borrowing-detail", args=[pk])


def return_url(pk):
    return reverse("borrowings:borrowing-return-borrowing", args=[pk])


def sample_book(**params):
    defaults = {
        "title": "Dune",
        "author": "Frank Herbert",
        "cover": "HARD",
        "inventory": 2,
        "daily_fee": Decimal("1.50"),
    }
    defaults.update(params)
    return Book.objects.create(**defaults)


def sample_borrowing(user, book, **params):
    today = timezone.localdate()
    defaults = {
        "borrow_date": today,
        "expected_return_date": today + timedelta(days=7),
        "user": user,
        "book": book,
    }
    defaults.update(params)
    return Borrowing.objects.create(**defaults)


class BorrowingModelTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user("u@test.com", "pass12345")
        self.book = sample_book()

    def test_is_active_property(self):
        b = sample_borrowing(self.user, self.book)
        self.assertTrue(b.is_active)
        b.actual_return_date = timezone.localdate()
        self.assertFalse(b.is_active)

    def test_book_with_borrowings_cannot_be_deleted(self):
        sample_borrowing(self.user, self.book)
        with self.assertRaises(ProtectedError):
            self.book.delete()

    def test_user_with_borrowings_cannot_be_deleted(self):
        sample_borrowing(self.user, self.book)
        with self.assertRaises(ProtectedError):
            self.user.delete()

    def test_str(self):
        b = sample_borrowing(self.user, self.book)
        self.assertIn("u@test.com", str(b))

    def test_expected_return_before_borrow_date_violates_constraint(self):
        today = timezone.localdate()
        with self.assertRaises(IntegrityError), transaction.atomic():
            sample_borrowing(
                self.user, self.book, expected_return_date=today - timedelta(days=1)
            )

    def test_actual_return_before_borrow_date_violates_constraint(self):
        today = timezone.localdate()
        with self.assertRaises(IntegrityError), transaction.atomic():
            sample_borrowing(
                self.user, self.book, actual_return_date=today - timedelta(days=1)
            )


class UnauthenticatedBorrowingTests(APITestCase):
    def test_list_requires_auth(self):
        self.assertEqual(
            self.client.get(BORROWINGS_URL).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_create_requires_auth(self):
        self.assertEqual(
            self.client.post(BORROWINGS_URL, {}).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_return_requires_auth(self):
        self.assertEqual(
            self.client.post(return_url(1)).status_code,
            status.HTTP_401_UNAUTHORIZED,
        )


class BorrowingListDetailTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user("u1@test.com", "pass12345")
        self.other = User.objects.create_user("u2@test.com", "pass12345")
        self.admin = User.objects.create_user(
            "admin@test.com", "pass12345", is_staff=True
        )
        self.book = sample_book(inventory=10)
        self.active = sample_borrowing(self.user, self.book)
        self.returned = sample_borrowing(
            self.user, self.book, actual_return_date=timezone.localdate()
        )
        self.others = sample_borrowing(self.other, self.book)

    def test_user_sees_only_own_borrowings(self):
        self.client.force_authenticate(self.user)
        res = self.client.get(BORROWINGS_URL)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        ids = {item["id"] for item in res.data["results"]}
        self.assertEqual(ids, {self.active.id, self.returned.id})

    def test_user_cannot_use_user_id_to_see_others(self):
        self.client.force_authenticate(self.user)
        res = self.client.get(BORROWINGS_URL, {"user_id": self.other.id})
        ids = {item["id"] for item in res.data["results"]}
        self.assertNotIn(self.others.id, ids)
        self.assertEqual(ids, {self.active.id, self.returned.id})

    def test_filter_is_active_true(self):
        self.client.force_authenticate(self.user)
        res = self.client.get(BORROWINGS_URL, {"is_active": "true"})
        self.assertEqual([i["id"] for i in res.data["results"]], [self.active.id])

    def test_filter_is_active_false(self):
        self.client.force_authenticate(self.user)
        res = self.client.get(BORROWINGS_URL, {"is_active": "false"})
        self.assertEqual([i["id"] for i in res.data["results"]], [self.returned.id])

    def test_admin_sees_all_by_default(self):
        self.client.force_authenticate(self.admin)
        res = self.client.get(BORROWINGS_URL)
        self.assertEqual(res.data["count"], 3)

    def test_admin_filter_by_user_id(self):
        self.client.force_authenticate(self.admin)
        res = self.client.get(BORROWINGS_URL, {"user_id": self.other.id})
        self.assertEqual([i["id"] for i in res.data["results"]], [self.others.id])

    def test_admin_combines_user_id_and_is_active(self):
        self.client.force_authenticate(self.admin)
        res = self.client.get(
            BORROWINGS_URL, {"user_id": self.user.id, "is_active": "true"}
        )
        self.assertEqual([i["id"] for i in res.data["results"]], [self.active.id])

    def test_admin_invalid_user_id_ignored(self):
        self.client.force_authenticate(self.admin)
        res = self.client.get(BORROWINGS_URL, {"user_id": "abc"})
        self.assertEqual(res.data["count"], 3)

    def test_list_contains_detailed_book(self):
        self.client.force_authenticate(self.user)
        res = self.client.get(BORROWINGS_URL)
        book = res.data["results"][0]["book"]
        self.assertEqual(book["title"], "Dune")
        self.assertIn("daily_fee", book)

    def test_list_is_paginated(self):
        for _ in range(10):
            sample_borrowing(self.user, self.book)
        self.client.force_authenticate(self.user)
        res = self.client.get(BORROWINGS_URL)
        self.assertEqual(res.data["count"], 12)
        self.assertEqual(len(res.data["results"]), 10)
        res = self.client.get(BORROWINGS_URL, {"page": 2})
        self.assertEqual(len(res.data["results"]), 2)

    def test_detail_own_borrowing(self):
        self.client.force_authenticate(self.user)
        res = self.client.get(detail_url(self.active.id))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertTrue(res.data["is_active"])
        self.assertEqual(res.data["book"]["id"], self.book.id)

    def test_detail_of_other_user_is_404(self):
        self.client.force_authenticate(self.user)
        res = self.client.get(detail_url(self.others.id))
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

    def test_admin_can_see_any_detail(self):
        self.client.force_authenticate(self.admin)
        res = self.client.get(detail_url(self.others.id))
        self.assertEqual(res.status_code, status.HTTP_200_OK)


class CreateBorrowingTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user("u@test.com", "pass12345")
        self.client.force_authenticate(self.user)
        self.book = sample_book(inventory=2)
        self.future = timezone.localdate() + timedelta(days=5)

    def _payload(self, **overrides):
        data = {"book": self.book.id, "expected_return_date": str(self.future)}
        data.update(overrides)
        return data

    def test_create_borrowing(self):
        res = self.client.post(BORROWINGS_URL, self._payload())
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        borrowing = Borrowing.objects.get(id=res.data["id"])
        self.assertEqual(borrowing.user, self.user)
        self.assertEqual(borrowing.borrow_date, timezone.localdate())
        self.assertIsNone(borrowing.actual_return_date)

    def test_inventory_decreases(self):
        self.client.post(BORROWINGS_URL, self._payload())
        self.book.refresh_from_db()
        self.assertEqual(self.book.inventory, 1)

    def test_user_is_taken_from_request_not_payload(self):
        other = User.objects.create_user("o@test.com", "pass12345")
        res = self.client.post(BORROWINGS_URL, self._payload(user=other.id))
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Borrowing.objects.get(id=res.data["id"]).user, self.user)

    def test_cannot_borrow_when_inventory_zero(self):
        self.book.inventory = 0
        self.book.save()
        res = self.client.post(BORROWINGS_URL, self._payload())
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Borrowing.objects.count(), 0)
        self.book.refresh_from_db()
        self.assertEqual(self.book.inventory, 0)

    def test_last_copy_can_be_borrowed_then_no_more(self):
        self.book.inventory = 1
        self.book.save()
        first = self.client.post(BORROWINGS_URL, self._payload())
        second = self.client.post(BORROWINGS_URL, self._payload())
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(second.status_code, status.HTTP_400_BAD_REQUEST)

    def test_expected_return_date_in_past_rejected(self):
        past = timezone.localdate() - timedelta(days=1)
        res = self.client.post(
            BORROWINGS_URL, self._payload(expected_return_date=str(past))
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_nonexistent_book_rejected(self):
        res = self.client.post(BORROWINGS_URL, self._payload(book=9999))
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_missing_fields_rejected(self):
        res = self.client.post(BORROWINGS_URL, {})
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)


class ReturnBorrowingTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user("u@test.com", "pass12345")
        self.other = User.objects.create_user("o@test.com", "pass12345")
        self.admin = User.objects.create_user(
            "admin@test.com", "pass12345", is_staff=True
        )
        self.book = sample_book(inventory=1)
        self.borrowing = sample_borrowing(self.user, self.book)

    def test_return_sets_date_and_increases_inventory(self):
        self.client.force_authenticate(self.user)
        res = self.client.post(return_url(self.borrowing.id))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.borrowing.refresh_from_db()
        self.book.refresh_from_db()
        self.assertEqual(self.borrowing.actual_return_date, timezone.localdate())
        self.assertEqual(self.book.inventory, 2)
        self.assertFalse(res.data["is_active"])

    def test_cannot_return_twice(self):
        self.client.force_authenticate(self.user)
        self.client.post(return_url(self.borrowing.id))
        res = self.client.post(return_url(self.borrowing.id))
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.book.refresh_from_db()
        self.assertEqual(self.book.inventory, 2)

    def test_cannot_return_someone_elses_borrowing(self):
        self.client.force_authenticate(self.other)
        res = self.client.post(return_url(self.borrowing.id))
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)
        self.book.refresh_from_db()
        self.assertEqual(self.book.inventory, 1)

    def test_admin_can_return_any_borrowing(self):
        self.client.force_authenticate(self.admin)
        res = self.client.post(return_url(self.borrowing.id))
        self.assertEqual(res.status_code, status.HTTP_200_OK)

    def test_return_nonexistent_borrowing(self):
        self.client.force_authenticate(self.user)
        res = self.client.post(return_url(9999))
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

    def test_full_cycle_borrow_and_return(self):
        self.client.force_authenticate(self.other)
        self.book.inventory = 1
        self.book.save()
        payload = {
            "book": self.book.id,
            "expected_return_date": str(timezone.localdate() + timedelta(days=3)),
        }
        created = self.client.post(BORROWINGS_URL, payload)
        self.book.refresh_from_db()
        self.assertEqual(self.book.inventory, 0)
        self.client.post(return_url(created.data["id"]))
        self.book.refresh_from_db()
        self.assertEqual(self.book.inventory, 1)

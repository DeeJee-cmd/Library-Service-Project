from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from books.models import Book
from books.serializers import BookSerializer
from borrowings.models import Borrowing


class BorrowingSerializer(serializers.ModelSerializer):
    """Read serializer with detailed book info."""

    book = BookSerializer(read_only=True)
    is_active = serializers.BooleanField(read_only=True)

    class Meta:
        model = Borrowing
        fields = (
            "id",
            "borrow_date",
            "expected_return_date",
            "actual_return_date",
            "is_active",
            "book",
            "user",
        )
        read_only_fields = fields


class BorrowingCreateSerializer(serializers.ModelSerializer):
    book = serializers.PrimaryKeyRelatedField(queryset=Book.objects.all())

    class Meta:
        model = Borrowing
        fields = ("id", "borrow_date", "expected_return_date", "book")
        read_only_fields = ("id", "borrow_date")

    def validate_expected_return_date(self, value):
        if value < timezone.localdate():
            raise serializers.ValidationError(
                "Expected return date cannot be in the past."
            )
        return value

    def validate_book(self, book):
        if book.inventory < 1:
            raise serializers.ValidationError(
                "This book is not available right now (inventory is 0)."
            )
        return book

    def create(self, validated_data):
        with transaction.atomic():
            # Lock the row so two concurrent requests can't take the last copy.
            book = Book.objects.select_for_update().get(pk=validated_data["book"].pk)
            if book.inventory < 1:
                raise serializers.ValidationError(
                    {"book": "This book is not available right now (inventory is 0)."}
                )
            book.inventory -= 1
            book.save(update_fields=["inventory"])
            validated_data["book"] = book
            return Borrowing.objects.create(
                user=self.context["request"].user, **validated_data
            )

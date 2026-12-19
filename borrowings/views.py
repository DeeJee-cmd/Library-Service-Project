from django.db import transaction
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from books.models import Book
from borrowings.models import Borrowing
from borrowings.serializers import BorrowingCreateSerializer, BorrowingSerializer

TRUE_VALUES = ("1", "true", "yes")
FALSE_VALUES = ("0", "false", "no")


class BorrowingViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    permission_classes = (IsAuthenticated,)

    def get_queryset(self):
        queryset = Borrowing.objects.select_related("book", "user")
        user = self.request.user

        if not user.is_staff:
            queryset = queryset.filter(user=user)
        elif self.action == "list":
            user_id = self.request.query_params.get("user_id")
            if user_id and user_id.isdigit():
                queryset = queryset.filter(user_id=int(user_id))

        if self.action == "list":
            is_active = self.request.query_params.get("is_active", "").lower()
            if is_active in TRUE_VALUES:
                queryset = queryset.filter(actual_return_date__isnull=True)
            elif is_active in FALSE_VALUES:
                queryset = queryset.filter(actual_return_date__isnull=False)

        return queryset

    def get_serializer_class(self):
        if self.action == "create":
            return BorrowingCreateSerializer
        return BorrowingSerializer

    @extend_schema(
        parameters=[
            OpenApiParameter(
                "user_id",
                OpenApiTypes.INT,
                description="Admins only: show borrowings of this user.",
            ),
            OpenApiParameter(
                "is_active",
                OpenApiTypes.BOOL,
                description="true - not returned yet, false - already returned.",
            ),
        ]
    )
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(
        request=None,
        responses=BorrowingSerializer,
        description=(
            "Return a borrowed book: sets actual_return_date to today and "
            "increases the book inventory by 1. A borrowing can be returned only once."
        ),
    )
    @action(detail=True, methods=["post"], url_path="return")
    def return_borrowing(self, request, pk=None):
        with transaction.atomic():
            borrowing = self.get_object()
            borrowing = Borrowing.objects.select_for_update().get(pk=borrowing.pk)
            if borrowing.actual_return_date is not None:
                return Response(
                    {"detail": "This borrowing has already been returned."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            borrowing.actual_return_date = timezone.localdate()
            borrowing.save(update_fields=["actual_return_date"])
            book = Book.objects.select_for_update().get(pk=borrowing.book_id)
            book.inventory += 1
            book.save(update_fields=["inventory"])

        borrowing.refresh_from_db()
        return Response(BorrowingSerializer(borrowing).data, status=status.HTTP_200_OK)

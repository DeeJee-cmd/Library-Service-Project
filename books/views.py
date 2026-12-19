from django.db.models import ProtectedError
from rest_framework import status, viewsets
from rest_framework.response import Response

from books.models import Book
from books.permissions import IsAdminOrReadOnly
from books.serializers import BookSerializer


class BookViewSet(viewsets.ModelViewSet):
    queryset = Book.objects.all()
    serializer_class = BookSerializer
    permission_classes = (IsAdminOrReadOnly,)

    def destroy(self, request, *args, **kwargs):
        try:
            return super().destroy(request, *args, **kwargs)
        except ProtectedError:
            return Response(
                {
                    "detail": (
                        "This book cannot be deleted because it has borrowings "
                        "in the history. Set its inventory to 0 instead."
                    )
                },
                status=status.HTTP_409_CONFLICT,
            )

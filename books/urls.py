from rest_framework.routers import DefaultRouter
from django.urls import include, path

from books.views import BookViewSet

router = DefaultRouter()
router.register(r"books", BookViewSet, basename="books")

urlpatterns = [
    path("", include(router.urls)),
]

app_name = "books"

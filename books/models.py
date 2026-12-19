from django.core.validators import MinValueValidator

from django.db import models


class Book(models.Model):
    class CoverType(models.TextChoices):
        HARD = "HARD", "Hardcover"
        SOFT = "SOFT", "Softcover"

    title = models.CharField(max_length=225)
    author = models.CharField(max_length=225)
    cover = models.ImageField(max_length=4, choices=CoverType.choices)
    inventory = models.PositiveIntegerField(
        validators=[MinValueValidator(0)],
        help_text="Number of copies available in stock",
    )
    daily_fee = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        validators=[MinValueValidator(0)],
        help_text="Daily rental fee for the book",
    )

    class Meta:
        ordering = ["title"]

    def __str__(self):
        return f"{self.title} by {self.author} ({self.inventory}) in stock"

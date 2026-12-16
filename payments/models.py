from django.db import models

from borrowings.models import Borrowing


# Create your models here.
class Payment(models.Model):
    class StatusType(models.TextChoices):
        PENDING = "PENDING", "Pending"
        PAID = "PAID", "Paid"

    class TypeEnum(models.TextChoices):
        PAYMENT = "PAYMENT", "Payment"
        FINE = "FINE", "Fine"

    status = models.CharField(
        max_length=20, choices=StatusType.choices, default=StatusType.PENDING
    )
    type = models.CharField(
        max_length=20, choices=TypeEnum.choices, default=TypeEnum.PAYMENT
    )
    borrowing = models.ForeignKey(
        Borrowing, on_delete=models.CASCADE, related_name="payments"
    )
    session_url = models.URLField(max_length=500)
    session_id = models.CharField(max_length=255)
    money_to_pay = models.DecimalField(max_digits=8, decimal_places=2)

    def __str__(self):
        return f"Payment {self.id} ({self.status}) for Borrowing #{self.borrowing.id}"

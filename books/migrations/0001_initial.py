import django.core.validators
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
    ]

    operations = [
        migrations.CreateModel(
            name='Book',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('title', models.CharField(max_length=255)),
                ('author', models.CharField(max_length=255)),
                ('cover', models.CharField(choices=[('HARD', 'Hard'), ('SOFT', 'Soft')], max_length=4)),
                ('inventory', models.PositiveIntegerField(help_text='Number of copies of this book currently available.')),
                ('daily_fee', models.DecimalField(decimal_places=2, help_text='Daily borrowing fee in USD.', max_digits=8, validators=[django.core.validators.MinValueValidator(0)])),
            ],
            options={
                'ordering': ['title'],
            },
        ),
    ]

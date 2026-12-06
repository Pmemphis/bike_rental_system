import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models
from django.db.models import Q


class Migration(migrations.Migration):
    dependencies = [('rentals', '0003_bike_alter_rental_options_and_more')]

    operations = [
        migrations.AddField('rental', 'paid_at', models.DateTimeField(blank=True, null=True)),
        migrations.AddField('rental', 'payment_method', models.CharField(blank=True, choices=[('cash', 'Cash'), ('mpesa', 'M-Pesa'), ('card', 'Card'), ('other', 'Other')], max_length=20)),
        migrations.AddField('rental', 'payment_reference', models.CharField(blank=True, max_length=100)),
        migrations.AddConstraint('rental', models.UniqueConstraint(condition=Q(is_active=True), fields=('customer',), name='one_active_rental_per_customer')),
        migrations.AddConstraint('rental', models.UniqueConstraint(condition=Q(is_active=True), fields=('bike',), name='one_active_rental_per_bike')),
        migrations.CreateModel(
            name='BikeMaintenanceRecord',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('note', models.TextField()),
                ('reported_at', models.DateTimeField(default=django.utils.timezone.now)),
                ('resolved_at', models.DateTimeField(blank=True, null=True)),
                ('bike', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='maintenance_records', to='rentals.bike')),
                ('reported_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL)),
            ],
            options={'ordering': ['-reported_at']},
        ),
    ]

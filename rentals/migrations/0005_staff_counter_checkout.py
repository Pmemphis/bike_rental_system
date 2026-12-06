import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def map_existing_paid_rentals(apps, schema_editor):
    Rental = apps.get_model('rentals', 'Rental')
    Rental.objects.filter(is_paid=True).update(payment_status='paid')


class Migration(migrations.Migration):
    dependencies = [('rentals', '0004_rental_payment_tracking_and_active_constraints')]

    operations = [
        migrations.AlterField(
            model_name='rental', name='customer',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='rentals', to=settings.AUTH_USER_MODEL),
        ),
        migrations.AddField('rental', 'staff_workflow', models.BooleanField(default=False)),
        migrations.AddField('rental', 'rider_name', models.CharField(blank=True, max_length=120)),
        migrations.AddField('rental', 'rider_phone', models.CharField(blank=True, max_length=20)),
        migrations.AddField('rental', 'documents_received', models.TextField(blank=True)),
        migrations.AddField('rental', 'documents_returned_at', models.DateTimeField(blank=True, null=True)),
        migrations.AddField('rental', 'discount_amount', models.DecimalField(decimal_places=2, default=0, max_digits=10)),
        migrations.AddField('rental', 'payment_status', models.CharField(choices=[('due', 'Due'), ('pending', 'STK pending'), ('paid', 'Paid'), ('failed', 'Payment failed'), ('waived', 'Waived')], default='due', max_length=12)),
        migrations.AddField('rental', 'payment_phone', models.CharField(blank=True, max_length=20)),
        migrations.AddField('rental', 'mpesa_checkout_request_id', models.CharField(blank=True, db_index=True, max_length=100)),
        migrations.AddField('rental', 'mpesa_merchant_request_id', models.CharField(blank=True, max_length=100)),
        migrations.AddField('rental', 'mpesa_result_desc', models.CharField(blank=True, max_length=255)),
        migrations.RunPython(map_existing_paid_rentals, migrations.RunPython.noop),
    ]

from django.db import models
from django.db.models import Q
from django.contrib.auth.models import User
from django.utils import timezone
from decimal import Decimal, ROUND_HALF_UP
import math

class Bike(models.Model):
    """Tracks individual physical bicycles in the fleet."""
    bike_number = models.CharField(max_length=10, unique=True, help_text="e.g., BK-001")
    is_available = models.BooleanField(default=True, help_text="Is the bike currently at the station?")
    needs_maintenance = models.BooleanField(default=False, help_text="Check this to remove bike from public view")

    def __str__(self):
        status = "🔧 Maintenance" if self.needs_maintenance else ("✅ Ready" if self.is_available else "🚲 In Use")
        return f"Bike {self.bike_number} [{status}]"

class Rental(models.Model):
    """Handles the full lifecycle of a student's ride."""
    customer = models.ForeignKey(User, on_delete=models.CASCADE, related_name='rentals')
    bike = models.ForeignKey(Bike, on_delete=models.SET_NULL, null=True, blank=True)
    
    # Identity Verification Fields
    national_id = models.CharField(max_length=20)
    registration_number = models.CharField(max_length=50)
    # The live photo captured via webcam
    student_photo = models.ImageField(upload_to='rental_photos/%Y/%m/%d/', null=True, blank=True)

    # Timing and Billing
    start_time = models.DateTimeField(default=timezone.now)
    end_time = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    total_cost = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    is_paid = models.BooleanField(default=False)
    paid_at = models.DateTimeField(null=True, blank=True)
    payment_method = models.CharField(max_length=20, blank=True, choices=[('cash', 'Cash'), ('mpesa', 'M-Pesa'), ('card', 'Card'), ('other', 'Other')])
    payment_reference = models.CharField(max_length=100, blank=True)

    class Meta:
        ordering = ['-start_time']
        constraints = [
            models.UniqueConstraint(fields=['customer'], condition=Q(is_active=True), name='one_active_rental_per_customer'),
            models.UniqueConstraint(fields=['bike'], condition=Q(is_active=True), name='one_active_rental_per_bike'),
        ]

    def calculate_duration(self):
        """Returns duration in minutes."""
        if self.end_time:
            diff = self.end_time - self.start_time
            return max(1, math.ceil(diff.total_seconds() / 60))
        return 0

    def calculate_cost(self):
        """Calculates cost based on KES 70 per hour (pro-rated)."""
        duration_minutes = self.calculate_duration()
        # Rate: 70 / 60 per minute
        cost = (Decimal(duration_minutes) * Decimal('70') / Decimal('60')).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        return max(Decimal('10.00'), cost)  # Minimum charge of 10 KES

    def __str__(self):
        return f"{self.customer.username} - {self.bike.bike_number if self.bike else 'No Bike'}"

class UserProfile(models.Model):
    """Extends the User model for extra student-specific data."""
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    phone_number = models.CharField(max_length=15, blank=True)
    total_rides = models.PositiveIntegerField(default=0)

    def __str__(self):
        return self.user.username


class BikeMaintenanceRecord(models.Model):
    bike = models.ForeignKey(Bike, on_delete=models.CASCADE, related_name='maintenance_records')
    note = models.TextField()
    reported_at = models.DateTimeField(default=timezone.now)
    resolved_at = models.DateTimeField(null=True, blank=True)
    reported_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        ordering = ['-reported_at']

    def __str__(self):
        state = 'Resolved' if self.resolved_at else 'Open'
        return f'{self.bike.bike_number} - {state} ({self.reported_at:%Y-%m-%d})'

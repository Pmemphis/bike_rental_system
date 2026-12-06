import base64
from io import BytesIO
from PIL import Image
from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone
from datetime import timedelta
from .models import Bike, Rental, UserProfile


class RentalFlowTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='student', password='safe-password-123')
        self.bike = Bike.objects.create(bike_number='BK-001')
        self.client.force_login(self.user)

    @staticmethod
    def image_data_url():
        buffer = BytesIO()
        Image.new('RGB', (2, 2), 'white').save(buffer, format='JPEG')
        return 'data:image/jpeg;base64,' + base64.b64encode(buffer.getvalue()).decode('ascii')

    def test_start_ride_assigns_bike_and_saves_identity(self):
        response = self.client.post('/', {
            'action': 'start', 'national_id': '12345678', 'reg_number': 'S13/123/24',
            'captured_image': self.image_data_url(),
        })
        rental = Rental.objects.get(customer=self.user)
        self.bike.refresh_from_db()
        self.assertEqual(response.status_code, 302)
        self.assertEqual(rental.bike, self.bike)
        self.assertTrue(rental.is_active)
        self.assertFalse(self.bike.is_available)
        self.assertTrue(rental.student_photo)

    def test_start_rejects_invalid_photo(self):
        self.client.post('/', {'action': 'start', 'national_id': '123', 'reg_number': 'S1',
                               'captured_image': 'data:image/jpeg;base64,bad'})
        self.assertFalse(Rental.objects.exists())
        self.bike.refresh_from_db()
        self.assertTrue(self.bike.is_available)

    def test_start_rejects_missing_identity(self):
        self.client.post('/', {'action': 'start', 'national_id': '', 'reg_number': ''})
        self.assertFalse(Rental.objects.exists())

    def test_stop_calculates_cost_updates_profile_and_preserves_maintenance(self):
        self.bike.needs_maintenance = True
        self.bike.is_available = False
        self.bike.save()
        rental = Rental.objects.create(customer=self.user, bike=self.bike,
            national_id='123', registration_number='S1', start_time=timezone.now() - timedelta(hours=1))
        response = self.client.post('/', {'action': 'stop'})
        rental.refresh_from_db()
        self.bike.refresh_from_db()
        self.assertRedirects(response, f'/receipt/{rental.pk}/')
        self.assertFalse(rental.is_active)
        self.assertEqual(str(rental.total_cost), '71.17')
        self.assertFalse(self.bike.is_available)
        self.assertEqual(UserProfile.objects.get(user=self.user).total_rides, 1)

    def test_receipt_is_private_to_owner(self):
        other = User.objects.create_user(username='other', password='safe-password-123')
        rental = Rental.objects.create(customer=other, national_id='123', registration_number='S2', is_active=False)
        response = self.client.get(f'/receipt/{rental.pk}/')
        self.assertEqual(response.status_code, 404)

    def test_cost_has_minimum_and_rounds_to_cents(self):
        rental = Rental(customer=self.user, national_id='123', registration_number='S3',
                        start_time=timezone.now(), end_time=timezone.now() + timedelta(seconds=1))
        self.assertEqual(str(rental.calculate_cost()), '10.00')
        rental.end_time = rental.start_time + timedelta(minutes=61)
        self.assertEqual(str(rental.calculate_cost()), '71.17')

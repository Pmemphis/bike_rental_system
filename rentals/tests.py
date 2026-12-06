import json
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from .models import Bike, Rental


class StaffCounterWorkflowTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user(username='counter', password='safe-password-123', is_staff=True)
        self.bike = Bike.objects.create(bike_number='BK-001')
        self.client.force_login(self.staff)

    def checkout(self):
        response = self.client.post('/checkout/', {
            'rider_name': 'Amina Example', 'rider_phone': '0712345678',
            'bike': self.bike.pk, 'national_id': '12345678',
            'registration_number': 'S13/123/24', 'documents_received': 'National ID, student card',
        })
        return response, Rental.objects.get(rider_name='Amina Example')

    def test_staff_checkout_records_documents_and_departure(self):
        response, rental = self.checkout()
        self.bike.refresh_from_db()
        self.assertEqual(response.status_code, 302)
        self.assertTrue(rental.staff_workflow)
        self.assertIsNone(rental.customer)
        self.assertIsNotNone(rental.start_time)
        self.assertEqual(rental.documents_received, 'National ID, student card')
        self.assertFalse(self.bike.is_available)

    def test_non_staff_cannot_use_counter(self):
        customer = User.objects.create_user(username='customer', password='safe-password-123')
        self.client.force_login(customer)
        response = self.client.get('/')
        self.assertEqual(response.status_code, 302)
        self.assertIn('/login/', response.url)

    def test_return_records_time_and_gross_fee(self):
        _, rental = self.checkout()
        rental.start_time = timezone.now() - timedelta(hours=2)
        rental.save(update_fields=['start_time'])
        response = self.client.post(f'/rentals/{rental.pk}/return/')
        rental.refresh_from_db()
        self.bike.refresh_from_db()
        self.assertEqual(response.status_code, 302)
        self.assertFalse(rental.is_active)
        self.assertIsNotNone(rental.end_time)
        self.assertEqual(rental.total_cost, rental.calculate_cost())
        self.assertTrue(self.bike.is_available)

    def test_discount_is_recorded_and_amount_due_is_shown(self):
        _, rental = self.checkout()
        rental.is_active = False
        rental.end_time = timezone.now()
        rental.total_cost = Decimal('100')
        rental.save()
        self.client.post(f'/rentals/{rental.pk}/payment/', {
            'amount_to_pay': '75', 'payment_phone': '0712345678', 'action': 'save_discount',
        })
        rental.refresh_from_db()
        self.assertEqual(rental.discount_amount, Decimal('25'))
        self.assertEqual(rental.amount_due, Decimal('75'))
        self.assertEqual(rental.payment_status, 'due')

    @patch('rentals.views.initiate_stk_push')
    def test_stk_callback_marks_matching_amount_paid(self, mock_push):
        _, rental = self.checkout()
        rental.is_active = False
        rental.end_time = timezone.now()
        rental.total_cost = Decimal('100')
        rental.save()
        mock_push.return_value = {
            'ResponseCode': '0', 'CheckoutRequestID': 'ws_CO_123',
            'MerchantRequestID': 'merchant-123', 'CustomerMessage': 'Prompt sent',
        }
        self.client.post(f'/rentals/{rental.pk}/payment/', {
            'amount_to_pay': '80', 'payment_phone': '0712345678', 'action': 'send_stk',
        })
        rental.refresh_from_db()
        self.assertEqual(rental.payment_status, 'pending')
        self.client.post('/payments/mpesa/callback/', data=json.dumps({
            'Body': {'stkCallback': {
                'CheckoutRequestID': 'ws_CO_123', 'ResultCode': 0, 'ResultDesc': 'Success',
                'CallbackMetadata': {'Item': [
                    {'Name': 'Amount', 'Value': 80},
                    {'Name': 'MpesaReceiptNumber', 'Value': 'QWE123ABC'},
                ]},
            }},
        }), content_type='application/json')
        rental.refresh_from_db()
        self.assertEqual(rental.payment_status, 'paid')
        self.assertTrue(rental.is_paid)
        self.assertEqual(rental.payment_reference, 'QWE123ABC')

    def test_documents_cannot_be_returned_before_payment(self):
        _, rental = self.checkout()
        rental.is_active = False
        rental.end_time = timezone.now()
        rental.total_cost = Decimal('100')
        rental.save()
        self.client.post(f'/rentals/{rental.pk}/finish/')
        rental.refresh_from_db()
        self.assertIsNone(rental.documents_returned_at)

    def test_zero_balance_full_discount_allows_close(self):
        _, rental = self.checkout()
        rental.is_active = False
        rental.end_time = timezone.now()
        rental.total_cost = Decimal('100')
        rental.save()
        self.client.post(f'/rentals/{rental.pk}/payment/', {
            'amount_to_pay': '0', 'payment_phone': '', 'action': 'save_discount',
        })
        rental.refresh_from_db()
        self.assertEqual(rental.payment_status, 'waived')
        self.client.post(f'/rentals/{rental.pk}/finish/')
        rental.refresh_from_db()
        self.assertIsNotNone(rental.documents_returned_at)

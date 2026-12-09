import json
import mimetypes

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import user_passes_test
from django.db import IntegrityError, OperationalError, transaction
from django.db.models import Sum
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

from .forms import AdminBikeForm, DiscountForm, StaffAccountCreationForm, StaffCheckoutForm
from .models import Bike, Rental
from .mpesa import MpesaError, initiate_stk_push

User = get_user_model()


@staff_member_required(login_url='login')
def work_dashboard(request):
    active_rentals = Rental.objects.filter(
        staff_workflow=True, is_active=True,
    ).select_related('bike').order_by('start_time')
    awaiting_close = list(Rental.objects.filter(
        staff_workflow=True,
        is_active=False,
        end_time__isnull=False,
        documents_returned_at__isnull=True,
    ).select_related('bike').order_by('-end_time'))
    for rental in awaiting_close:
        rental.payment_form = DiscountForm(initial={
            'amount_to_pay': rental.amount_due,
            'payment_phone': rental.payment_phone or rental.rider_phone,
        })
    return render(request, 'rentals/staff_dashboard.html', {
        'checkout_form': StaffCheckoutForm(),
        'active_rentals': active_rentals,
        'awaiting_close': awaiting_close,
        'available_bikes_count': Bike.objects.filter(is_available=True, needs_maintenance=False).count(),
    })


@user_passes_test(lambda user: user.is_authenticated and user.is_superuser, login_url='login')
def manager_portal(request):
    today = timezone.localdate()
    completed_today = Rental.objects.filter(staff_workflow=True, end_time__date=today)
    paid_today = completed_today.filter(payment_status='paid').aggregate(
        gross=Sum('total_cost'), discounts=Sum('discount_amount'),
    )
    fleet = Bike.objects.all().order_by('bike_number')
    active_bike_ids = set(Rental.objects.filter(staff_workflow=True, is_active=True).values_list('bike_id', flat=True))
    rentals = Rental.objects.filter(staff_workflow=True).select_related('bike').order_by('-start_time')[:50]
    staff_accounts = User.objects.filter(is_staff=True, is_superuser=False).order_by('username')
    return render(request, 'rentals/manager_portal.html', {
        'bike_form': AdminBikeForm(),
        'staff_form': StaffAccountCreationForm(),
        'staff_accounts': staff_accounts,
        'fleet': fleet,
        'active_bike_ids': active_bike_ids,
        'rentals': rentals,
        'bike_count': fleet.count(),
        'available_count': fleet.filter(is_available=True, needs_maintenance=False).count(),
        'active_count': Rental.objects.filter(staff_workflow=True, is_active=True).count(),
        'today_rental_count': completed_today.count(),
        'today_gross': completed_today.aggregate(total=Sum('total_cost'))['total'] or 0,
        'today_collected': (paid_today['gross'] or 0) - (paid_today['discounts'] or 0),
    })


@user_passes_test(lambda user: user.is_authenticated and user.is_superuser, login_url='login')
def manager_create_staff(request):
    if request.method != 'POST':
        return redirect('manager_portal')
    form = StaffAccountCreationForm(request.POST)
    if form.is_valid():
        staff_user = form.save(commit=False)
        staff_user.is_staff = True
        staff_user.is_active = True
        staff_user.save()
        messages.success(request, f'Staff account “{staff_user.username}” created and ready to sign in.')
    else:
        for field, errors in form.errors.items():
            label = form.fields[field].label if field in form.fields else 'Staff account'
            for error in errors:
                messages.error(request, f'{label}: {error}')
    return redirect('manager_portal')


@user_passes_test(lambda user: user.is_authenticated and user.is_superuser, login_url='login')
def manager_set_staff_active(request, user_id):
    if request.method != 'POST':
        return redirect('manager_portal')
    if request.user.pk == user_id:
        messages.error(request, 'You cannot suspend your own account.')
        return redirect('manager_portal')
    staff_user = get_object_or_404(User, pk=user_id, is_staff=True, is_superuser=False)
    action = request.POST.get('action')
    if action == 'suspend':
        staff_user.is_active = False
        staff_user.save(update_fields=['is_active'])
        messages.success(request, f'Account “{staff_user.username}” suspended. They can no longer sign in.')
    elif action == 'reactivate':
        staff_user.is_active = True
        staff_user.save(update_fields=['is_active'])
        messages.success(request, f'Account “{staff_user.username}” reactivated.')
    else:
        messages.error(request, 'Unknown staff account action.')
    return redirect('manager_portal')


@user_passes_test(lambda user: user.is_authenticated and user.is_superuser, login_url='login')
def manager_add_bike(request):
    if request.method == 'POST':
        form = AdminBikeForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Bike added to the fleet.')
            return redirect('manager_portal')
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error)
    return redirect('manager_portal')


@user_passes_test(lambda user: user.is_authenticated and user.is_superuser, login_url='login')
def manager_set_maintenance(request, bike_id):
    if request.method != 'POST':
        return redirect('manager_portal')
    with transaction.atomic():
        bike = Bike.objects.select_for_update().filter(pk=bike_id).first()
        if not bike:
            messages.error(request, 'Bike not found.')
            return redirect('manager_portal')
        action = request.POST.get('action')
        if action == 'mark' and Rental.objects.filter(bike=bike, staff_workflow=True, is_active=True).exists():
            messages.error(request, 'A bike in use cannot be marked for maintenance.')
        elif action in ('mark', 'clear'):
            bike.needs_maintenance = action == 'mark'
            if action == 'mark':
                bike.is_available = False
            else:
                bike.is_available = True
            bike.save(update_fields=['needs_maintenance', 'is_available'])
            messages.success(request, f'Bike {bike.bike_number} maintenance status updated.')
        else:
            messages.error(request, 'Unknown maintenance action.')
    return redirect('manager_portal')


@staff_member_required(login_url='login')
def staff_checkout(request):
    if request.method != 'POST':
        return redirect('dashboard')
    form = StaffCheckoutForm(request.POST)
    if not form.is_valid():
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error)
        return redirect('dashboard')
    try:
        with transaction.atomic():
            bike = Bike.objects.select_for_update().get(pk=form.cleaned_data['bike'].pk)
            if not bike.is_available or bike.needs_maintenance:
                messages.error(request, 'That bike is no longer available. Select another bike.')
                return redirect('dashboard')
            rental = form.save(commit=False)
            rental.customer = None
            rental.bike = bike
            rental.staff_workflow = True
            rental.start_time = timezone.now()
            rental.is_active = True
            rental.total_cost = 0
            rental.save()
            bike.is_available = False
            bike.save(update_fields=['is_available'])
        messages.success(request, f'{rental.rider_name} checked out Bike {bike.bike_number}. Departure time recorded.')
    except (Bike.DoesNotExist, IntegrityError, OperationalError):
        messages.error(request, 'The bike could not be checked out. Refresh and try again.')
    return redirect('dashboard')


@staff_member_required(login_url='login')
def staff_return_bike(request, rental_id):
    if request.method != 'POST':
        return redirect('dashboard')
    with transaction.atomic():
        rental = Rental.objects.select_for_update().filter(
            pk=rental_id, staff_workflow=True, is_active=True,
        ).first()
        if not rental:
            messages.error(request, 'This rental is not currently checked out.')
            return redirect('dashboard')
        rental.end_time = timezone.now()
        rental.is_active = False
        rental.total_cost = rental.calculate_cost()
        rental.discount_amount = 0
        rental.payment_status = 'due'
        rental.save(update_fields=['end_time', 'is_active', 'total_cost', 'discount_amount', 'payment_status'])
        if rental.bike_id:
            bike = Bike.objects.select_for_update().get(pk=rental.bike_id)
            bike.is_available = not bike.needs_maintenance
            bike.save(update_fields=['is_available'])
    messages.success(request, f'Return time recorded. Gross fee: KES {rental.total_cost}. Apply any discount and collect payment.')
    return redirect('dashboard')


@staff_member_required(login_url='login')
def staff_payment(request, rental_id):
    rental = get_object_or_404(
        Rental, pk=rental_id, staff_workflow=True, is_active=False,
        documents_returned_at__isnull=True,
    )
    if request.method != 'POST':
        return redirect('dashboard')
    if rental.payment_status in ('paid', 'waived'):
        messages.error(request, 'Payment is already settled. Return the documents to finish this rental.')
        return redirect('dashboard')

    form = DiscountForm(request.POST)
    action = request.POST.get('action')
    if form.is_valid():
        amount_to_pay = form.cleaned_data['amount_to_pay']
        phone = form.cleaned_data['payment_phone'] or rental.rider_phone
        if amount_to_pay > rental.total_cost:
            form.add_error('amount_to_pay', 'Amount to pay cannot exceed the gross fee.')
        elif action not in ('save_discount', 'send_stk', 'record_cash'):
            form.add_error(None, 'Choose save amount, record cash, or send the STK prompt.')
        elif action == 'send_stk' and not phone:
            form.add_error('payment_phone', 'Enter the customer’s M-Pesa phone number.')
        elif rental.payment_status == 'pending':
            form.add_error(None, 'An STK request is pending. Wait for the customer’s response before changing the amount or retrying.')
        else:
            previous_status = rental.payment_status
            previous_discount = rental.discount_amount
            previous_phone = rental.payment_phone
            rental.discount_amount = rental.total_cost - amount_to_pay
            rental.payment_phone = phone
            record_cash = action == 'record_cash' and rental.amount_due > 0
            send_push = action == 'send_stk' and rental.amount_due > 0
            rental.is_paid = rental.amount_due == 0 or record_cash
            rental.payment_status = 'pending' if send_push else ('paid' if record_cash else ('waived' if rental.amount_due == 0 else 'due'))
            rental.paid_at = timezone.now() if rental.is_paid else None
            rental.payment_method = 'cash' if record_cash else ''
            rental.payment_reference = ''
            rental.mpesa_result_desc = ('Sending STK prompt.' if send_push else
                                        'Full discount; no payment due.' if rental.is_paid else '')
            # Compare-and-set prevents two counter staff from sending duplicate prompts.
            updated = Rental.objects.filter(
                pk=rental.pk, payment_status=previous_status,
                discount_amount=previous_discount, payment_phone=previous_phone,
            ).update(
                discount_amount=rental.discount_amount,
                payment_phone=rental.payment_phone,
                payment_status=rental.payment_status,
                is_paid=rental.is_paid,
                paid_at=rental.paid_at,
                payment_method=rental.payment_method,
                payment_reference=rental.payment_reference,
                mpesa_result_desc=rental.mpesa_result_desc,
            )
            if updated != 1:
                messages.error(request, 'This rental changed while you were updating it. Refresh and try again.')
                return redirect('dashboard')
            rental.refresh_from_db()
            if send_push:
                try:
                    response = initiate_stk_push(phone, int(rental.amount_due), rental.pk)
                except MpesaError as exc:
                    rental.payment_status = 'failed'
                    rental.mpesa_result_desc = str(exc)[:255]
                    rental.save(update_fields=['payment_status', 'mpesa_result_desc'])
                    messages.error(request, str(exc))
                else:
                    rental.payment_status = 'pending'
                    rental.mpesa_checkout_request_id = response['CheckoutRequestID']
                    rental.mpesa_merchant_request_id = response.get('MerchantRequestID', '')
                    rental.mpesa_result_desc = response.get(
                        'CustomerMessage', 'STK prompt sent. Ask the customer to approve it on their phone.'
                    )[:255]
                    rental.save(update_fields=[
                        'payment_status', 'mpesa_checkout_request_id',
                        'mpesa_merchant_request_id', 'mpesa_result_desc',
                    ])
                    messages.success(request, 'STK prompt sent. The customer must approve it on their phone.')
            elif record_cash:
                messages.success(request, f'Cash payment of KES {amount_to_pay} recorded. Return the held documents to finish the rental.')
            else:
                messages.success(request, 'Amount saved. The discount is shown next to the gross fee.')
            return redirect('dashboard')

    for errors in form.errors.values():
        for error in errors:
            messages.error(request, error)
    return redirect('dashboard')


@staff_member_required(login_url='login')
def staff_finish_rental(request, rental_id):
    if request.method != 'POST':
        return redirect('dashboard')
    with transaction.atomic():
        rental = Rental.objects.select_for_update().filter(
            pk=rental_id, staff_workflow=True, is_active=False,
            documents_returned_at__isnull=True,
        ).first()
        if not rental:
            messages.error(request, 'This rental is already closed or was not found.')
            return redirect('dashboard')
        if rental.payment_status not in ('paid', 'waived'):
            messages.error(request, 'Collect the fee or apply a full discount before returning the documents.')
            return redirect('dashboard')
        rental.documents_returned_at = timezone.now()
        rental.save(update_fields=['documents_returned_at'])
    messages.success(request, f'Documents recorded as returned to {rental.rider_name}. Rental closed.')
    return redirect('dashboard')


@csrf_exempt
def mpesa_callback(request):
    if request.method != 'POST':
        return JsonResponse({'ResultCode': 1, 'ResultDesc': 'POST required'}, status=405)
    try:
        payload = json.loads(request.body)
        callback = payload['Body']['stkCallback']
        checkout_id = callback['CheckoutRequestID']
    except (json.JSONDecodeError, KeyError, TypeError):
        return JsonResponse({'ResultCode': 1, 'ResultDesc': 'Invalid callback'})

    with transaction.atomic():
        rental = Rental.objects.select_for_update().filter(
            staff_workflow=True, mpesa_checkout_request_id=checkout_id,
        ).first()
        if rental and rental.payment_status not in ('paid', 'waived'):
            try:
                result_code = int(callback.get('ResultCode'))
            except (TypeError, ValueError):
                result_code = None
            rental.mpesa_result_desc = str(callback.get('ResultDesc', ''))[:255]
            if result_code == 0 and rental.payment_status == 'pending':
                metadata_block = callback.get('CallbackMetadata') or {}
                items = metadata_block.get('Item', []) if isinstance(metadata_block, dict) else []
                if not isinstance(items, list):
                    items = []
                metadata = {item.get('Name'): item.get('Value') for item in items if isinstance(item, dict)}
                try:
                    paid_amount = int(metadata['Amount'])
                    receipt = str(metadata['MpesaReceiptNumber'])
                except (KeyError, TypeError, ValueError):
                    rental.payment_status = 'failed'
                    rental.mpesa_result_desc = 'Successful callback was missing amount or receipt details.'
                else:
                    if paid_amount == int(rental.amount_due):
                        rental.payment_status = 'paid'
                        rental.is_paid = True
                        rental.paid_at = timezone.now()
                        rental.payment_method = 'mpesa'
                        rental.payment_reference = receipt[:100]
                    else:
                        rental.payment_status = 'failed'
                        rental.mpesa_result_desc = 'Callback amount did not match the rental amount due.'
            elif result_code not in (0, None):
                rental.payment_status = 'failed'
            rental.save(update_fields=[
                'payment_status', 'is_paid', 'paid_at', 'payment_method',
                'payment_reference', 'mpesa_result_desc',
            ])
    return JsonResponse({'ResultCode': 0, 'ResultDesc': 'Callback received'})


@staff_member_required(login_url='login')
def rental_photo(request, rental_id):
    rental = get_object_or_404(Rental, pk=rental_id)
    if not rental.student_photo:
        raise Http404
    content_type = mimetypes.guess_type(rental.student_photo.name)[0] or 'application/octet-stream'
    return FileResponse(rental.student_photo.open('rb'), content_type=content_type)

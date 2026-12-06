import base64
import binascii
import re
import mimetypes
from io import BytesIO
from PIL import Image, UnidentifiedImageError
from django.shortcuts import render, redirect, get_object_or_404
from django.http import FileResponse, Http404
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth import login
from django.contrib import messages
from django.utils import timezone
from django.db import IntegrityError, OperationalError, transaction
from django.db.models import Sum, F, ExpressionWrapper, fields, Q, Count
from django.core.files.base import ContentFile
from django.contrib.auth.models import User
from .models import Rental, Bike, UserProfile

# --- 1. REGISTRATION & SECURITY ---
def register(request):
    if request.method == 'POST':
        form = UserCreationForm(request.POST)
        t_and_c = request.POST.get('terms_accepted') # Checkbox from HTML
        
        if form.is_valid():
            if not t_and_c:
                messages.error(request, "You must agree to the Terms and Conditions to register.")
            else:
                user = form.save()
                # Create the UserProfile automatically upon registration
                UserProfile.objects.get_or_create(user=user)
                login(request, user)
                return redirect('dashboard')
    else:
        form = UserCreationForm()
    return render(request, 'rentals/register.html', {'form': form})


# --- 2. MAIN DASHBOARD (Start/Stop Ride) ---
@login_required
def dashboard(request):
    # Get current user's active ride
    active_rental = Rental.objects.filter(customer=request.user, is_active=True).first()
    
    # Inventory Logic from the Bike Model
    available_bikes = Bike.objects.filter(is_available=True, needs_maintenance=False)
    bikes_remaining = available_bikes.count()
    
    # Recent ride for receipt shortcut
    last_rental = Rental.objects.filter(customer=request.user, is_active=False).order_by('-end_time').first()

    if request.method == "POST":
        action = request.POST.get('action')

        # START RIDE LOGIC
        if action == "start" and not active_rental:
            national_id = request.POST.get('national_id', '').strip()
            registration_number = request.POST.get('reg_number', '').strip()
            image_data = request.POST.get('captured_image', '')
            photo_file = None
            if not national_id or not registration_number or len(national_id) > 20 or len(registration_number) > 50:
                messages.error(request, "Enter a National ID (up to 20 characters) and registration number (up to 50 characters).")
                return redirect('dashboard')
            if not image_data:
                messages.error(request, "Capture a verification photo before starting a ride.")
                return redirect('dashboard')
            if image_data:
                match = re.fullmatch(r'data:image/(jpeg|png|webp);base64,([A-Za-z0-9+/=]+)', image_data)
                try:
                    if not match or len(image_data) > 7_000_000:
                        raise ValueError
                    photo_bytes = base64.b64decode(match.group(2), validate=True)
                    if not photo_bytes or len(photo_bytes) > 5 * 1024 * 1024:
                        raise ValueError
                    with Image.open(BytesIO(photo_bytes)) as image:
                        expected_format = {'jpeg': 'JPEG', 'png': 'PNG', 'webp': 'WEBP'}[match.group(1)]
                        if image.format != expected_format or image.width > 4000 or image.height > 4000:
                            raise ValueError
                        image.verify()
                except (ValueError, binascii.Error, UnidentifiedImageError, Image.DecompressionBombError, OSError):
                    messages.error(request, "Photo must be a valid JPEG, PNG, or WebP image under 5 MB.")
                    return redirect('dashboard')
                ext = {'jpeg': 'jpg', 'png': 'png', 'webp': 'webp'}[match.group(1)]
                photo_file = ContentFile(photo_bytes, name=f"id_{request.user.id}_{timezone.now():%Y%m%d%H%M%S}.{ext}")
            try:
                with transaction.atomic():
                    selected_bike = Bike.objects.select_for_update().filter(is_available=True, needs_maintenance=False).order_by('pk').first()
                    if selected_bike is None:
                        messages.error(request, "Sorry, no bikes available at the moment!")
                        return redirect('dashboard')
                    Rental.objects.create(customer=request.user, bike=selected_bike,
                        national_id=national_id, registration_number=registration_number,
                        student_photo=photo_file, start_time=timezone.now(), is_active=True)
                    selected_bike.is_available = False
                    selected_bike.save(update_fields=['is_available'])
                messages.success(request, f"Ride started with Bike {selected_bike.bike_number}!")
            except (IntegrityError, OperationalError):
                messages.error(request, "A ride is already active for your account or the selected bike. Refresh and try again.")

        # STOP RIDE LOGIC
        elif action == "stop" and active_rental:
            with transaction.atomic():
                active_rental = Rental.objects.select_for_update().filter(
                    pk=active_rental.pk, customer=request.user, is_active=True
                ).first()
                if active_rental:
                    active_rental.end_time = timezone.now()
                    active_rental.is_active = False
                    active_rental.total_cost = active_rental.calculate_cost()
                    active_rental.save(update_fields=['end_time', 'is_active', 'total_cost'])
                    if active_rental.bike:
                        active_rental.bike.is_available = not active_rental.bike.needs_maintenance
                        active_rental.bike.save(update_fields=['is_available'])
                    profile, _ = UserProfile.objects.get_or_create(user=request.user)
                    profile.total_rides += 1
                    profile.save(update_fields=['total_rides'])
            if active_rental:
                return redirect('receipt', rental_id=active_rental.pk)

        return redirect('dashboard')

    return render(request, 'rentals/dashboard.html', {
        'active_rental': active_rental, 
        'last_rental': last_rental,
        'available_bikes_count': bikes_remaining
    })


# --- 3. STUDENT PROFILE & HISTORY ---
@login_required
def profile(request):
    ride_history = Rental.objects.filter(customer=request.user, is_active=False).order_by('-end_time')
    totals = ride_history.aggregate(
        paid=Sum('total_cost', filter=Q(is_paid=True)),
        outstanding=Sum('total_cost', filter=Q(is_paid=False)),
    )
    total_spent = totals['paid'] or 0
    
    return render(request, 'rentals/profile.html', {
        'ride_history': ride_history,
        'total_spent': total_spent,
        'outstanding_total': totals['outstanding'] or 0,
    })


# --- 4. DIGITAL RECEIPT ---
@login_required
def receipt(request, rental_id):
    # Security: Ensure students can ONLY see their own receipts
    rental = get_object_or_404(Rental, id=rental_id, customer=request.user)
    return render(request, 'rentals/receipt.html', {'rental': rental})


@login_required
def rental_photo(request, rental_id):
    rental = get_object_or_404(Rental, pk=rental_id)
    if rental.customer_id != request.user.id and not request.user.is_staff:
        raise Http404
    if not rental.student_photo:
        raise Http404
    content_type = mimetypes.guess_type(rental.student_photo.name)[0] or 'application/octet-stream'
    return FileResponse(rental.student_photo.open('rb'), content_type=content_type)


# --- 5. MONTHLY LEADERBOARD ---
@login_required
def leaderboard(request):
    now = timezone.now()
    # Ranks by total time spent riding this month
    top_riders = User.objects.annotate(
        total_time=Sum(
            ExpressionWrapper(
                F('rentals__end_time') - F('rentals__start_time'),
                output_field=fields.DurationField()
            ),
            filter=Q(rentals__start_time__month=now.month, rentals__is_active=False)
        )
    ).filter(total_time__isnull=False).order_by('-total_time')[:10]

    return render(request, 'rentals/leaderboard.html', {
        'top_riders': top_riders,
        'current_month': now.strftime('%B %Y')
    })

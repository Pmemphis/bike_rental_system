from django.contrib import admin
from django.utils.html import format_html
from django.utils import timezone
from django.urls import reverse
from django.db.models import Sum, Q
from .models import Bike, Rental, BikeMaintenanceRecord

class BikeMaintenanceInline(admin.TabularInline):
    model = BikeMaintenanceRecord
    extra = 1
    fields = ('note', 'reported_at', 'resolved_at', 'reported_by')
    readonly_fields = ('reported_at', 'reported_by')

@admin.register(Bike)
class BikeAdmin(admin.ModelAdmin):
    """Manage the physical bike fleet."""
    list_display = ('bike_number', 'is_available', 'needs_maintenance', 'current_status_badge')
    list_filter = ('is_available', 'needs_maintenance')
    list_editable = ('needs_maintenance',)
    search_fields = ('bike_number',)
    inlines = (BikeMaintenanceInline,)

    def save_formset(self, request, form, formset, change):
        instances = formset.save(commit=False)
        for instance in instances:
            if isinstance(instance, BikeMaintenanceRecord) and not instance.reported_by_id:
                instance.reported_by = request.user
            instance.save()
        for obj in formset.deleted_objects:
            obj.delete()
        formset.save_m2m()

    @admin.display(description="Status")
    def current_status_badge(self, obj):
        # Empty string argument "" fixes the Python 3.14 format_html bug
        if obj.needs_maintenance:
            return format_html('<span style="color: #d9534f; font-weight: bold;">🔧 REPAIR</span>', "")
        if not obj.is_available:
            return format_html('<span style="color: #f0ad4e; font-weight: bold;">🚲 IN USE</span>', "")
        return format_html('<span style="color: #5cb85c; font-weight: bold;">✅ READY</span>', "")

@admin.register(Rental)
class RentalAdmin(admin.ModelAdmin):
    """Monitor active rides and student identity verification."""
    # CHANGED: 'user' -> 'customer' and 'reg_number' -> 'registration_number' 
    # to match your Rental model fields and fix admin.E108
    list_display = ('rider_name', 'rider_phone', 'customer', 'registration_number', 'bike', 'start_time', 'is_active', 'total_cost', 'discount_amount', 'payment_status')
    list_filter = ('is_active', 'is_paid', 'payment_method', 'start_time')
    search_fields = ('rider_name', 'rider_phone', 'customer__username', 'registration_number', 'national_id', 'payment_reference')
    readonly_fields = ('start_time', 'end_time', 'total_cost', 'paid_at', 'id_photo_large')
    actions = ('mark_selected_as_paid',)

    def changelist_view(self, request, extra_context=None):
        today = timezone.localdate()
        daily = Rental.objects.filter(is_active=False, end_time__date=today).aggregate(
            total=Sum('total_cost'),
            paid=Sum('total_cost', filter=Q(is_paid=True)),
        )
        extra_context = extra_context or {}
        extra_context.update(today_total=daily['total'] or 0, today_paid=daily['paid'] or 0)
        return super().changelist_view(request, extra_context=extra_context)

    def save_model(self, request, obj, form, change):
        if obj.is_paid and not obj.paid_at:
            obj.paid_at = timezone.now()
            obj.payment_status = 'paid'
        elif not obj.is_paid:
            obj.paid_at = None
            if obj.payment_status == 'paid':
                obj.payment_status = 'due'
        super().save_model(request, obj, form, change)
    
    fieldsets = (
        ('Student Identity', {
            'fields': ('customer', 'rider_name', 'rider_phone', 'national_id', 'registration_number', 'documents_received', 'documents_returned_at', 'id_photo_large')
        }),
        ('Ride Details', {
            'fields': ('bike', 'start_time', 'end_time', 'is_active')
        }),
        ('Billing', {
            'fields': ('total_cost', 'discount_amount', 'payment_status', 'is_paid', 'paid_at', 'payment_method', 'payment_phone', 'payment_reference', 'mpesa_result_desc')
        }),
    )

    @admin.display(description="Identity")
    def id_photo_thumbnail(self, obj):
        """Displays a small photo in the list view."""
        if obj.student_photo:
            return format_html(
                '<img src="{}" style="width: 50px; height: 50px; border-radius: 5px; object-fit: cover;" />', 
                reverse('rental_photo', args=[obj.pk])
            )
        return "No Photo"

    @admin.action(description="Mark completed rentals as paid")
    def mark_selected_as_paid(self, request, queryset):
        queryset.filter(is_active=False, is_paid=False).update(is_paid=True, payment_status='paid', paid_at=timezone.now())

    @admin.display(description="Captured Verification Photo")
    def id_photo_large(self, obj):
        """Displays a large photo in the detail view."""
        if obj.student_photo:
            return format_html(
                '<img src="{}" style="max-width: 300px; border-radius: 10px;" />', 
                reverse('rental_photo', args=[obj.pk])
            )
        return "No Photo Uploaded"

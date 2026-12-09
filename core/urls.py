from django.urls import path
from django.contrib.auth import views as auth_views
from django.conf import settings
from django.conf.urls.static import static
from rentals.forms import StaffAuthenticationForm

# Importing all views created for the Bike Rental System
from rentals.views import (
    work_dashboard, staff_checkout, staff_return_bike, staff_payment,
    staff_finish_rental, mpesa_callback, rental_photo, manager_portal,
    manager_add_bike, manager_set_maintenance, manager_create_staff,
    manager_set_staff_active,
)

urlpatterns = [
    # Counter and online manager portal
    path('', work_dashboard, name='dashboard'),
    path('manager/', manager_portal, name='manager_portal'),
    path('manager/bikes/add/', manager_add_bike, name='manager_add_bike'),
    path('manager/bikes/<int:bike_id>/maintenance/', manager_set_maintenance, name='manager_set_maintenance'),
    path('manager/staff/create/', manager_create_staff, name='manager_create_staff'),
    path('manager/staff/<int:user_id>/status/', manager_set_staff_active, name='manager_set_staff_active'),
    path('checkout/', staff_checkout, name='staff_checkout'),
    path('rentals/<int:rental_id>/return/', staff_return_bike, name='staff_return_bike'),
    path('rentals/<int:rental_id>/payment/', staff_payment, name='staff_payment'),
    path('rentals/<int:rental_id>/finish/', staff_finish_rental, name='staff_finish_rental'),
    path('payments/mpesa/callback/', mpesa_callback, name='mpesa_callback'),
    path('rentals/<int:rental_id>/photo/', rental_photo, name='rental_photo'),

    # Authentication
    path('login/', auth_views.LoginView.as_view(template_name='rentals/login.html', authentication_form=StaffAuthenticationForm), name='login'),
    path('logout/', auth_views.LogoutView.as_view(next_page='login'), name='logout'),

    # Staff account password reset
    path('password-reset/', 
         auth_views.PasswordResetView.as_view(template_name='rentals/password_reset.html'),
         name='password_reset'),
    path('password-reset/done/', 
         auth_views.PasswordResetDoneView.as_view(template_name='rentals/password_reset_done.html'),
         name='password_reset_done'),
    path('password-reset-confirm/<uidb64>/<token>/', 
         auth_views.PasswordResetConfirmView.as_view(template_name='rentals/password_reset_confirm.html'),
         name='password_reset_confirm'),
    path('password-reset-complete/', 
         auth_views.PasswordResetCompleteView.as_view(template_name='rentals/password_reset_complete.html'),
         name='password_reset_complete'),
]

# Local development media routing
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

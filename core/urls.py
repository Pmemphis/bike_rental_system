from django.contrib import admin
from django.urls import path, include
from django.contrib.auth import views as auth_views
from django.conf import settings
from django.conf.urls.static import static
from rentals.forms import StaffAuthenticationForm

# Importing all views created for the Bike Rental System
from rentals.views import (
    work_dashboard, staff_checkout, staff_return_bike, staff_payment,
    staff_finish_rental, mpesa_callback, rental_photo,
)

urlpatterns = [
    # 1. Admin Interface
    path('admin/', admin.site.urls),

    # 2. Core Application Logic
    path('', work_dashboard, name='dashboard'),
    path('checkout/', staff_checkout, name='staff_checkout'),
    path('rentals/<int:rental_id>/return/', staff_return_bike, name='staff_return_bike'),
    path('rentals/<int:rental_id>/payment/', staff_payment, name='staff_payment'),
    path('rentals/<int:rental_id>/finish/', staff_finish_rental, name='staff_finish_rental'),
    path('payments/mpesa/callback/', mpesa_callback, name='mpesa_callback'),
    path('rentals/<int:rental_id>/photo/', rental_photo, name='rental_photo'),

    # 3. Authentication (Login/Logout)
    path('login/', auth_views.LoginView.as_view(template_name='rentals/login.html', authentication_form=StaffAuthenticationForm), name='login'),
    path('logout/', auth_views.LogoutView.as_view(next_page='login'), name='logout'),

    # 4. Password Reset Flow (Essential for Student Self-Service)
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

# 5. Media & Static File Routing
# This allows the "Live Photos" to be served and viewed in the Admin panel
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

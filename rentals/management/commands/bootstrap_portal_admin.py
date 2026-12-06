import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = 'Create the initial online manager account from environment variables.'

    def handle(self, *args, **options):
        username = os.environ.get('PORTAL_ADMIN_USERNAME', '').strip()
        password = os.environ.get('PORTAL_ADMIN_PASSWORD', '')
        email = os.environ.get('PORTAL_ADMIN_EMAIL', '').strip()
        if not username or not password:
            raise CommandError('Set PORTAL_ADMIN_USERNAME and PORTAL_ADMIN_PASSWORD.')

        user_model = get_user_model()
        user, created = user_model.objects.get_or_create(
            username=username,
            defaults={'email': email, 'is_staff': True, 'is_superuser': True},
        )
        if created:
            user.set_password(password)
            user.save(update_fields=['password'])
            self.stdout.write(self.style.SUCCESS(f'Created manager account {username}.'))
        elif user.is_superuser:
            self.stdout.write(f'Manager account {username} already exists; its password was not changed.')
        else:
            raise CommandError(f'Username {username} already exists and is not a superuser.')

import os

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand

from accounts.models import Profile


class Command(BaseCommand):
    help = ("Crea el superusuario inicial desde DJANGO_SUPERUSER_USERNAME/PASSWORD "
            "si no existe (idempotente, para despliegues sin shell)")

    def handle(self, *args, **options):
        username = os.environ.get("DJANGO_SUPERUSER_USERNAME")
        password = os.environ.get("DJANGO_SUPERUSER_PASSWORD")
        if not username or not password:
            self.stdout.write("DJANGO_SUPERUSER_* no definidas; nada que hacer.")
            return
        if User.objects.filter(username=username).exists():
            self.stdout.write(f"Superusuario '{username}' ya existe.")
            return
        user = User.objects.create_superuser(username=username, password=password)
        user.profile.role = Profile.Role.SUPERIOR
        user.profile.save()
        self.stdout.write(self.style.SUCCESS(f"Superusuario '{username}' creado."))

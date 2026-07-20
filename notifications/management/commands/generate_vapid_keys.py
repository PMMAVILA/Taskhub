import base64

from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = ("Genera un par de llaves VAPID para notificaciones push del "
            "navegador. Copia la salida a las variables de entorno "
            "VAPID_PUBLIC_KEY y VAPID_PRIVATE_KEY (Render → Environment).")

    def handle(self, *args, **options):
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives import serialization

        private_key = ec.generate_private_key(ec.SECP256R1())
        public_key = private_key.public_key()

        private_value = private_key.private_numbers().private_value
        private_b64 = base64.urlsafe_b64encode(private_value.to_bytes(32, "big")).rstrip(b"=").decode()

        public_bytes = public_key.public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        public_b64 = base64.urlsafe_b64encode(public_bytes).rstrip(b"=").decode()

        self.stdout.write(self.style.SUCCESS("Llaves VAPID generadas:\n"))
        self.stdout.write(f"VAPID_PUBLIC_KEY={public_b64}")
        self.stdout.write(f"VAPID_PRIVATE_KEY={private_b64}")
        self.stdout.write("\nAgrega también VAPID_CONTACT_EMAIL (tu correo de contacto).")

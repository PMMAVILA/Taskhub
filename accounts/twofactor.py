import pyotp
import qrcode
import qrcode.image.svg

ISSUER = "MDY TaskHub"


def generate_secret():
    return pyotp.random_base32()


def provisioning_uri(user, secret):
    return pyotp.totp.TOTP(secret).provisioning_uri(name=user.username, issuer_name=ISSUER)


def qr_svg(data):
    img = qrcode.make(data, image_factory=qrcode.image.svg.SvgPathImage)
    return img.to_string().decode("utf-8")


def verify_code(secret, code):
    if not secret or not code:
        return False
    try:
        return pyotp.TOTP(secret).verify(code.strip(), valid_window=1)
    except Exception:
        return False

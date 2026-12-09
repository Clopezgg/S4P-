import base64
import json
from urllib.parse import urlparse

from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
)
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from app.core.config import get_settings


def encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def relying_party() -> tuple[str, str]:
    origin = get_settings().frontend_url.rstrip("/")
    hostname = urlparse(origin).hostname
    if not hostname:
        raise RuntimeError("FRONTEND_URL no define un WebAuthn RP válido")
    return hostname, origin


def registration_options(*, user_id: bytes, email: str, display_name: str, excluded: list[bytes]):
    rp_id, _ = relying_party()
    return generate_registration_options(
        rp_id=rp_id,
        rp_name="S4P Enterprise Suite",
        user_id=user_id,
        user_name=email,
        user_display_name=display_name,
        exclude_credentials=[PublicKeyCredentialDescriptor(id=value) for value in excluded],
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.PREFERRED,
            user_verification=UserVerificationRequirement.REQUIRED,
        ),
    )


def authentication_options(*, allowed: list[bytes]):
    rp_id, _ = relying_party()
    return generate_authentication_options(
        rp_id=rp_id,
        allow_credentials=[PublicKeyCredentialDescriptor(id=value) for value in allowed],
        user_verification=UserVerificationRequirement.REQUIRED,
    )


def options_json(options) -> dict:
    return json.loads(options_to_json(options))

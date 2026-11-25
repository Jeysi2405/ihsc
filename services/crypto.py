import base64
import hashlib
import os
from cryptography.fernet import Fernet
from config import Config

SENSITIVE_LAB_KEYS = (
    'serology_hiv',
    'serology_hbsag',
    'serology_vdrl',
    'hep_ahbs_result',
    'hep_hbeag_result',
    'hep_ahbc_result',
    'drug_thc',
    'drug_met',
    'pregnancy_result',
)

_ENC_PREFIX = 'enc::'


def _resolve_fernet_key() -> bytes:
    """Resolves the Fernet encryption key from environment/config or derives a dev key."""
    raw_key = os.environ.get('DATA_ENCRYPTION_KEY') or Config.DATA_ENCRYPTION_KEY
    env = os.environ.get('FLASK_ENV') or Config.ENV

    if not raw_key:
        if env == 'production':
            raise RuntimeError(
                'CRITICAL CONFIGURATION ERROR: DATA_ENCRYPTION_KEY environment variable must be set in production mode.'
            )
        return base64.urlsafe_b64encode(
            hashlib.sha256(Config.SECRET_KEY.encode('utf-8')).digest()
        )

    return raw_key.encode('utf-8') if isinstance(raw_key, str) else raw_key


def _get_fernet() -> Fernet:
    return Fernet(_resolve_fernet_key())


def encrypt_sensitive_dict(data: dict) -> dict:
    """Encrypts non-empty sensitive lab string values in data using Fernet."""
    if not isinstance(data, dict):
        return {}

    result = dict(data)
    fernet = _get_fernet()
    for key in SENSITIVE_LAB_KEYS:
        if key not in result:
            continue
        val = result[key]
        if isinstance(val, str) and val and not val.startswith(_ENC_PREFIX):
            token = fernet.encrypt(val.encode('utf-8')).decode('utf-8')
            result[key] = f'{_ENC_PREFIX}{token}'
    return result


def decrypt_sensitive_dict(data: dict) -> dict:
    """Decrypts any 'enc::'-prefixed string values in data, passing legacy values through."""
    if not isinstance(data, dict):
        return {}

    result = dict(data)
    fernet = None
    for key, val in result.items():
        if isinstance(val, str) and val.startswith(_ENC_PREFIX):
            if fernet is None:
                fernet = _get_fernet()
            token = val[len(_ENC_PREFIX):].encode('utf-8')
            result[key] = fernet.decrypt(token).decode('utf-8')
    return result

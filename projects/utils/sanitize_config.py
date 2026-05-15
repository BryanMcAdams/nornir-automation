from typing import Dict, List

DEFAULT_SENSITIVE_KEYS = ["macsec_key", "igp_key"]


def sanitize_config(config_text: str, secrets: Dict[str, str], keys_to_sanitize: List[str] = None) -> str:
    """
    Remove or redact sensitive values from config text.

    Args:
        config_text: The raw configuration text.
        secrets: Dictionary containing secret values (e.g., {"macsec_key": "ABC123"}).
        keys_to_sanitize: Optional list of keys from secrets to sanitize.
                          Defaults to DEFAULT_SENSITIVE_KEYS.

    Returns:
        Sanitized configuration text with sensitive values replaced by '********'.
    """
    sanitized = config_text
    keys = keys_to_sanitize or DEFAULT_SENSITIVE_KEYS

    for key in keys:
        if key in secrets and secrets[key]:
            sanitized = sanitized.replace(secrets[key], "********")

    return sanitized

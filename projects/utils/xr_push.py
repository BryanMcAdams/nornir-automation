from napalm.pyIOSXR import IOSXR


def push_config_xr(
    hostname: str,
    username: str,
    password: str,
    config: str,
    confirmed_timeout: int = 0,
    dry_run: bool = False,
    replace: bool = False,
    port: int = 22,
):
    """
    Push CLI configuration to IOS-XR using pyIOSXR directly.

    Same transport as NAPALM but with confirmed-commit support.

    Args:
        hostname: device IP or FQDN
        username: SSH username
        password: SSH password
        config: CLI configuration text
        confirmed_timeout: seconds for confirmed-commit (0 = permanent, 30-300 valid range)
        dry_run: if True, load config and show diff but do not commit
        replace: if True, commit replace; if False, normal commit (merge)
        port: SSH port (default 22)

    Returns:
        dict with keys: diff, committed, confirmed_timeout, error
    """
    device = IOSXR(
        hostname=hostname,
        username=username,
        password=password,
        port=port,
        timeout=120,
    )

    try:
        device.open()
    except Exception as e:
        return {"diff": "", "committed": False, "confirmed_timeout": 0, "error": f"Connection failed: {e}"}

    try:
        device.load_candidate_config(config=config)

        if replace:
            diff = device.compare_replace_config()
        else:
            diff = device.compare_config()

        if dry_run:
            device.discard_config()
            return {"diff": diff, "committed": False, "confirmed_timeout": 0, "error": ""}

        if not diff.strip():
            device.discard_config()
            return {"diff": "", "committed": False, "confirmed_timeout": 0, "error": ""}

        confirmed = confirmed_timeout if confirmed_timeout >= 30 else None

        if replace:
            device.commit_replace_config(confirmed=confirmed)
        else:
            device.commit_config(confirmed=confirmed)

        return {
            "diff": diff,
            "committed": True,
            "confirmed_timeout": confirmed_timeout if confirmed else 0,
            "error": "",
        }

    except Exception as e:
        try:
            device.discard_config()
        except Exception:
            pass
        return {"diff": "", "committed": False, "confirmed_timeout": 0, "error": str(e)}
    finally:
        try:
            device.close()
        except Exception:
            pass


def confirm_commit_xr(hostname: str, username: str, password: str, port: int = 22):
    """Confirm a pending confirmed-commit (make it permanent)."""
    device = IOSXR(
        hostname=hostname,
        username=username,
        password=password,
        port=port,
        timeout=60,
    )
    try:
        device.open()
    except Exception as e:
        raise RuntimeError(f"Connection failed to {hostname}: {e}") from e
    try:
        device.commit_config()
    finally:
        try:
            device.close()
        except Exception:
            pass

from pathlib import Path
import argparse
import os

from dotenv import load_dotenv
from nornir.core.task import Task
from nornir_utils.plugins.tasks.files import write_file
from nornir_utils.plugins.functions import print_result
from nornir_jinja2.plugins.tasks import template_file
from nornir_napalm.plugins.tasks import napalm_configure
from nornir.core.filter import F
from config import initialize_nornir
from utils.sanitize_config import sanitize_config
from utils.ip_adder import ip_filter, netmask_filter, peer_ip, peer_ip_with_mask, peer_ipv6, peer_ipv6_with_mask
from utils.xr_push import push_config_xr, confirm_commit_xr
from utils.diff_display import print_push_results

load_dotenv()

BASE_DIR = Path(__file__).resolve().parents[1]


def generate_all_templates(task: Task):
    """
    Render all Jinja2 templates for a host based on its roles,
    write them individually, and also create a combined config file per host.
    """
    platform = task.host.data.get("platform", "")
    network = task.host.data.get("network", "")
    site = next(
        (group.data["site"].upper() for group in task.host.groups if "site" in group.data)
    )

    host_dir = BASE_DIR / "config_gen" / platform / site / task.host.name
    host_dir.mkdir(parents=True, exist_ok=True)

    combined_config_unsanitized = []
    combined_config_sanitized = []
    expanded_groups = []

    base_groups = task.host.groups

    for group in task.host.groups:
        expanded_groups.extend(group.data.get("groups", []))

    groups = [str(group) for group in dict.fromkeys(base_groups + expanded_groups)]

    for group in groups:
        group_dir = BASE_DIR / "config_templates" / "roles" / network / group / "templates" / platform

        for template_path in sorted(group_dir.glob("*.j2")):
            template_name = template_path.name

            result = task.run(
                task=template_file,
                name=f"Render {group}:{template_name}",
                template=template_name,
                jinja_filters={
                    "ip": ip_filter,
                    "netmask": netmask_filter,
                    "peer_ip": peer_ip,
                    "peer_ip_with_mask": peer_ip_with_mask,
                    "peer_ipv6": peer_ipv6,
                    "peer_ipv6_with_mask": peer_ipv6_with_mask,
                },
                path=str(group_dir),
            )
            config_text = result[0].result

            sanitized_text = sanitize_config(config_text, task.host)

            output_file = host_dir / f"{template_name.replace('.j2', '.conf')}"
            task.run(task=write_file, content=sanitized_text, filename=str(output_file))

            combined_config_unsanitized.append("!\n" + config_text + "\n")
            combined_config_sanitized.append("!\n" + sanitized_text + "\n")

    combined_file = host_dir / f".{task.host.name}_combined.conf"
    task.run(task=write_file, content="".join(combined_config_sanitized), filename=str(combined_file))

    task.host.data["combined_config"] = combined_config_unsanitized

    return combined_config_unsanitized


def collect_xr_commit_failure(hostname, username, password):
    """SSH to XR device and collect commit failure details."""
    from scrapli.driver.core import IOSXRDriver

    commands = [
        "show configuration failed",
        "show configuration failed startup",
        "show configuration history last 1 detail",
    ]

    try:
        conn = IOSXRDriver(
            host=hostname,
            auth_username=username,
            auth_password=password,
            auth_strict_key=True,
            transport="system",
            timeout_ops=30,
        )
        conn.open()

        output = ""
        for cmd in commands:
            result = conn.send_command(cmd)
            if result.result.strip():
                output += f"\n--- {cmd} ---\n{result.result}\n"

        ls_result = conn.send_command(
            "run find /mnt/fuse/rdsfs/cfs/cfg/lr/failed/seamless/ -name '*_failed.cfg' -mmin -5"
        )
        if "_failed.cfg" in ls_result.result:
            for line in ls_result.result.strip().split("\n"):
                line = line.strip()
                if line.endswith("_failed.cfg"):
                    cat_result = conn.send_command(f"run cat {line}")
                    output += f"\n--- {line.split('/')[-1]} ---\n{cat_result.result}\n"
                    break

        conn.close()
        return output
    except Exception:
        return ""


def push_config(task: Task):
    """
    Push the combined configuration to the device.
    IOS-XR: pyIOSXR with confirmed-commit support.
    All others: NAPALM.
    """
    combined_config = task.host.data.get("combined_config")
    if not combined_config:
        return f"No combined config available for {task.host.name}"

    config_text = "".join(combined_config)
    replace = task.host.data.get("replace", False)
    dry_run = task.host.data.get("dry_run", False)
    platform = task.host.data.get("platform", "")
    confirmed_timeout = task.host.data.get("confirmed_timeout", 0)

    if platform == "iosxr":
        result = push_config_xr(
            hostname=task.host.hostname,
            username=task.nornir.inventory.defaults.username,
            password=task.nornir.inventory.defaults.password,
            config=config_text,
            confirmed_timeout=confirmed_timeout,
            dry_run=dry_run,
            replace=replace,
        )

        if result["error"]:
            result["failure_details"] = collect_xr_commit_failure(
                hostname=task.host.hostname,
                username=task.nornir.inventory.defaults.username,
                password=task.nornir.inventory.defaults.password,
            )
            task.host.data["push_failed"] = True

        task.host.data["push_result"] = result
        return result

    else:
        return task.run(
            task=napalm_configure,
            name=f"Push config to {task.host.name}",
            configuration=config_text,
            replace=replace,
            dry_run=dry_run,
        )


def main():
    parser = argparse.ArgumentParser(description="Generate and optionally push network configs")
    parser.add_argument("--host", help="Filter to a single host")
    parser.add_argument("--group", help="Filter to a group, e.g ProviderEdge, spine, leaf")
    parser.add_argument("--push", help="Push the configs", action="store_true")
    parser.add_argument("--dry_run", help="Dry Run", action="store_true")
    parser.add_argument(
        "--replace", action="store_true",
        help="Use replace mode (full config replacement instead of merge)"
    )
    parser.add_argument(
        "--confirmed", type=int, default=0, metavar="SECONDS",
        help="IOS-XR only: confirmed-commit with auto-rollback timer (e.g. --confirmed 300)"
    )
    parser.add_argument(
        "--confirm", action="store_true",
        help="IOS-XR only: confirm a pending confirmed-commit"
    )
    args = parser.parse_args()

    if args.confirm:
        nr = initialize_nornir(dry_run=False)
        if args.host:
            nr = nr.filter(F(name=args.host))
        nr.inventory.defaults.username = os.environ["USERNAME"]
        nr.inventory.defaults.password = os.environ["PASSWORD"]

        xr_hosts = {k: v for k, v in nr.inventory.hosts.items() if v.data.get("platform") == "iosxr"}
        if not xr_hosts:
            print("No IOS-XR hosts matched.")
            return

        failed = []
        for name, host in xr_hosts.items():
            print(f"Confirming commit on {name}...")
            try:
                confirm_commit_xr(
                    hostname=host.hostname,
                    username=nr.inventory.defaults.username,
                    password=nr.inventory.defaults.password,
                )
                print(f"  {name}: commit confirmed (permanent).")
            except Exception as e:
                print(f"  {name}: FAILED - {e}")
                failed.append(name)

        if failed:
            print(f"\n  Failed to confirm: {', '.join(failed)}")
        return

    nr = initialize_nornir(dry_run=args.dry_run)

    filters = None

    if args.host:
        filters = F(name=args.host)

    if args.group:
        group_filter = F(groups__contains=args.group)
        filters = group_filter if filters is None else filters & group_filter

    if filters:
        nr_filtered = nr.filter(filters)

        if not nr_filtered.inventory.hosts:
            raise SystemExit(
                f"ERROR: No hosts matched the provided filters "
                f"(host={args.host}, group={args.group})"
            )

        nr = nr_filtered

    nr.inventory.defaults.username = os.environ["USERNAME"]
    nr.inventory.defaults.password = os.environ["PASSWORD"]

    nr.inventory.defaults.data["macsec_key"] = os.environ["MACSEC_KEY"]
    nr.inventory.defaults.data["igp_key"] = os.environ["IGP_KEY"]

    for host in nr.inventory.hosts.values():
        host.data["dry_run"] = args.dry_run
        host.data["replace"] = args.replace
        if args.confirmed > 0:
            host.data["confirmed_timeout"] = args.confirmed

    results = nr.run(task=generate_all_templates)

    if not args.push:
        print_result(results)

    if args.push:
        from utils.diff_display import print_push_summary
        print_push_summary(nr.inventory.hosts.keys(), args.replace, args.dry_run)

        if not args.dry_run:
            response = input("\nProceed with push? [y/N]: ").strip().lower()
            if response != "y":
                print("Push cancelled.")
                return

        from utils.spinner import run_with_spinner

        push_results = run_with_spinner(nr.run, task=push_config, raise_on_error=False)
        print_push_results(push_results, nr.inventory)


if __name__ == "__main__":
    main()

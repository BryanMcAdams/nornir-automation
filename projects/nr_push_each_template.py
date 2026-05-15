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

load_dotenv()

BASE_DIR = Path(__file__).resolve().parents[1]


def generate_and_push_templates(task: Task):
    """
    Render and push each template group individually.
    Useful for debugging which template group causes a commit failure.
    """
    platform = task.host.data.get("platform", "")
    network = task.host.data.get("network", "")
    site = next(
        (group.data["site"].upper() for group in task.host.groups if "site" in group.data),
        "UNKNOWN"
    )

    host_dir = BASE_DIR / "config_gen" / platform / site / task.host.name
    host_dir.mkdir(parents=True, exist_ok=True)

    expanded_groups = []
    for group in task.host.groups:
        expanded_groups.extend(group.data.get("groups", []))

    groups = [str(group) for group in dict.fromkeys(task.host.groups + expanded_groups)]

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

            task.run(
                task=napalm_configure,
                name=f"Push {group}:{template_name} to {task.host.name}",
                configuration=config_text,
                replace=False,
            )

    print(f"Configs for {task.host.name} generated and pushed from {host_dir}")


def main():
    parser = argparse.ArgumentParser(description="Generate and push templates individually")
    parser.add_argument("--host", help="Filter to a single host")
    parser.add_argument("--group", help="Filter to a group")
    args = parser.parse_args()

    nr = initialize_nornir(dry_run=False)

    filters = None
    if args.host:
        filters = F(name=args.host)
    if args.group:
        group_filter = F(groups__contains=args.group)
        filters = group_filter if filters is None else filters & group_filter

    if filters:
        nr = nr.filter(filters)

    nr.inventory.defaults.username = os.environ["USERNAME"]
    nr.inventory.defaults.password = os.environ["PASSWORD"]

    nr.inventory.defaults.data["macsec_key"] = os.environ["MACSEC_KEY"]
    nr.inventory.defaults.data["igp_key"] = os.environ["IGP_KEY"]

    results = nr.run(task=generate_and_push_templates)
    print_result(results)
    print("\nConfiguration push completed.")


if __name__ == "__main__":
    main()

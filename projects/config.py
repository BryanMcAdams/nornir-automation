import os
from pathlib import Path

from dotenv import load_dotenv
from nornir import InitNornir


def merge_yaml_files_text(hosts_dir: Path, output_file: Path) -> Path:
    """
    Merge all YAML files in hosts_dir and subdirectories into one file, excluding output.
    """
    with open(output_file, "w") as out_f:
        for file in sorted(hosts_dir.rglob("*.yaml")):
            if file.resolve() == output_file.resolve():
                continue

            with open(file, "r") as in_f:
                out_f.write(in_f.read() + "\n")

    return output_file


def initialize_nornir(dry_run: bool):
    """
    Nornir configuration with multi-file host inventory using text merge.
    """
    load_dotenv()

    base_dir = Path(__file__).resolve().parents[1]
    inventory_dir = base_dir / "inventory"

    hosts_dir = inventory_dir / "hosts"
    merged_hosts_file = inventory_dir / "hosts" / "merged_hosts_no_modify.yaml"
    merge_yaml_files_text(hosts_dir, merged_hosts_file)

    groups_dir = inventory_dir / "groups"
    merged_groups_file = inventory_dir / "groups" / "merged_groups_no_modify.yaml"
    merge_yaml_files_text(groups_dir, merged_groups_file)

    nr = InitNornir(
        dry_run=dry_run,
        runner={"plugin": "threaded", "options": {"num_workers": 20}},
        inventory={
            "plugin": "SimpleInventory",
            "options": {
                "host_file": str(merged_hosts_file),
                "group_file": str(merged_groups_file),
                "defaults_file": str(inventory_dir / "defaults.yaml"),
            },
        },
    )

    return nr

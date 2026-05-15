from pathlib import Path
import argparse
import os

from dotenv import load_dotenv
from nornir.core.task import Task
from nornir_utils.plugins.tasks.files import write_file
from nornir_utils.plugins.functions import print_result
from nornir_napalm.plugins.tasks import napalm_get
from nornir.core.filter import F
from datetime import datetime
from config import initialize_nornir

load_dotenv()

BASE_DIR = Path(__file__).resolve().parents[1]
BACKUP_DIR = BASE_DIR / "config_backups"


def backup_running_config(task: Task):
    """
    Backup the running configuration of the device to a local file.
    """
    result = task.run(
        task=napalm_get,
        name=f"Get running config for {task.host.name}",
        getters=["config"]
    )

    running_config = result[0].result.get("config", {}).get("running", "")
    if not running_config:
        return f"No running config fetched for {task.host.name}"

    host_backup_dir = BACKUP_DIR / task.host.name
    host_backup_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_file = host_backup_dir / f"{task.host.name}_running_{timestamp}.conf"

    task.run(
        task=write_file,
        filename=str(backup_file),
        content=running_config
    )

    return f"Running config backed up to {backup_file}"


def main():
    parser = argparse.ArgumentParser(description="Backup running configs via NAPALM")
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

    print("\nBacking up running configs...\n")
    results = nr.run(task=backup_running_config)
    print_result(results)
    print("\nBackup complete.")


if __name__ == "__main__":
    main()

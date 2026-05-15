from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

console = Console()


def print_push_summary(hosts, replace, dry_run):
    """Print the push summary panel."""
    host_list = ", ".join(hosts)
    mode = "REPLACE" if replace else "MERGE"
    table = Table(show_header=False, box=None, padding=(0, 1))
    table.add_column(style="bold white")
    table.add_column()
    table.add_row("Hosts:", f"[cyan]{host_list}[/cyan]")
    table.add_row("Mode:", f"[yellow]{mode}[/yellow]")
    table.add_row("Dry Run:", f"[green]{dry_run}[/green]" if dry_run else f"{dry_run}")
    console.print(Panel(table, title="[bold]PUSH SUMMARY[/bold]", border_style="blue"))


DIFF_NOISE_PATTERNS = [
    "key-string password",
]


def is_noise_hunk(hunk_lines: list) -> bool:
    """Check if a diff hunk only contains noise (key re-hash, etc.)."""
    changes = [l for l in hunk_lines if l.startswith("+") or l.startswith("-")]
    if not changes:
        return True
    return all(
        any(pattern in line for pattern in DIFF_NOISE_PATTERNS)
        for line in changes
    )


def print_colorized_diff(diff: str, hostname: str):
    """Print a config diff with color: green for adds, red for removes, dim for context."""
    lines = diff.splitlines()
    filtered_lines = []
    current_hunk = []
    current_header = ""

    for line in lines:
        if line.startswith("@@"):
            if current_hunk and not is_noise_hunk(current_hunk):
                filtered_lines.append(current_header)
                filtered_lines.extend(current_hunk)
            current_hunk = []
            current_header = line
        elif line.startswith("+++") or line.startswith("---"):
            filtered_lines.append(line)
        else:
            current_hunk.append(line)

    if current_hunk and not is_noise_hunk(current_hunk):
        filtered_lines.append(current_header)
        filtered_lines.extend(current_hunk)

    change_lines = [l for l in filtered_lines if (l.startswith("+") or l.startswith("-")) and not l.startswith("+++") and not l.startswith("---")]
    if not change_lines:
        console.print(f"\n  {hostname}: no meaningful changes (only key re-hash).", style="dim")
        return

    console.print(f"\n  {'='*56}", style="dim")
    console.print(f"  DIFF: {hostname}", style="bold cyan")
    console.print(f"  {'='*56}", style="dim")

    for line in filtered_lines:
        if line.startswith("+++") or line.startswith("---"):
            pass
        elif line.startswith("@@"):
            console.print(f"  {line}", style="cyan")
        elif line.startswith("+"):
            console.print(f"  {line}", style="green")
        elif line.startswith("-"):
            console.print(f"  {line}", style="red")
        else:
            console.print(f"  {line}", style="dim")

    console.print(f"  {'='*56}", style="dim")


def filter_diff(diff: str) -> str:
    """Filter out noise hunks from a diff and return cleaned version."""
    lines = diff.splitlines()
    filtered_lines = []
    current_hunk = []
    current_header = ""

    for line in lines:
        if line.startswith("@@"):
            if current_hunk and not is_noise_hunk(current_hunk):
                filtered_lines.append(current_header)
                filtered_lines.extend(current_hunk)
            current_hunk = []
            current_header = line
        elif line.startswith("+++") or line.startswith("---"):
            pass
        else:
            current_hunk.append(line)

    if current_hunk and not is_noise_hunk(current_hunk):
        filtered_lines.append(current_header)
        filtered_lines.extend(current_hunk)

    return "\n".join(filtered_lines)


def print_diff_summary(diff: str):
    """Print a summary of changes: lines added/removed/sections affected."""
    filtered = filter_diff(diff)
    added = 0
    removed = 0
    sections = set()

    for line in filtered.splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            added += 1
            stripped = line[1:].strip()
            if stripped.startswith("router "):
                sections.add(stripped.split("!")[0].strip())
            elif stripped.startswith("interface "):
                sections.add("interfaces")
            elif stripped.startswith("route-policy ") or stripped.startswith("community-set "):
                sections.add("route-policy")
            elif stripped.startswith("key chain"):
                sections.add("keys")
            elif stripped.startswith("service-policy"):
                sections.add("qos")
            elif stripped.startswith("multicast") or stripped.startswith("router pim"):
                sections.add("multicast")
        elif line.startswith("-") and not line.startswith("---"):
            removed += 1

    summary_parts = []
    if added:
        summary_parts.append(f"[green]+{added} added[/green]")
    if removed:
        summary_parts.append(f"[red]-{removed} removed[/red]")
    if sections:
        section_list = ", ".join(sorted(sections))
        summary_parts.append(f"[cyan]sections: {section_list}[/cyan]")

    if summary_parts:
        console.print(f"  {' | '.join(summary_parts)}")


def print_push_results(push_results, inventory):
    """Print all push results (diffs, errors, summaries) after spinner completes."""
    failed_hosts = []

    for host, result in push_results.items():
        if result.failed or inventory.hosts[host].data.get("push_failed"):
            failed_hosts.append(host)
            xr_result = inventory.hosts[host].data.get("push_result")
            if xr_result and xr_result.get("error"):
                console.print(f"\n{'='*60}", style="dim")
                console.print(f"  COMMIT FAILED: {host}", style="bold red")
                console.print(f"{'='*60}", style="dim")
                console.print(f"  Error: {xr_result['error']}")
                failure_details = xr_result.get("failure_details", "")
                if failure_details and failure_details.strip():
                    console.print(f"\n  Device reported:", style="bold yellow")
                    console.print(f"{'='*60}", style="dim")
                    print(failure_details)
                else:
                    console.print(f"\n  No failure details found on device.", style="dim")
                    console.print(f"  Try manually:", style="dim")
                    console.print(f"    show configuration failed", style="dim")
                console.print(f"{'='*60}", style="dim")
                console.print("  No changes were applied.", style="bold red")
        else:
            xr_result = inventory.hosts[host].data.get("push_result")
            if xr_result and xr_result.get("diff"):
                print_colorized_diff(xr_result["diff"], host)
                print_diff_summary(xr_result["diff"])
                confirmed_timeout = inventory.hosts[host].data.get("confirmed_timeout", 0)
                if xr_result["committed"] and confirmed_timeout > 0:
                    console.print(
                        f"  [CONFIRMED-COMMIT] auto-rollback in {confirmed_timeout}s "
                        f"unless confirmed with --confirm",
                        style="bold yellow",
                    )
                elif xr_result["committed"]:
                    console.print(f"  {host}: committed successfully.", style="bold green")
                else:
                    console.print(f"  {host}: dry run (no commit).", style="cyan")
            else:
                for sub_result in result:
                    if hasattr(sub_result, "diff") and sub_result.diff:
                        print_colorized_diff(sub_result.diff, host)
                        print_diff_summary(sub_result.diff)

    if failed_hosts:
        console.print(f"\n  Failed hosts: {', '.join(failed_hosts)}", style="bold red")
        console.print("  (See failure details above)", style="dim")
    else:
        console.print("\nConfiguration push completed successfully.", style="bold green")

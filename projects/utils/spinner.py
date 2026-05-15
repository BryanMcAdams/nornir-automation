import threading
from rich.live import Live
from rich.text import Text


def run_with_spinner(func, *args, **kwargs):
    """
    Run a function while displaying a cylon-style spinner.
    Returns the function's return value.
    """
    width = 30
    stop = threading.Event()
    state = {"pos": 0, "direction": 1}
    result = {"value": None}

    def get_frame():
        pos = state["pos"]
        direction = state["direction"]
        chars = []
        for i in range(width):
            if i == pos:
                chars.append("[bold red]█[/bold red]")
            else:
                behind = (pos - i) * direction
                if behind == 1:
                    chars.append("[red]▓[/red]")
                elif behind == 2:
                    chars.append("[red]▓[/red]")
                elif behind == 3:
                    chars.append("[dark_red]▒[/dark_red]")
                elif behind == 4:
                    chars.append("[dark_red]▒[/dark_red]")
                elif behind == 5:
                    chars.append("[dark_red]░[/dark_red]")
                elif behind == 6:
                    chars.append("[dark_red]░[/dark_red]")
                else:
                    chars.append(" ")
        bar = "".join(chars)
        return Text.from_markup(f"  [{bar}]  [cyan]Pushing config...[/cyan]")

    with Live(get_frame(), refresh_per_second=30, transient=True) as live:
        def animate():
            while not stop.is_set():
                state["pos"] += state["direction"]
                if state["pos"] >= width - 1 or state["pos"] <= 0:
                    state["direction"] *= -1
                    stop.wait(0.15)
                live.update(get_frame())
                stop.wait(0.05)

        anim_thread = threading.Thread(target=animate, daemon=True)
        anim_thread.start()

        result["value"] = func(*args, **kwargs)

        stop.set()
        anim_thread.join()

    return result["value"]

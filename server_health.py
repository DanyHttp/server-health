#!/usr/bin/env python3

import psutil
import requests
import json
import time
import os
import subprocess
from datetime import datetime
from pathlib import Path
from rich.console import Console
from rich.prompt import Prompt, IntPrompt, Confirm
from rich.panel import Panel
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich import box
from rich.text import Text

console = Console()
CONFIG_FILE = "config.json"


class ConfigManager:
    def __init__(self, config_file=CONFIG_FILE):
        self.config_file = Path(config_file)

    def exists(self):
        return self.config_file.exists()

    def load(self):
        try:
            with open(self.config_file, "r", encoding="utf-8") as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError) as e:
            console.print(f"[red]Error reading config file: {e}[/red]")
            return None

    def save(self, config):
        try:
            with open(self.config_file, "w", encoding="utf-8") as f:
                json.dump(config, f, ensure_ascii=False, indent=2)
            return True
        except Exception as e:
            console.print(f"[red]Error saving config: {e}[/red]")
            return False


def interactive_setup():
    console.print(
        Panel.fit(
            "[bold blue]Initial Server Monitor Setup[/bold blue]\n"
            "Please enter the following information:",
            border_style="blue",
        )
    )

    token = Prompt.ask("[bold green]Your Telegram bot token", default="").strip()

    if not token:
        console.print("[red]Token cannot be empty![/red]")
        return None

    chat_id = Prompt.ask(
        "[bold green]Destination Chat ID (example: -1002192626570)", default=""
    ).strip()

    if not chat_id:
        console.print("[red]Chat ID cannot be empty![/red]")
        return None

    console.print("\n[yellow]Set Alert Thresholds:[/yellow]")

    cpu_threshold = IntPrompt.ask("[bold cyan]CPU threshold (percentage)", default=80)

    ram_threshold = IntPrompt.ask("[bold cyan]RAM threshold (percentage)", default=80)

    disk_threshold = IntPrompt.ask("[bold cyan]Disk threshold (percentage)", default=85)

    check_interval = IntPrompt.ask("[bold cyan]Check interval (seconds)", default=60)

    config = {
        "telegram": {"token": token, "chat_id": chat_id},
        "thresholds": {
            "cpu": cpu_threshold,
            "ram": ram_threshold,
            "disk": disk_threshold,
        },
        "check_interval": check_interval,
        "created_at": datetime.now().isoformat(),
    }

    config_manager = ConfigManager()
    if config_manager.save(config):
        console.print(
            Panel.fit(
                "[bold green]Configuration saved successfully![/bold green]",
                border_style="green",
            )
        )
        return config
    else:
        console.print("[red]Error saving configuration![/red]")
        return None


def send_telegram_alert(token, chat_id, message):
    try:
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        params = {"chat_id": chat_id, "text": message, "parse_mode": "HTML"}

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console,
        ) as progress:
            task = progress.add_task("Sending message...", total=None)

            response = requests.get(url, params=params, timeout=10)

        if response.status_code == 200:
            console.print("[green]Message sent successfully[/green]")
            return True
        else:
            console.print(f"[red]Error sending message: {response.status_code}[/red]")
            return False

    except requests.exceptions.RequestException as e:
        console.print(f"[red]Connection error: {e}[/red]")
        return False
    except Exception as e:
        console.print(f"[red]Unexpected error: {e}[/red]")
        return False


def get_top_processes():
    try:
        processes = []
        for proc in psutil.process_iter(
            ["pid", "name", "cmdline", "cpu_percent", "memory_percent"]
        ):
            try:
                proc_info = proc.info
                if (
                    proc_info["cpu_percent"] is not None
                    and proc_info["memory_percent"] is not None
                ):
                    cmdline = proc_info.get("cmdline", [])
                    if cmdline:
                        full_command = " ".join(cmdline)
                        if len(full_command) > 50:
                            full_command = full_command[:47] + "..."
                        proc_info["full_command"] = full_command
                    else:
                        proc_info["full_command"] = proc_info["name"]

                    processes.append(proc_info)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        top_cpu = sorted(processes, key=lambda x: x["cpu_percent"], reverse=True)[:1]
        top_ram = sorted(processes, key=lambda x: x["memory_percent"], reverse=True)[:1]

        return {
            "top_cpu": top_cpu[0] if top_cpu else None,
            "top_ram": top_ram[0] if top_ram else None,
        }
    except Exception as e:
        return {"top_cpu": None, "top_ram": None}


def get_system_stats():
    try:
        cpu_percent = psutil.cpu_percent(interval=1)
        memory = psutil.virtual_memory()
        ram_percent = memory.percent

        disk = psutil.disk_usage("/")
        disk_percent = disk.percent

        top_processes = get_top_processes()

        return {
            "cpu": round(cpu_percent, 1),
            "ram": round(ram_percent, 1),
            "disk": round(disk_percent, 1),
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "top_processes": top_processes,
        }
    except Exception as e:
        console.print(f"[red]Error getting system stats: {e}[/red]")
        return None


def check_thresholds(stats, thresholds):
    alerts = []
    process_info = []

    if stats["cpu"] > thresholds["cpu"]:
        alerts.append(f"CPU: {stats['cpu']}% (threshold: {thresholds['cpu']}%)")
        if stats["top_processes"]["top_cpu"]:
            proc = stats["top_processes"]["top_cpu"]
            process_info.append(
                f"Top CPU: {proc['full_command']} ({proc['cpu_percent']:.1f}%)"
            )

    if stats["ram"] > thresholds["ram"]:
        alerts.append(f"RAM: {stats['ram']}% (threshold: {thresholds['ram']}%)")
        if stats["top_processes"]["top_ram"]:
            proc = stats["top_processes"]["top_ram"]
            process_info.append(
                f"Top RAM: {proc['full_command']} ({proc['memory_percent']:.1f}%)"
            )

    if stats["disk"] > thresholds["disk"]:
        alerts.append(f"Disk: {stats['disk']}% (threshold: {thresholds['disk']}%)")

    if alerts:
        message = f"""<b>Server Alert!</b>

{chr(10).join(alerts)}"""

        if process_info:
            message += f"""

<b>Top Processes:</b>
{chr(10).join(process_info)}"""

        message += f"""

Time: {stats['timestamp']}"""
        return True, message
    else:
        return False, ""


def display_system_stats(stats, thresholds, config=None):
    console.print(
        Panel.fit(
            "[bold green]Server Health Monitor - LIVE[/bold green]\n"
            "[dim]Real-time server monitoring[/dim]",
            border_style="green",
        )
    )

    if config:
        show_current_config(config)

    table = Table(title="Live Server Status", box=box.ROUNDED)

    table.add_column("Resource", style="cyan", no_wrap=True)
    table.add_column("Current", style="magenta")
    table.add_column("Threshold", style="yellow")
    table.add_column("Status", style="bold")

    def get_status_color(value, threshold):
        if value > threshold:
            return "red", "Critical"
        elif value > threshold * 0.8:
            return "yellow", "Warning"
        else:
            return "green", "Normal"

    cpu_color, cpu_status = get_status_color(stats["cpu"], thresholds["cpu"])
    table.add_row(
        "CPU",
        f"{stats['cpu']}%",
        f"{thresholds['cpu']}%",
        Text(cpu_status, style=cpu_color),
    )

    ram_color, ram_status = get_status_color(stats["ram"], thresholds["ram"])
    table.add_row(
        "RAM",
        f"{stats['ram']}%",
        f"{thresholds['ram']}%",
        Text(ram_status, style=ram_color),
    )

    disk_color, disk_status = get_status_color(stats["disk"], thresholds["disk"])
    table.add_row(
        "Disk",
        f"{stats['disk']}%",
        f"{thresholds['disk']}%",
        Text(disk_status, style=disk_color),
    )

    console.print(table)
    console.print(f"\n[dim]Last update: {stats['timestamp']}[/dim]")
    console.print("[dim]Press Ctrl+C to stop monitoring[/dim]")


def monitor_loop(config):
    try:
        while True:
            stats = get_system_stats()
            if not stats:
                time.sleep(5)
                continue

            console.clear()
            display_system_stats(stats, config["thresholds"], config)

            has_alert, alert_message = check_thresholds(stats, config["thresholds"])

            if has_alert:
                console.print("\n[red]Sending alert...[/red]")
                send_telegram_alert(
                    config["telegram"]["token"],
                    config["telegram"]["chat_id"],
                    alert_message,
                )

            time.sleep(config["check_interval"])

    except KeyboardInterrupt:
        console.print("\n[yellow]Monitoring stopped[/yellow]")
    except Exception as e:
        console.print(f"\n[red]Unexpected error: {e}[/red]")


def is_tmux_running(session_name="server-health"):
    try:
        result = subprocess.run(
            ["tmux", "has-session", "-t", session_name],
            capture_output=True,
            check=False,
        )
        return result.returncode == 0
    except:
        return False


def start_with_tmux():
    try:
        subprocess.run(["which", "tmux"], check=True, capture_output=True)

        session_name = "server-health"

        script_path = os.path.abspath(__file__)
        command = f"python3 {script_path} --monitor"

        tmux_cmd = [
            "tmux",
            "new-session",
            "-d",
            "-s",
            session_name,
            "-c",
            os.getcwd(),
            command,
        ]

        subprocess.run(tmux_cmd, check=True)

        console.print(
            Panel.fit(
                f"[bold green]Script running in tmux![/bold green]\n\n"
                f"[bold cyan]Useful commands:[/bold cyan]\n"
                f"• View: [yellow]tmux attach -t {session_name}[/yellow]\n"
                f"• Exit: [yellow]Ctrl+B then D[/yellow]\n"
                f"• Stop: [yellow]tmux kill-session -t {session_name}[/yellow]",
                border_style="green",
            )
        )

    except subprocess.CalledProcessError:
        console.print("[red]tmux not installed! Please install tmux first:[/red]")
        console.print("[yellow]sudo apt update && sudo apt install tmux[/yellow]")
    except Exception as e:
        console.print(f"[red]Error running tmux: {e}[/red]")


def show_current_config(config):
    panel_content = f"""[bold blue]Current Configuration:[/bold blue]

[bold cyan]Telegram:[/bold cyan]
• Token: {config['telegram']['token'][:10]}...
• Chat ID: {config['telegram']['chat_id']}

[bold cyan]Thresholds:[/bold cyan]
• CPU: {config['thresholds']['cpu']}%
• RAM: {config['thresholds']['ram']}%
• Disk: {config['thresholds']['disk']}%

[bold cyan]Check Interval:[/bold cyan] {config['check_interval']} seconds

[bold cyan]Created:[/bold cyan] {config.get('created_at', 'Unknown')}"""

    console.print(Panel(panel_content, title="Configuration", border_style="blue"))


def main():
    console.clear()
    console.print(
        Panel.fit(
            "[bold blue]Server Health Monitor[/bold blue]\n"
            "Monitor server status and send Telegram alerts",
            border_style="blue",
        )
    )

    config_manager = ConfigManager()

    if "--monitor" in os.sys.argv:
        config = config_manager.load()
        if not config:
            console.print("[red]Error reading configuration![/red]")
            return
        monitor_loop(config)
        return

    if not config_manager.exists():
        console.print(
            "[yellow]Configuration file not found. Starting setup...[/yellow]"
        )
        config = interactive_setup()
        if not config:
            console.print("[red]Setup failed![/red]")
            return
    else:
        config = config_manager.load()
        if not config:
            console.print("[red]Error reading configuration![/red]")
            return

        if is_tmux_running():
            console.clear()
            console.print(
                Panel.fit(
                    "[bold blue]Server Health Monitor[/bold blue]\n"
                    "Monitor server status and send Telegram alerts",
                    border_style="blue",
                )
            )
            console.print(
                Panel.fit(
                    "[bold green]Script already running in tmux![/bold green]\n\n"
                    "[bold cyan]Useful commands:[/bold cyan]\n"
                    "• View: [yellow]tmux attach -t server-health[/yellow]\n"
                    "• Exit: [yellow]Ctrl+B then D[/yellow]\n"
                    "• Stop: [yellow]tmux kill-session -t server-health[/yellow]",
                    border_style="green",
                )
            )
            choice = Prompt.ask(
                "\n[bold green]What would you like to do?",
                choices=["view", "reconfigure", "kill", "exit"],
                default="view",
            )

            if choice == "view":
                os.system("tmux attach -t server-health")
                return
            elif choice == "reconfigure":
                subprocess.run(
                    ["tmux", "kill-session", "-t", "server-health"], check=False
                )
                config = interactive_setup()
                if not config:
                    console.print("[red]Reconfiguration failed![/red]")
                    return
            elif choice == "kill":
                subprocess.run(
                    ["tmux", "kill-session", "-t", "server-health"], check=False
                )
                console.print("[green]Session killed successfully![/green]")
                return
            else:
                return

    start_with_tmux()


if __name__ == "__main__":
    main()

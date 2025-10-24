# Server Health Monitor

Monitor server resources (CPU, RAM, Disk) and get Telegram alerts when thresholds are exceeded.

## Quick Start

```bash
pip install -r requirements.txt
python3 server_health.py
```

First run will ask for:
- Telegram bot token
- Chat ID  
- CPU/RAM/Disk thresholds
- Check interval

## Usage

```bash
# Start monitoring
python3 server_health.py

# View live stats
tmux attach -t server-health

# Stop monitoring
tmux kill-session -t server-health
```

## Alert Example

```
Server Alert!

CPU: 85% (threshold: 80%)

Top Processes:
Top CPU: python3 main.py (45.2%)

Time: 2025-01-27 10:30:45
```

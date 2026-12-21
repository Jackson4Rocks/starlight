import asyncio
import shlex
from ignis import utils

def send_notification(summary: str, body: str = None):
    if body:
        cmd = f"notify-send -a 'Starlight' {shlex.quote(summary)} {shlex.quote(body)}"
    else:
        cmd = f"notify-send -a 'Starlight' {shlex.quote(summary)}"
    asyncio.create_task(utils.exec_sh_async(cmd))
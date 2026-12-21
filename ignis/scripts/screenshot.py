from datetime import datetime
from pathlib import Path
import shutil
import subprocess

from scripts.send_notification import send_notification


def capture_screenshot(directory: Path | None = None) -> Path:
    grim = shutil.which("grim")
    wl_copy = shutil.which("wl-copy")
    missing = [
        name
        for name, executable in (("grim", grim), ("wl-copy", wl_copy))
        if executable is None
    ]
    if missing:
        error = RuntimeError(f"Missing screenshot tools: {', '.join(missing)}")
        send_notification("Screenshot failed", str(error))
        raise error

    screenshot_dir = directory or Path.home() / "Pictures" / "Screenshots"
    try:
        screenshot_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        send_notification("Screenshot failed", f"Could not create screenshot folder: {exc}")
        raise

    timestamp = datetime.now().strftime("%Y-%m-%d %H-%M-%S")
    path = screenshot_dir / f"Screenshot {timestamp}.png"
    suffix = 2
    while path.exists():
        path = screenshot_dir / f"Screenshot {timestamp} ({suffix}).png"
        suffix += 1

    try:
        subprocess.run([grim, str(path)], check=True)
    except (OSError, subprocess.SubprocessError) as exc:
        send_notification("Screenshot failed", f"Could not capture screenshot: {exc}")
        raise

    try:
        with path.open("rb") as image:
            subprocess.run([wl_copy, "--type", "image/png"], stdin=image, check=True)
    except (OSError, subprocess.SubprocessError) as exc:
        send_notification(
            "Screenshot saved",
            f'"{path.name}" was saved, but copying it to the clipboard failed: {exc}',
        )
        raise

    send_notification(
        "Screenshot captured",
        f'Screenshot "{path.name}" was captured and copied to clipboard.',
    )
    return path

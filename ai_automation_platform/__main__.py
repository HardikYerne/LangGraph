"""Start everything: python -m ai_automation_platform  (web page, Celery worker, Celery Beat)"""

import subprocess
import sys
import time

from . import config


def main():
    celery = [sys.executable, "-m", "celery", "-A", "ai_automation_platform.workers.celery_app"]
    commands = {
        "web": [sys.executable, "-m", "uvicorn", "ai_automation_platform.api.main:app", "--port", config.get("PORT")],
        "worker": [*celery, "worker", "--loglevel", "warning"],
        "beat": [*celery, "beat", "--loglevel", "warning", "--pidfile", ""],
    }
    processes = {name: subprocess.Popen(command, cwd=config.ROOT_DIR) for name, command in commands.items()}
    print(f"Open http://localhost:{config.get('PORT')}  (Ctrl+C stops everything)")
    try:
        while True:
            for name, process in processes.items():
                if process.poll() is not None:
                    raise SystemExit(f"The {name} process stopped. See the message above.")
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        for process in processes.values():
            process.terminate()
        for process in processes.values():
            process.wait(timeout=15)


if __name__ == "__main__":
    main()

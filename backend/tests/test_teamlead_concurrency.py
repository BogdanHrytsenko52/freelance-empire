"""Independent processes against a real file-backed SQLite database."""

import os
import subprocess
import sys
from pathlib import Path


def test_two_processes_cannot_apply_the_same_day_twice(tmp_path):
    backend = Path(__file__).resolve().parents[1]
    env = {
        **os.environ,
        "DJANGO_SETTINGS_MODULE": "config.settings",
        "DJANGO_SQLITE_PATH": str(tmp_path / "concurrency.sqlite3"),
        "GROQ_ENABLED": "False",
    }
    result = subprocess.run(
        [sys.executable, "manage.py", "migrate", "--noinput"],
        cwd=backend,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    setup = """import django; django.setup()
from django.utils import timezone
from datetime import timedelta
from simulation.calendar import get_clock
get_clock(now=timezone.now()-timedelta(hours=1))
"""
    subprocess.run(
        [sys.executable, "-c", setup], cwd=backend, env=env, check=True, timeout=20
    )
    worker = """import django; django.setup()
import time
from simulation.engine import SimulationEngine
from simulation.models import SimulationOperation
class Adapter:
    def process_day(self, *, game_day):
        time.sleep(0.2)
        SimulationOperation.objects.create(operation_key="once", game_day=game_day,
            company_identifier="test", operation_type="test")
        return 0
SimulationEngine(Adapter()).process_pending_days(max_days=1)
"""
    processes = [
        subprocess.Popen(
            [sys.executable, "-c", worker],
            cwd=backend,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        for _ in range(2)
    ]
    for process in processes:
        stdout, stderr = process.communicate(timeout=30)
        assert process.returncode == 0, stderr
    verify = """import django; django.setup()
from simulation.models import SimulationOperation, GameClock, GameDayRun
assert SimulationOperation.objects.count() == 1
assert GameClock.objects.get().last_processed_day == 1
assert GameDayRun.objects.get().status == "completed"
"""
    subprocess.run(
        [sys.executable, "-c", verify], cwd=backend, env=env, check=True, timeout=20
    )

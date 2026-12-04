"""Explicit separate worker process; never started by Django HTTP handling."""

import time

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Run ticks and refill contracts in a separate process. Stop with Ctrl+C."

    def add_arguments(self, parser):
        parser.add_argument("--interval", type=int, default=60)
        parser.add_argument("--max-days", type=int, default=7)

    def handle(self, *args, **options):
        if options["interval"] < 1 or options["max_days"] < 1:
            raise CommandError("Interval and max-days must be positive.")
        try:
            while True:
                try:
                    call_command("process_game_tick", max_days=options["max_days"])
                    # Network text generation is outside the tick transaction.
                    call_command("generate_contracts")
                except Exception:
                    self.stderr.write("Worker cycle failed; retrying on next interval.")
                time.sleep(options["interval"])
        except KeyboardInterrupt:
            self.stdout.write("Worker stopped.")

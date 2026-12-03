from contextvars import ContextVar

# Local execution context only; GameClock remains the single durable clock.
processing_day = ContextVar("processing_game_day", default=None)

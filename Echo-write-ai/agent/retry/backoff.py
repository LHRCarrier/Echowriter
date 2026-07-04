"""
Exponential backoff with jitter and time budget.
"""

import time
import random
from dataclasses import dataclass


@dataclass
class RetryConfig:
    max_retries: int = 3
    base_delay: float = 1.0
    max_delay: float = 30.0
    time_budget: float = 120.0


class BackoffStrategy:
    """Exponential backoff with jitter and time budget.

    Delay formula: min(base_delay * 2^attempt, max_delay) * (1 ± 0.3 jitter)
    Stops when max_retries exceeded OR time_budget exhausted.
    """

    def __init__(self, config: RetryConfig = None):
        self.config = config or RetryConfig()
        self._attempt = 0
        self._start_time: float = None

    @property
    def attempt(self) -> int:
        return self._attempt

    def should_retry(self) -> bool:
        if self._start_time is None:
            self._start_time = time.monotonic()
        attempts_exceeded = self._attempt >= self.config.max_retries
        time_exceeded = (time.monotonic() - self._start_time) > self.config.time_budget
        return not (attempts_exceeded or time_exceeded)

    def next_delay(self) -> float:
        delay = min(
            self.config.base_delay * (2 ** self._attempt),
            self.config.max_delay,
        )
        jitter = random.uniform(0, delay * 0.3)
        self._attempt += 1
        return delay + jitter

    def wait(self):
        time.sleep(self.next_delay())

    def reset(self):
        self._attempt = 0
        self._start_time = None

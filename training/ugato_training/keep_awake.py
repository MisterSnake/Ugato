"""Keep the machine working while a long run goes on.

On Windows the laptop can enter Modern Standby when the screen turns off, which
pauses background programs. While a run is inside `keep_awake()` it asks
Windows not to suspend the system. The screen may still turn off, and nothing
in the power settings changes: the request ends with the block or the process.
Elsewhere it does nothing.
"""

import sys
from collections.abc import Iterator
from contextlib import contextmanager

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001


def _set_execution_state(state: int) -> None:
    if sys.platform != "win32":
        return
    import ctypes

    # The state belongs to the calling thread: call this from the one that works.
    ctypes.windll.kernel32.SetThreadExecutionState(ctypes.c_uint32(state))


@contextmanager
def keep_awake() -> Iterator[None]:
    _set_execution_state(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
    try:
        yield
    finally:
        _set_execution_state(ES_CONTINUOUS)

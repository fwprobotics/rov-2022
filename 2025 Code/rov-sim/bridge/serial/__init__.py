"""Fake pyserial: bytes written go to the simulated Arduino instead of a COM port."""
import time

from rov.bridge import bridge

from . import serialutil, tools  # noqa: F401


class Serial:
    def __init__(self, port, baudrate=9600, timeout=None, **kw):
        self.timeout = timeout

    def write(self, data):
        bridge.write(bytes(data), time.time())
        return len(data)

    def read(self, size=1):
        return b""

    def readline(self):
        return b""

    def reset_input_buffer(self):        # nothing is buffered here, so there is nothing to throw away
        pass

    def reset_output_buffer(self):
        pass

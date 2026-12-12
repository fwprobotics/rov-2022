"""Glue between the fake `serial` module (used by the unmodified controller script) and the simulator."""


class Bridge:
    arduino = None   # set by sim_main before the controller script starts

    def write(self, data: bytes, now):
        if self.arduino is not None:
            self.arduino.feed(data, now)


bridge = Bridge()

"""Raspberry Pi bench agent adapter.

The Pi owns the bench: relay-switched DUT power, GPIO observation lines,
ADC/measurement instruments and the DUT serial port. This process talks to
the agent over the RemoteController protocol (loopback TCP by default).

Validation status: unverified. No bench run has been recorded; treat every
result produced through this adapter as unverified until the validation
guide's procedure has been performed and its evidence record committed.
"""

from __future__ import annotations

from hil.controllers.remote import RemoteController


class RaspberryPiController(RemoteController):
    kind = "raspberry_pi"
    validation = "unverified"

"""ESP32 bench agent adapter.

Here the ESP32 itself runs the bench agent (power switch, GPIO stimulus,
serial capture of a separate DUT). The host side uses the RemoteController
protocol unchanged.

Validation status: unverified. No bench run has been recorded; do not
describe results produced through this adapter as hardware-validated.
"""

from __future__ import annotations

from hil.controllers.remote import RemoteController


class Esp32Controller(RemoteController):
    kind = "esp32"
    validation = "unverified"

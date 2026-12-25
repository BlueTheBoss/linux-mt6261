"""Small SD v2 protocol fixture; deliberately not an MSDC register model."""

from dataclasses import dataclass
from enum import Enum


class SdProtocolError(ValueError):
    pass


class CardState(Enum):
    IDLE = "idle"
    READY = "ready"
    IDENTIFICATION = "identification"
    STANDBY = "standby"
    TRANSFER = "transfer"


@dataclass(frozen=True)
class SdResponse:
    kind: str
    value: object


class VirtualSdCard:
    """Deterministic SD v2 card state fixture for independent host tests.

    ``cid`` is the 16-byte CID bitstream as returned by the card protocol.
    It is intentionally not split into controller RESP registers because the
    MT6261's R2-to-RESP0..3 ordering has not been established.
    """

    def __init__(self, cid=bytes.fromhex("03534453443030344780000012345678"),
                 rca=0x1234, voltage_window=0x00300000,
                 high_capacity=True, ready_after=2,
                 fault_profile=None, image=None):
        if len(cid) != 16:
            raise ValueError("CID fixture must contain exactly 16 bytes")
        if not 1 <= rca <= 0xffff:
            raise ValueError("RCA fixture must be a nonzero 16-bit value")
        if ready_after < 1:
            raise ValueError("ready_after must be positive")
        self.cid = bytes(cid)
        self.rca = rca
        self.voltage_window = voltage_window & 0x00ffffff
        self.high_capacity = bool(high_capacity)
        self.ready_after = ready_after
        self.fault_profile = fault_profile
        self.image = image
        self.state = CardState.IDLE
        self.app_command_pending = False
        self.acmd41_argument = None
        self.acmd41_count = 0
        self.events = []

    def execute(self, opcode, argument=0, data=None):
        """Execute one SD-mode command and return its response or ``None``.

        Only CMD0, CMD2, CMD3, CMD7, CMD8, CMD16, CMD17, CMD24, CMD55 and
        ACMD41 are implemented. CMD16 is constrained to the 512-byte block
        size used by this fixture. CMD17/24 are single-sector helpers, not
        controller PIO. Other commands fail closed.
        """
        if not 0 <= opcode <= 63 or not 0 <= argument <= 0xffffffff:
            raise ValueError("command fields are outside their wire widths")
        app = self.app_command_pending
        self.app_command_pending = False
        event = {"opcode": opcode, "argument": argument, "state_before": self.state.value}

        if opcode == 0:
            self.state = CardState.IDLE
            self.acmd41_argument = None
            self.acmd41_count = 0
            self.app_command_pending = False
            response = None if self.fault_profile == "cmd0-no-response" else SdResponse("none", None)
        elif opcode == 8:
            if self.state is not CardState.IDLE:
                raise SdProtocolError("CMD8 is only modelled in idle state")
            vhs = (argument >> 8) & 0xf
            check = argument & 0xff
            if vhs != 1 or check != 0xaa:
                response = None
            elif self.fault_profile == "cmd8-bad-echo":
                response = SdResponse("R7", argument ^ 1)
            else:
                response = SdResponse("R7", argument & 0xfff)
        elif opcode == 55:
            idle = int(self.state is CardState.IDLE)
            self.app_command_pending = True
            response = SdResponse("R1", idle | (1 << 5))
        elif opcode == 41 and not app:
            raise SdProtocolError("ACMD41 requires CMD55 immediately before it")
        elif opcode == 41 and app:
            if self.state is not CardState.IDLE:
                raise SdProtocolError("ACMD41 is only modelled during initialization")
            if self.acmd41_argument is None:
                self.acmd41_argument = argument
            elif argument != self.acmd41_argument:
                raise SdProtocolError("ACMD41 argument changed during initialization")
            if argument & 0x00ffffff == 0:
                response = SdResponse("R3", self.voltage_window)
            elif not argument & self.voltage_window:
                response = None
            else:
                self.acmd41_count += 1
                ocr = self.voltage_window
                # SDHC/SDXC cards require HCS on the first ACMD41 before they
                # may leave busy. Standard-capacity cards ignore HCS.
                hcs_ready = not self.high_capacity or bool(argument & (1 << 30))
                if (self.acmd41_count >= self.ready_after and hcs_ready and
                        self.fault_profile != "acmd41-stays-busy"):
                    self.state = CardState.READY
                    ocr |= 1 << 31
                    if self.high_capacity:
                        ocr |= 1 << 30
                response = SdResponse("R3", ocr)
        elif opcode == 2:
            if self.state is not CardState.READY:
                raise SdProtocolError("CMD2 requires the card-ready state")
            self.state = CardState.IDENTIFICATION
            response = SdResponse("R2", self.cid)
        elif opcode == 3:
            if self.state is not CardState.IDENTIFICATION:
                raise SdProtocolError("CMD3 requires the identification state")
            self.state = CardState.STANDBY
            response = SdResponse("R6", self.rca << 16)
        elif opcode == 7:
            if self.state is not CardState.STANDBY or argument != self.rca << 16:
                raise SdProtocolError("CMD7 requires the published RCA in standby state")
            self.state = CardState.TRANSFER
            response = SdResponse("R1b", 0)
        elif opcode == 16:
            if self.state is not CardState.TRANSFER:
                raise SdProtocolError("CMD16 requires selected transfer state")
            if argument != 512:
                raise SdProtocolError("fixture only models 512-byte CMD16 blocks")
            response = SdResponse("R1", 0)
        elif opcode in (17, 24):
            if self.state is not CardState.TRANSFER:
                raise SdProtocolError("single-block I/O requires selected transfer state")
            if self.high_capacity:
                lba = argument
            elif argument % 512 == 0:
                lba = argument // 512
            else:
                raise SdProtocolError("standard-capacity address is not sector aligned")
            if self.image is None:
                raise SdProtocolError("no disposable virtual SD image is attached")
            if opcode == 17:
                if data is not None:
                    raise SdProtocolError("CMD17 does not accept write data")
                response = SdResponse("R1+DATA", self.image.read_sector(lba))
            else:
                if data is None:
                    raise SdProtocolError("CMD24 requires exactly one data block")
                self.image.write_sector(lba, data)
                self.image.sync()
                response = SdResponse("R1", 0)
        else:
            raise SdProtocolError("unsupported SD command %d" % opcode)

        event["state_after"] = self.state.value
        event["response"] = (None if response is None else
                             {"kind": response.kind,
                              "value": response.value.hex() if isinstance(response.value, bytes)
                              else response.value})
        self.events.append(event)
        return response

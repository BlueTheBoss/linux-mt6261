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


def sd_crc7_trailer(payload_15):
    """Compute SD left-aligned CRC7 + stop bit (1) for a 15-byte R2 payload."""
    if len(payload_15) != 15:
        raise ValueError("R2 CRC7 payload must be 15 bytes")
    crc = 0
    for value in payload_15:
        crc ^= value
        for _ in range(8):
            crc = ((crc << 1) ^ (0x12 if crc & 128 else 0)) & 255
    return crc | 1


def build_synthetic_cid(product=b"LVEMU", serial=0x01020304):
    """Build a 16-byte synthetic CID with valid CRC7 (never real card data)."""
    name = product.ljust(5, b" ")[:5]
    body = bytes((0x03, ord("L"), ord("V"))) + name + bytes((0x10,)) + serial.to_bytes(4, "big") + bytes((0x01, 0x9a))
    return body + bytes((sd_crc7_trailer(body),))


def build_synthetic_csd_v2(sectors=1024):
    """Build a 16-byte synthetic CSD v2 with valid CRC7 for ``sectors``."""
    if sectors < 1024 or sectors % 1024 != 0:
        raise ValueError("CSD v2 capacity must be a positive multiple of 1024 sectors (512 KiB)")
    c_size = (sectors // 1024) - 1
    if c_size > 0x3fffff:
        raise ValueError("CSD v2 C_SIZE overflow")
    value = 0
    value |= 1 << 126          # CSD_STRUCTURE = 1 (v2.0)
    value |= 0x0e << 112       # TAAC = 1 ms
    value |= 0x00 << 104       # NSAC = 0
    value |= 0x32 << 96        # TRAN_SPEED = 25 MHz
    value |= 0x5b5 << 84       # CCC
    value |= 9 << 80           # READ_BL_LEN = 512 B
    value |= 0 << 79           # READ_BL_PARTIAL = 0
    value |= (c_size & 0x3fffff) << 48
    value |= 1 << 46           # ERASE_BLK_EN = 1
    value |= 0x7f << 39        # SECTOR_SIZE = 128 blocks
    value |= 9 << 22           # WRITE_BL_LEN = 512 B
    raw15 = (value >> 8).to_bytes(15, "big")
    return raw15 + bytes((sd_crc7_trailer(raw15),))


class VirtualSdCard:
    """Deterministic SD v2 card state fixture for independent host tests.

    ``cid`` is the 16-byte CID bitstream as returned by the card protocol.
    Default synthetic CID uses valid CRC7 and never embeds a physical serial.
    """

    def __init__(self, cid=None,
                 rca=0x1234, voltage_window=0x00300000,
                 high_capacity=True, ready_after=2,
                 fault_profile=None, image=None, csd_sectors=None,
                 present=True):
        if cid is None:
            cid = build_synthetic_cid()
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
        self.csd_sectors = csd_sectors
        self.present = bool(present)
        self.state = CardState.IDLE
        self.app_command_pending = False
        self.acmd41_argument = None
        self.acmd41_count = 0
        self.events = []

    def _r1_status(self, ready_for_data=True):
        state_code = {
            CardState.IDLE: 0,
            CardState.READY: 1,
            CardState.IDENTIFICATION: 2,
            CardState.STANDBY: 3,
            CardState.TRANSFER: 4,
        }[self.state]
        return (state_code << 9) | ((1 << 8) if ready_for_data else 0)

    def _build_csd(self):
        sectors = self.csd_sectors
        if sectors is None and self.image is not None:
            raw = getattr(self.image, "sectors", None)
            if raw is not None and raw >= 1024 and raw % 1024 == 0:
                sectors = raw
        if sectors is None:
            sectors = 1024
        return build_synthetic_csd_v2(sectors)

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

        if not self.present:
            event.update({"response": None, "card_present": False})
            self.events.append(event)
            return None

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
        elif opcode == 9:
            if self.state is not CardState.STANDBY or argument != self.rca << 16:
                raise SdProtocolError("CMD9 requires the published RCA in standby state")
            response = SdResponse("R2", self._build_csd())
        elif opcode == 13 and app:
            if self.state is not CardState.TRANSFER or argument != 0:
                raise SdProtocolError("ACMD13 requires transfer state and zero argument")
            response = SdResponse("R1+DATA", bytes(64))
        elif opcode == 13:
            if argument != self.rca << 16:
                raise SdProtocolError("CMD13 requires the published RCA")
            response = SdResponse("R1", self._r1_status(ready_for_data=True))
        elif opcode == 51 and app:
            if self.state is not CardState.TRANSFER or argument != 0:
                raise SdProtocolError("ACMD51 requires transfer state and zero argument")
            # SD v2.0 SCR: SCR_STRUCTURE=0, SD_SPEC=2, SD_BUS_WIDTHS=0x5 (1|4 bit)
            response = SdResponse("R1+DATA", bytes((0x02, 0x05, 0, 0, 0, 0, 0, 0)))
        elif opcode == 6:
            if self.state is not CardState.TRANSFER or argument != 0x00fffff0:
                raise SdProtocolError("CMD6 supports read-only query 0x00fffff0 only")
            status = bytearray(64)
            # Group 1 supported functions: default speed (bit 0).
            status[13] = 0x01
            response = SdResponse("R1+DATA", bytes(status))
        elif opcode == 7:
            if self.state is not CardState.STANDBY or argument != self.rca << 16:
                raise SdProtocolError("CMD7 requires the published RCA in standby state")
            self.state = CardState.TRANSFER
            response = SdResponse("R1b", self._r1_status(ready_for_data=True))
        elif opcode == 16:
            if self.state is not CardState.TRANSFER:
                raise SdProtocolError("CMD16 requires selected transfer state")
            if argument != 512:
                raise SdProtocolError("fixture only models 512-byte CMD16 blocks")
            response = SdResponse("R1", self._r1_status(ready_for_data=True))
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

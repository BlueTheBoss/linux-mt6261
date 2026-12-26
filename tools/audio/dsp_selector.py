"""Pure models of the stock and legacy DSP selector request words.

The stock operation models ARM's 32-bit register LSL followed by STRH. The
legacy operation models the C port's 16-bit mode argument and low-nibble mask.
"""

ARM_REGISTER_MAX = 0xFFFFFFFF
HALFWORD_MASK = 0xFFFF
BUSY_BIT = 0x8000


def _selector_register(selector: int) -> int:
    """Validate an integer selector representable in a 32-bit ARM register."""
    if type(selector) is not int or not 0 <= selector <= ARM_REGISTER_MAX:
        raise ValueError("selector must be an integer in 0..0xFFFFFFFF")
    return selector


def stock_word(selector: int) -> int:
    """Return stock ``STRH((1 << r5) | 0x8000)`` value for an ARM register.

    ARM's register-controlled LSL uses the low eight bits of the shift
    operand. A zero shift preserves the source; shifts of 32 or greater
    produce zero. The stock store is a halfword, so higher result bits vanish.
    """
    selector = _selector_register(selector)
    shift = selector & 0xFF
    if shift == 0:
        bit = 1
    elif shift < 32:
        bit = (1 << shift) & ARM_REGISTER_MAX
    else:
        bit = 0
    return (bit | BUSY_BIT) & HALFWORD_MASK


def legacy_word(selector: int) -> int:
    """Return the legacy C-port word after its ``mode & 0x0F`` mask.

    The legacy handshake accepts a ``uint16_t mode`` then computes a 32-bit
    ``1u << (mode & 0x0F)`` and writes the low halfword. High input bits are
    narrowed away at the C parameter boundary; the low nibble is unchanged.
    """
    selector = _selector_register(selector)
    mode = selector & HALFWORD_MASK
    return ((1 << (mode & 0x0F)) | BUSY_BIT) & HALFWORD_MASK

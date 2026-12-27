"""Unit tests for the MT6261 external AHB cache & static MPU functional model."""

import unittest

from lavemu.cache import AhbCacheMpuModel, AhbMpuMmioDevice, CacheMpuFault
from lavemu.bus import MmioFault


class AhbCacheMpuModelTests(unittest.TestCase):
    def _configure_nor_xip_cache(self, m: AhbCacheMpuModel):
        # Exact verified sequence from references/re-mt6261/firmware/main.c:3637-3655
        m.reg_write(AhbCacheMpuModel.MPU_RSTART_BASE + 4, 4, 0x10000000 | 0x180)
        m.reg_write(AhbCacheMpuModel.MPU_REND_BASE + 4, 4, 0x10200000)
        m.reg_write(AhbCacheMpuModel.CACHE_EN, 4, 1 << 1)
        m.reg_write(AhbCacheMpuModel.CACHE_OP, 4, 3)
        m.reg_write(AhbCacheMpuModel.CACHE_CON, 2, 0x0D)

    def test_stale_line_detected_without_invalidation_and_fixed_by_cache_op_3(self):
        m = AhbCacheMpuModel(line_size=32)
        self._configure_nor_xip_cache(m)
        backing = bytearray(b"A" * 64)

        # Cold miss populates cache line with 'A'
        self.assertEqual(m.read_bytes(backing, 0x10000000, 0x10000000, 4), b"AAAA")
        self.assertEqual(m.misses, 1)
        self.assertEqual(m.hits, 0)

        # External SFI/DMA write mutates backing memory directly behind cache's back
        backing[0:4] = b"BBBB"

        # Without CACHE_OP=3 invalidate, CPU MUST see stale 'AAAA' (real fault detection!)
        self.assertEqual(m.read_bytes(backing, 0x10000000, 0x10000000, 4), b"AAAA")
        self.assertEqual(m.hits, 1)

        # Issuing CACHE_OP=3 invalidates all lines; next read sees fresh 'BBBB'
        m.reg_write(AhbCacheMpuModel.CACHE_OP, 4, 3)
        self.assertEqual(m.invalidations, 2)
        self.assertEqual(m.read_bytes(backing, 0x10000000, 0x10000000, 4), b"BBBB")
        self.assertEqual(m.misses, 2)

    def test_uncached_mmio_and_dma_regions_bypass_cache(self):
        m = AhbCacheMpuModel(line_size=32)
        self._configure_nor_xip_cache(m)
        dma = bytearray(b"1111")
        self.assertEqual(m.read_bytes(dma, 0x00100000, 0x00100000, 4), b"1111")
        dma[0:4] = b"2222"
        self.assertEqual(m.read_bytes(dma, 0x00100000, 0x00100000, 4), b"2222")
        self.assertEqual(m.bypasses, 2)
        self.assertEqual(m.hits, 0)

    def test_invalid_cache_op_and_width_fail_closed(self):
        m = AhbCacheMpuModel()
        with self.assertRaises(CacheMpuFault):
            m.reg_write(AhbCacheMpuModel.CACHE_OP, 4, 99)
        with self.assertRaises(CacheMpuFault):
            m.reg_write(AhbCacheMpuModel.CACHE_EN, 2, 1)
        with self.assertRaises(CacheMpuFault):
            m.reg_write(0xA0539999, 4, 0)

    def test_mpu_static_region_bounds_and_attr(self):
        m = AhbCacheMpuModel()
        self._configure_nor_xip_cache(m)
        self.assertTrue(m.mpu_enabled)
        self.assertEqual(m.regions[1].start_addr, 0x10000000)
        self.assertEqual(m.regions[1].attr, 0x180)
        self.assertTrue(m.regions[1].contains(0x1000A5B0))
        self.assertFalse(m.regions[1].contains(0x10200000))
        self.assertFalse(m.regions[1].contains(0x00008000))

    def test_mmio_device_and_overlap_detection(self):
        from lavemu.bus import BootMemorySetup
        m = AhbCacheMpuModel(line_size=32)
        setup = BootMemorySetup(cache_model=m)
        mpu_dev = AhbMpuMmioDevice(m)

        # Configure NOR XIP cache via real MMIO bus addresses
        mpu_dev.write(0xA0540004, 4, 0x10000000 | 0x180)
        mpu_dev.write(0xA0540044, 4, 0x10200000)
        setup.write(AhbCacheMpuModel.CACHE_EN, 4, 1 << 1)
        setup.write(AhbCacheMpuModel.CACHE_OP, 4, 3)
        setup.write(AhbCacheMpuModel.CACHE_CON, 2, 0x0D)

        self.assertEqual(mpu_dev.read(0xA0540004, 4), 0x10000180)
        self.assertEqual(setup.read(AhbCacheMpuModel.CACHE_CON, 2), 0x0D)
        self.assertEqual(setup.read(AhbCacheMpuModel.CACHE_EN, 4), 2)
        self.assertEqual(m.check_overlap(), [])

        # Overlapping region 2 should be reported explicitly
        mpu_dev.write(0xA0540008, 4, 0x10100000 | 0x180)
        mpu_dev.write(0xA0540048, 4, 0x10300000)
        self.assertEqual(m.check_overlap(), [(1, 2)])

        # Invalid width on MPU bank raises MmioFault
        with self.assertRaises(MmioFault):
            mpu_dev.write(0xA0540004, 2, 0)


if __name__ == "__main__":
    unittest.main()

"""Visible regression suite for pricing.quote (read-only)."""
import unittest
from pricing import quote


class QuoteTests(unittest.TestCase):
    def test_quote_000_u19_q37_d0_t0(self):
        self.assertEqual(quote(19, 37, 0, 0), 703)

    def test_quote_001_u5_q17_d0_t0(self):
        self.assertEqual(quote(5, 17, 0, 0), 85)

    def test_quote_002_u5_q32_d0_t0(self):
        self.assertEqual(quote(5, 32, 0, 0), 160)

    def test_quote_003_u10001_q25_d50_t1000(self):
        self.assertEqual(quote(10001, 25, 50, 1000), 137513)

    def test_quote_004_u99_q7_d0_t0(self):
        self.assertEqual(quote(99, 7, 0, 0), 693)

    def test_quote_005_u1_q25_d0_t1000(self):
        self.assertEqual(quote(1, 25, 0, 1000), 28)

    def test_quote_006_u4999_q39_d0_t0(self):
        self.assertEqual(quote(4999, 39, 0, 0), 194961)

    def test_quote_007_u1_q29_d0_t0(self):
        self.assertEqual(quote(1, 29, 0, 0), 29)

    def test_quote_008_u250_q15_d0_t0(self):
        self.assertEqual(quote(250, 15, 0, 0), 3750)

    def test_quote_009_u5_q21_d0_t0(self):
        self.assertEqual(quote(5, 21, 0, 0), 105)

    def test_quote_010_u1_q2_d0_t0(self):
        self.assertEqual(quote(1, 2, 0, 0), 2)

    def test_quote_011_u1_q35_d0_t0(self):
        self.assertEqual(quote(1, 35, 0, 0), 35)

    def test_quote_012_u1_q25_d0_t0(self):
        self.assertEqual(quote(1, 25, 0, 0), 25)

    def test_quote_013_u99_q28_d0_t0(self):
        self.assertEqual(quote(99, 28, 0, 0), 2772)

    def test_quote_014_u1_q34_d0_t0(self):
        self.assertEqual(quote(1, 34, 0, 0), 34)

    def test_quote_015_u99_q29_d0_t0(self):
        self.assertEqual(quote(99, 29, 0, 0), 2871)

    def test_quote_016_u10001_q36_d0_t0(self):
        self.assertEqual(quote(10001, 36, 0, 0), 360036)

    def test_quote_017_u99_q23_d0_t0(self):
        self.assertEqual(quote(99, 23, 0, 0), 2277)

    def test_quote_018_u99_q15_d0_t0(self):
        self.assertEqual(quote(99, 15, 0, 0), 1485)

    def test_quote_019_u10001_q19_d0_t0(self):
        self.assertEqual(quote(10001, 19, 0, 0), 190019)

    def test_quote_020_u1_q27_d0_t0(self):
        self.assertEqual(quote(1, 27, 0, 0), 27)

    def test_quote_021_u5_q12_d0_t0(self):
        self.assertEqual(quote(5, 12, 0, 0), 60)

    def test_quote_022_u5_q22_d33_t825(self):
        self.assertEqual(quote(5, 22, 33, 825), 80)

    def test_quote_023_u4999_q33_d0_t0(self):
        self.assertEqual(quote(4999, 33, 0, 0), 164967)

    def test_quote_024_u99_q20_d0_t0(self):
        self.assertEqual(quote(99, 20, 0, 0), 1980)

    def test_quote_025_u250_q38_d0_t0(self):
        self.assertEqual(quote(250, 38, 0, 0), 9500)

    def test_quote_026_u10001_q33_d0_t0(self):
        self.assertEqual(quote(10001, 33, 0, 0), 330033)

    def test_quote_027_u4999_q38_d0_t0(self):
        self.assertEqual(quote(4999, 38, 0, 0), 189962)

    def test_quote_028_u10001_q16_d0_t200(self):
        self.assertEqual(quote(10001, 16, 0, 200), 163216)

    def test_quote_029_u4999_q27_d0_t0(self):
        self.assertEqual(quote(4999, 27, 0, 0), 134973)

    def test_quote_030_u19_q24_d0_t0(self):
        self.assertEqual(quote(19, 24, 0, 0), 456)

    def test_quote_031_u1299_q6_d0_t0(self):
        self.assertEqual(quote(1299, 6, 0, 0), 7794)

    def test_quote_032_u10001_q33_d0_t0(self):
        self.assertEqual(quote(10001, 33, 0, 0), 330033)

    def test_quote_033_u5_q11_d0_t0(self):
        self.assertEqual(quote(5, 11, 0, 0), 55)

    def test_quote_034_u4999_q24_d0_t0(self):
        self.assertEqual(quote(4999, 24, 0, 0), 119976)

    def test_quote_035_u10001_q2_d0_t0(self):
        self.assertEqual(quote(10001, 2, 0, 0), 20002)

    def test_quote_036_u10001_q3_d0_t0(self):
        self.assertEqual(quote(10001, 3, 0, 0), 30003)

    def test_quote_037_u250_q40_d0_t0(self):
        self.assertEqual(quote(250, 40, 0, 0), 10000)

    def test_quote_038_u4999_q11_d0_t0(self):
        self.assertEqual(quote(4999, 11, 0, 0), 54989)

    def test_quote_039_u19_q33_d0_t0(self):
        self.assertEqual(quote(19, 33, 0, 0), 627)

    def test_quote_040_u99_q1_d0_t0(self):
        self.assertEqual(quote(99, 1, 0, 0), 99)

    def test_quote_041_u99_q26_d50_t725(self):
        self.assertEqual(quote(99, 26, 50, 725), 1380)

    def test_quote_042_u1299_q37_d0_t0(self):
        self.assertEqual(quote(1299, 37, 0, 0), 48063)

    def test_quote_043_u1299_q30_d0_t0(self):
        self.assertEqual(quote(1299, 30, 0, 0), 38970)

    def test_quote_044_u250_q36_d0_t0(self):
        self.assertEqual(quote(250, 36, 0, 0), 9000)

    def test_quote_045_u1_q25_d0_t0(self):
        self.assertEqual(quote(1, 25, 0, 0), 25)

    def test_quote_046_u19_q34_d0_t0(self):
        self.assertEqual(quote(19, 34, 0, 0), 646)

    def test_quote_047_u99_q28_d0_t0(self):
        self.assertEqual(quote(99, 28, 0, 0), 2772)

    def test_quote_048_u1_q31_d0_t0(self):
        self.assertEqual(quote(1, 31, 0, 0), 31)

    def test_quote_049_u1299_q37_d0_t0(self):
        self.assertEqual(quote(1299, 37, 0, 0), 48063)

    def test_quote_050_u99_q33_d0_t0(self):
        self.assertEqual(quote(99, 33, 0, 0), 3267)

    def test_quote_051_u10001_q23_d0_t1000(self):
        self.assertEqual(quote(10001, 23, 0, 1000), 253025)

    def test_quote_052_u4999_q23_d0_t0(self):
        self.assertEqual(quote(4999, 23, 0, 0), 114977)

    def test_quote_053_u1_q35_d0_t0(self):
        self.assertEqual(quote(1, 35, 0, 0), 35)

    def test_quote_054_u1299_q30_d0_t0(self):
        self.assertEqual(quote(1299, 30, 0, 0), 38970)

    def test_quote_055_u1_q15_d0_t0(self):
        self.assertEqual(quote(1, 15, 0, 0), 15)

    def test_quote_056_u19_q36_d0_t0(self):
        self.assertEqual(quote(19, 36, 0, 0), 684)

    def test_quote_057_u19_q6_d0_t0(self):
        self.assertEqual(quote(19, 6, 0, 0), 114)

    def test_quote_058_u250_q3_d0_t0(self):
        self.assertEqual(quote(250, 3, 0, 0), 750)

    def test_quote_059_u5_q6_d0_t0(self):
        self.assertEqual(quote(5, 6, 0, 0), 30)

    def test_quote_060_u10001_q1_d50_t200(self):
        self.assertEqual(quote(10001, 1, 50, 200), 5100)

    def test_quote_061_u250_q16_d0_t0(self):
        self.assertEqual(quote(250, 16, 0, 0), 4000)

    def test_quote_062_u250_q8_d0_t0(self):
        self.assertEqual(quote(250, 8, 0, 0), 2000)

    def test_quote_063_u19_q23_d0_t0(self):
        self.assertEqual(quote(19, 23, 0, 0), 437)

    def test_quote_064_u250_q5_d0_t0(self):
        self.assertEqual(quote(250, 5, 0, 0), 1250)

    def test_quote_065_u19_q11_d0_t0(self):
        self.assertEqual(quote(19, 11, 0, 0), 209)

    def test_quote_066_u250_q34_d0_t0(self):
        self.assertEqual(quote(250, 34, 0, 0), 8500)

    def test_quote_067_u19_q18_d0_t0(self):
        self.assertEqual(quote(19, 18, 0, 0), 342)

    def test_quote_068_u250_q30_d0_t0(self):
        self.assertEqual(quote(250, 30, 0, 0), 7500)

    def test_quote_069_u1299_q32_d0_t0(self):
        self.assertEqual(quote(1299, 32, 0, 0), 41568)

    def test_quote_070_u10001_q8_d0_t0(self):
        self.assertEqual(quote(10001, 8, 0, 0), 80008)

    def test_quote_071_u1_q20_d0_t0(self):
        self.assertEqual(quote(1, 20, 0, 0), 20)

    def test_quote_072_u4999_q22_d0_t0(self):
        self.assertEqual(quote(4999, 22, 0, 0), 109978)

    def test_quote_073_u4999_q13_d0_t0(self):
        self.assertEqual(quote(4999, 13, 0, 0), 64987)

    def test_quote_074_u5_q17_d0_t825(self):
        self.assertEqual(quote(5, 17, 0, 825), 92)

    def test_quote_075_u99_q39_d0_t0(self):
        self.assertEqual(quote(99, 39, 0, 0), 3861)

    def test_quote_076_u4999_q2_d0_t0(self):
        self.assertEqual(quote(4999, 2, 0, 0), 9998)

    def test_quote_077_u99_q2_d0_t0(self):
        self.assertEqual(quote(99, 2, 0, 0), 198)

    def test_quote_078_u4999_q10_d0_t0(self):
        self.assertEqual(quote(4999, 10, 0, 0), 49990)

    def test_quote_079_u10001_q33_d5_t725(self):
        self.assertEqual(quote(10001, 33, 5, 725), 336262)

    def test_quote_080_u4999_q35_d0_t0(self):
        self.assertEqual(quote(4999, 35, 0, 0), 174965)

    def test_quote_081_u99_q34_d0_t0(self):
        self.assertEqual(quote(99, 34, 0, 0), 3366)

    def test_quote_082_u10001_q15_d0_t0(self):
        self.assertEqual(quote(10001, 15, 0, 0), 150015)

    def test_quote_083_u1_q26_d0_t0(self):
        self.assertEqual(quote(1, 26, 0, 0), 26)

    def test_quote_084_u1299_q28_d0_t0(self):
        self.assertEqual(quote(1299, 28, 0, 0), 36372)

    def test_quote_085_u1_q20_d0_t0(self):
        self.assertEqual(quote(1, 20, 0, 0), 20)

    def test_quote_086_u19_q14_d0_t0(self):
        self.assertEqual(quote(19, 14, 0, 0), 266)

    def test_quote_087_u1_q20_d0_t0(self):
        self.assertEqual(quote(1, 20, 0, 0), 20)

    def test_quote_088_u5_q5_d0_t0(self):
        self.assertEqual(quote(5, 5, 0, 0), 25)

    def test_quote_089_u250_q20_d0_t0(self):
        self.assertEqual(quote(250, 20, 0, 0), 5000)

    def test_quote_090_u19_q27_d0_t0(self):
        self.assertEqual(quote(19, 27, 0, 0), 513)

    def test_quote_091_u250_q9_d0_t0(self):
        self.assertEqual(quote(250, 9, 0, 0), 2250)

    def test_quote_092_u1_q36_d0_t0(self):
        self.assertEqual(quote(1, 36, 0, 0), 36)

    def test_quote_093_u1_q38_d0_t0(self):
        self.assertEqual(quote(1, 38, 0, 0), 38)

    def test_quote_094_u99_q37_d0_t0(self):
        self.assertEqual(quote(99, 37, 0, 0), 3663)

    def test_quote_095_u10001_q11_d0_t0(self):
        self.assertEqual(quote(10001, 11, 0, 0), 110011)

    def test_quote_096_u1_q25_d0_t0(self):
        self.assertEqual(quote(1, 25, 0, 0), 25)

    def test_quote_097_u1299_q7_d0_t725(self):
        self.assertEqual(quote(1299, 7, 0, 725), 9752)

    def test_quote_098_u4999_q38_d10_t2000(self):
        self.assertEqual(quote(4999, 38, 10, 2000), 205159)

    def test_quote_099_u99_q32_d0_t0(self):
        self.assertEqual(quote(99, 32, 0, 0), 3168)

    def test_quote_100_u5_q25_d0_t0(self):
        self.assertEqual(quote(5, 25, 0, 0), 125)

    def test_quote_101_u250_q33_d0_t0(self):
        self.assertEqual(quote(250, 33, 0, 0), 8250)

    def test_quote_102_u10001_q2_d0_t0(self):
        self.assertEqual(quote(10001, 2, 0, 0), 20002)

    def test_quote_103_u1299_q40_d0_t0(self):
        self.assertEqual(quote(1299, 40, 0, 0), 51960)

    def test_quote_104_u4999_q19_d0_t0(self):
        self.assertEqual(quote(4999, 19, 0, 0), 94981)

    def test_quote_105_u1_q11_d0_t0(self):
        self.assertEqual(quote(1, 11, 0, 0), 11)

    def test_quote_106_u99_q21_d0_t0(self):
        self.assertEqual(quote(99, 21, 0, 0), 2079)

    def test_quote_107_u19_q22_d0_t0(self):
        self.assertEqual(quote(19, 22, 0, 0), 418)

    def test_quote_108_u4999_q14_d0_t0(self):
        self.assertEqual(quote(4999, 14, 0, 0), 69986)

    def test_quote_109_u250_q7_d0_t0(self):
        self.assertEqual(quote(250, 7, 0, 0), 1750)

    def test_quote_110_u4999_q36_d0_t0(self):
        self.assertEqual(quote(4999, 36, 0, 0), 179964)

    def test_quote_111_u1299_q35_d0_t0(self):
        self.assertEqual(quote(1299, 35, 0, 0), 45465)

    def test_quote_112_u10001_q35_d0_t0(self):
        self.assertEqual(quote(10001, 35, 0, 0), 350035)

    def test_quote_113_u99_q5_d0_t0(self):
        self.assertEqual(quote(99, 5, 0, 0), 495)

    def test_quote_114_u1_q6_d0_t0(self):
        self.assertEqual(quote(1, 6, 0, 0), 6)

    def test_quote_115_u19_q11_d0_t0(self):
        self.assertEqual(quote(19, 11, 0, 0), 209)

    def test_quote_116_u19_q35_d0_t0(self):
        self.assertEqual(quote(19, 35, 0, 0), 665)

    def test_quote_117_u1299_q39_d10_t825(self):
        self.assertEqual(quote(1299, 39, 10, 825), 49357)

    def test_quote_118_u250_q24_d0_t0(self):
        self.assertEqual(quote(250, 24, 0, 0), 6000)

    def test_quote_119_u1299_q22_d0_t0(self):
        self.assertEqual(quote(1299, 22, 0, 0), 28578)

    def test_quote_120_u250_q16_d0_t200(self):
        self.assertEqual(quote(250, 16, 0, 200), 4080)

    def test_quote_121_u10001_q9_d0_t0(self):
        self.assertEqual(quote(10001, 9, 0, 0), 90009)

    def test_quote_122_u5_q21_d0_t0(self):
        self.assertEqual(quote(5, 21, 0, 0), 105)

    def test_quote_123_u1_q27_d0_t0(self):
        self.assertEqual(quote(1, 27, 0, 0), 27)

    def test_quote_124_u5_q25_d0_t0(self):
        self.assertEqual(quote(5, 25, 0, 0), 125)

    def test_quote_125_u19_q9_d0_t0(self):
        self.assertEqual(quote(19, 9, 0, 0), 171)

    def test_quote_126_u1299_q8_d0_t0(self):
        self.assertEqual(quote(1299, 8, 0, 0), 10392)

    def test_quote_127_u4999_q5_d0_t0(self):
        self.assertEqual(quote(4999, 5, 0, 0), 24995)

    def test_quote_128_u99_q37_d0_t0(self):
        self.assertEqual(quote(99, 37, 0, 0), 3663)

    def test_quote_129_u5_q18_d0_t0(self):
        self.assertEqual(quote(5, 18, 0, 0), 90)

    def test_quote_130_u1299_q19_d0_t0(self):
        self.assertEqual(quote(1299, 19, 0, 0), 24681)

    def test_quote_131_u5_q30_d0_t0(self):
        self.assertEqual(quote(5, 30, 0, 0), 150)

    def test_quote_132_u250_q7_d0_t0(self):
        self.assertEqual(quote(250, 7, 0, 0), 1750)

    def test_quote_133_u1_q19_d0_t0(self):
        self.assertEqual(quote(1, 19, 0, 0), 19)

    def test_quote_134_u1_q40_d0_t0(self):
        self.assertEqual(quote(1, 40, 0, 0), 40)

    def test_quote_135_u1_q6_d0_t0(self):
        self.assertEqual(quote(1, 6, 0, 0), 6)

    def test_quote_136_u1_q13_d15_t200(self):
        self.assertEqual(quote(1, 13, 15, 200), 11)

    def test_quote_137_u99_q38_d0_t0(self):
        self.assertEqual(quote(99, 38, 0, 0), 3762)

    def test_quote_138_u4999_q11_d0_t0(self):
        self.assertEqual(quote(4999, 11, 0, 0), 54989)

    def test_quote_139_u5_q29_d0_t0(self):
        self.assertEqual(quote(5, 29, 0, 0), 145)

    def test_quote_140_u19_q16_d0_t0(self):
        self.assertEqual(quote(19, 16, 0, 0), 304)

    def test_quote_141_u19_q7_d0_t0(self):
        self.assertEqual(quote(19, 7, 0, 0), 133)

    def test_quote_142_u4999_q25_d0_t0(self):
        self.assertEqual(quote(4999, 25, 0, 0), 124975)

    def test_quote_143_u250_q36_d0_t2000(self):
        self.assertEqual(quote(250, 36, 0, 2000), 10800)

    def test_quote_144_u250_q31_d0_t0(self):
        self.assertEqual(quote(250, 31, 0, 0), 7750)

    def test_quote_145_u1299_q7_d0_t0(self):
        self.assertEqual(quote(1299, 7, 0, 0), 9093)

    def test_quote_146_u99_q21_d0_t0(self):
        self.assertEqual(quote(99, 21, 0, 0), 2079)

    def test_quote_147_u1_q2_d0_t0(self):
        self.assertEqual(quote(1, 2, 0, 0), 2)

    def test_quote_148_u1_q19_d0_t0(self):
        self.assertEqual(quote(1, 19, 0, 0), 19)

    def test_quote_149_u1299_q29_d0_t0(self):
        self.assertEqual(quote(1299, 29, 0, 0), 37671)

    def test_quote_150_u4999_q21_d0_t0(self):
        self.assertEqual(quote(4999, 21, 0, 0), 104979)

    def test_quote_151_u4999_q5_d0_t0(self):
        self.assertEqual(quote(4999, 5, 0, 0), 24995)

    def test_quote_152_u5_q21_d0_t0(self):
        self.assertEqual(quote(5, 21, 0, 0), 105)

    def test_quote_153_u10001_q8_d0_t0(self):
        self.assertEqual(quote(10001, 8, 0, 0), 80008)

    def test_quote_154_u250_q14_d0_t0(self):
        self.assertEqual(quote(250, 14, 0, 0), 3500)

    def test_quote_155_u10001_q23_d50_t2000(self):
        self.assertEqual(quote(10001, 23, 50, 2000), 138013)

    def test_quote_156_u250_q12_d0_t0(self):
        self.assertEqual(quote(250, 12, 0, 0), 3000)

    def test_quote_157_u99_q20_d0_t0(self):
        self.assertEqual(quote(99, 20, 0, 0), 1980)

    def test_quote_158_u99_q16_d0_t0(self):
        self.assertEqual(quote(99, 16, 0, 0), 1584)

    def test_quote_159_u1299_q6_d0_t0(self):
        self.assertEqual(quote(1299, 6, 0, 0), 7794)

    def test_quote_160_u250_q6_d0_t0(self):
        self.assertEqual(quote(250, 6, 0, 0), 1500)

    def test_quote_161_u10001_q6_d0_t0(self):
        self.assertEqual(quote(10001, 6, 0, 0), 60006)

    def test_quote_162_u1299_q15_d0_t0(self):
        self.assertEqual(quote(1299, 15, 0, 0), 19485)

    def test_quote_163_u4999_q20_d0_t0(self):
        self.assertEqual(quote(4999, 20, 0, 0), 99980)

    def test_quote_164_u1_q21_d0_t0(self):
        self.assertEqual(quote(1, 21, 0, 0), 21)

    def test_quote_165_u19_q21_d0_t0(self):
        self.assertEqual(quote(19, 21, 0, 0), 399)

    def test_quote_166_u250_q16_d0_t2000(self):
        self.assertEqual(quote(250, 16, 0, 2000), 4800)

    def test_quote_167_u1299_q7_d0_t0(self):
        self.assertEqual(quote(1299, 7, 0, 0), 9093)

    def test_quote_168_u5_q16_d0_t0(self):
        self.assertEqual(quote(5, 16, 0, 0), 80)

    def test_quote_169_u99_q2_d0_t0(self):
        self.assertEqual(quote(99, 2, 0, 0), 198)

    def test_quote_170_u99_q26_d0_t0(self):
        self.assertEqual(quote(99, 26, 0, 0), 2574)

    def test_quote_171_u5_q18_d0_t0(self):
        self.assertEqual(quote(5, 18, 0, 0), 90)

    def test_quote_172_u5_q5_d0_t0(self):
        self.assertEqual(quote(5, 5, 0, 0), 25)

    def test_quote_173_u1_q1_d0_t0(self):
        self.assertEqual(quote(1, 1, 0, 0), 1)

    def test_quote_174_u10001_q31_d12_t825(self):
        self.assertEqual(quote(10001, 31, 12, 825), 295335)

    def test_quote_175_u19_q7_d0_t0(self):
        self.assertEqual(quote(19, 7, 0, 0), 133)

    def test_quote_176_u1299_q5_d0_t0(self):
        self.assertEqual(quote(1299, 5, 0, 0), 6495)

    def test_quote_177_u19_q12_d0_t0(self):
        self.assertEqual(quote(19, 12, 0, 0), 228)

    def test_quote_178_u19_q10_d0_t0(self):
        self.assertEqual(quote(19, 10, 0, 0), 190)

    def test_quote_179_u1299_q20_d0_t0(self):
        self.assertEqual(quote(1299, 20, 0, 0), 25980)

    def test_quote_180_u5_q33_d0_t0(self):
        self.assertEqual(quote(5, 33, 0, 0), 165)

    def test_quote_181_u250_q9_d0_t0(self):
        self.assertEqual(quote(250, 9, 0, 0), 2250)

    def test_quote_182_u99_q10_d0_t0(self):
        self.assertEqual(quote(99, 10, 0, 0), 990)

    def test_quote_183_u1_q21_d0_t0(self):
        self.assertEqual(quote(1, 21, 0, 0), 21)

    def test_quote_184_u99_q12_d0_t0(self):
        self.assertEqual(quote(99, 12, 0, 0), 1188)

    def test_quote_185_u250_q28_d0_t0(self):
        self.assertEqual(quote(250, 28, 0, 0), 7000)

    def test_quote_186_u19_q4_d0_t0(self):
        self.assertEqual(quote(19, 4, 0, 0), 76)

    def test_quote_187_u99_q17_d0_t0(self):
        self.assertEqual(quote(99, 17, 0, 0), 1683)

    def test_quote_188_u5_q29_d0_t0(self):
        self.assertEqual(quote(5, 29, 0, 0), 145)

    def test_quote_189_u250_q35_d0_t1000(self):
        self.assertEqual(quote(250, 35, 0, 1000), 9625)

    def test_quote_190_u10001_q35_d0_t0(self):
        self.assertEqual(quote(10001, 35, 0, 0), 350035)

    def test_quote_191_u10001_q1_d0_t0(self):
        self.assertEqual(quote(10001, 1, 0, 0), 10001)

    def test_quote_192_u4999_q22_d0_t0(self):
        self.assertEqual(quote(4999, 22, 0, 0), 109978)

    def test_quote_193_u10001_q2_d10_t825(self):
        self.assertEqual(quote(10001, 2, 10, 825), 19487)

    def test_quote_194_u4999_q37_d0_t0(self):
        self.assertEqual(quote(4999, 37, 0, 0), 184963)

    def test_quote_195_u1_q4_d0_t0(self):
        self.assertEqual(quote(1, 4, 0, 0), 4)

    def test_quote_196_u1299_q38_d0_t0(self):
        self.assertEqual(quote(1299, 38, 0, 0), 49362)

    def test_quote_197_u19_q38_d0_t0(self):
        self.assertEqual(quote(19, 38, 0, 0), 722)

    def test_quote_198_u19_q9_d0_t0(self):
        self.assertEqual(quote(19, 9, 0, 0), 171)

    def test_quote_199_u250_q18_d0_t0(self):
        self.assertEqual(quote(250, 18, 0, 0), 4500)

    def test_quote_200_u4999_q37_d0_t0(self):
        self.assertEqual(quote(4999, 37, 0, 0), 184963)

    def test_quote_201_u4999_q12_d0_t0(self):
        self.assertEqual(quote(4999, 12, 0, 0), 59988)

    def test_quote_202_u5_q15_d0_t0(self):
        self.assertEqual(quote(5, 15, 0, 0), 75)

    def test_quote_203_u10001_q1_d0_t0(self):
        self.assertEqual(quote(10001, 1, 0, 0), 10001)

    def test_quote_204_u19_q34_d0_t0(self):
        self.assertEqual(quote(19, 34, 0, 0), 646)

    def test_quote_205_u1299_q33_d0_t0(self):
        self.assertEqual(quote(1299, 33, 0, 0), 42867)

    def test_quote_206_u10001_q15_d0_t0(self):
        self.assertEqual(quote(10001, 15, 0, 0), 150015)

    def test_quote_207_u99_q21_d0_t0(self):
        self.assertEqual(quote(99, 21, 0, 0), 2079)

    def test_quote_208_u10001_q31_d0_t0(self):
        self.assertEqual(quote(10001, 31, 0, 0), 310031)

    def test_quote_209_u99_q27_d0_t0(self):
        self.assertEqual(quote(99, 27, 0, 0), 2673)

    def test_quote_210_u1299_q36_d0_t0(self):
        self.assertEqual(quote(1299, 36, 0, 0), 46764)

    def test_quote_211_u250_q15_d0_t0(self):
        self.assertEqual(quote(250, 15, 0, 0), 3750)

    def test_quote_212_u1299_q11_d5_t200(self):
        self.assertEqual(quote(1299, 11, 5, 200), 13847)

    def test_quote_213_u99_q20_d0_t0(self):
        self.assertEqual(quote(99, 20, 0, 0), 1980)

    def test_quote_214_u250_q20_d0_t0(self):
        self.assertEqual(quote(250, 20, 0, 0), 5000)

    def test_quote_215_u1299_q11_d0_t0(self):
        self.assertEqual(quote(1299, 11, 0, 0), 14289)

    def test_quote_216_u10001_q39_d0_t0(self):
        self.assertEqual(quote(10001, 39, 0, 0), 390039)

    def test_quote_217_u5_q8_d0_t0(self):
        self.assertEqual(quote(5, 8, 0, 0), 40)

    def test_quote_218_u4999_q12_d0_t0(self):
        self.assertEqual(quote(4999, 12, 0, 0), 59988)

    def test_quote_219_u19_q17_d0_t0(self):
        self.assertEqual(quote(19, 17, 0, 0), 323)

    def test_quote_220_u4999_q14_d0_t0(self):
        self.assertEqual(quote(4999, 14, 0, 0), 69986)

    def test_quote_221_u1_q32_d0_t0(self):
        self.assertEqual(quote(1, 32, 0, 0), 32)

    def test_quote_222_u4999_q23_d0_t0(self):
        self.assertEqual(quote(4999, 23, 0, 0), 114977)

    def test_quote_223_u4999_q33_d0_t0(self):
        self.assertEqual(quote(4999, 33, 0, 0), 164967)

    def test_quote_224_u19_q35_d0_t0(self):
        self.assertEqual(quote(19, 35, 0, 0), 665)

    def test_quote_225_u1_q34_d0_t0(self):
        self.assertEqual(quote(1, 34, 0, 0), 34)

    def test_quote_226_u5_q17_d0_t0(self):
        self.assertEqual(quote(5, 17, 0, 0), 85)

    def test_quote_227_u5_q18_d0_t0(self):
        self.assertEqual(quote(5, 18, 0, 0), 90)

    def test_quote_228_u5_q9_d0_t0(self):
        self.assertEqual(quote(5, 9, 0, 0), 45)

    def test_quote_229_u5_q29_d0_t0(self):
        self.assertEqual(quote(5, 29, 0, 0), 145)

    def test_quote_230_u99_q25_d0_t0(self):
        self.assertEqual(quote(99, 25, 0, 0), 2475)

    def test_quote_231_u4999_q11_d50_t1000(self):
        self.assertEqual(quote(4999, 11, 50, 1000), 30243)

    def test_quote_232_u1299_q29_d0_t0(self):
        self.assertEqual(quote(1299, 29, 0, 0), 37671)

    def test_quote_233_u19_q40_d0_t0(self):
        self.assertEqual(quote(19, 40, 0, 0), 760)

    def test_quote_234_u10001_q14_d0_t0(self):
        self.assertEqual(quote(10001, 14, 0, 0), 140014)

    def test_quote_235_u4999_q39_d0_t200(self):
        self.assertEqual(quote(4999, 39, 0, 200), 198860)

    def test_quote_236_u4999_q8_d0_t0(self):
        self.assertEqual(quote(4999, 8, 0, 0), 39992)

    def test_quote_237_u250_q18_d0_t0(self):
        self.assertEqual(quote(250, 18, 0, 0), 4500)

    def test_quote_238_u99_q25_d0_t0(self):
        self.assertEqual(quote(99, 25, 0, 0), 2475)

    def test_quote_239_u1_q13_d0_t0(self):
        self.assertEqual(quote(1, 13, 0, 0), 13)

    def test_quote_240_u10001_q38_d0_t0(self):
        self.assertEqual(quote(10001, 38, 0, 0), 380038)

    def test_quote_241_u1_q2_d0_t0(self):
        self.assertEqual(quote(1, 2, 0, 0), 2)

    def test_quote_242_u99_q17_d0_t0(self):
        self.assertEqual(quote(99, 17, 0, 0), 1683)

    def test_quote_243_u99_q12_d0_t0(self):
        self.assertEqual(quote(99, 12, 0, 0), 1188)

    def test_quote_244_u250_q10_d0_t0(self):
        self.assertEqual(quote(250, 10, 0, 0), 2500)

    def test_quote_245_u99_q18_d0_t0(self):
        self.assertEqual(quote(99, 18, 0, 0), 1782)

    def test_quote_246_u250_q38_d0_t0(self):
        self.assertEqual(quote(250, 38, 0, 0), 9500)

    def test_quote_247_u250_q29_d0_t0(self):
        self.assertEqual(quote(250, 29, 0, 0), 7250)

    def test_quote_248_u19_q35_d0_t0(self):
        self.assertEqual(quote(19, 35, 0, 0), 665)

    def test_quote_249_u1299_q32_d0_t0(self):
        self.assertEqual(quote(1299, 32, 0, 0), 41568)

    def test_quote_250_u99_q37_d15_t200(self):
        self.assertEqual(quote(99, 37, 15, 200), 3176)

    def test_quote_251_u4999_q14_d0_t0(self):
        self.assertEqual(quote(4999, 14, 0, 0), 69986)

    def test_quote_252_u250_q7_d0_t0(self):
        self.assertEqual(quote(250, 7, 0, 0), 1750)

    def test_quote_253_u1_q8_d0_t0(self):
        self.assertEqual(quote(1, 8, 0, 0), 8)

    def test_quote_254_u1_q35_d0_t0(self):
        self.assertEqual(quote(1, 35, 0, 0), 35)

    def test_quote_255_u250_q9_d0_t0(self):
        self.assertEqual(quote(250, 9, 0, 0), 2250)

    def test_quote_256_u5_q33_d0_t0(self):
        self.assertEqual(quote(5, 33, 0, 0), 165)

    def test_quote_257_u1299_q37_d0_t0(self):
        self.assertEqual(quote(1299, 37, 0, 0), 48063)

    def test_quote_258_u4999_q33_d0_t825(self):
        self.assertEqual(quote(4999, 33, 0, 825), 178577)

    def test_quote_259_u1299_q34_d0_t0(self):
        self.assertEqual(quote(1299, 34, 0, 0), 44166)

    def test_quote_260_u1299_q1_d0_t0(self):
        self.assertEqual(quote(1299, 1, 0, 0), 1299)

    def test_quote_261_u5_q29_d0_t0(self):
        self.assertEqual(quote(5, 29, 0, 0), 145)

    def test_quote_262_u10001_q23_d0_t0(self):
        self.assertEqual(quote(10001, 23, 0, 0), 230023)

    def test_quote_263_u250_q35_d0_t0(self):
        self.assertEqual(quote(250, 35, 0, 0), 8750)

    def test_quote_264_u4999_q22_d0_t0(self):
        self.assertEqual(quote(4999, 22, 0, 0), 109978)

    def test_quote_265_u10001_q8_d0_t0(self):
        self.assertEqual(quote(10001, 8, 0, 0), 80008)

    def test_quote_266_u4999_q25_d0_t0(self):
        self.assertEqual(quote(4999, 25, 0, 0), 124975)

    def test_quote_267_u99_q36_d0_t0(self):
        self.assertEqual(quote(99, 36, 0, 0), 3564)

    def test_quote_268_u1_q18_d0_t0(self):
        self.assertEqual(quote(1, 18, 0, 0), 18)

    def test_quote_269_u99_q30_d33_t2000(self):
        self.assertEqual(quote(99, 30, 33, 2000), 2388)

    def test_quote_270_u4999_q20_d0_t0(self):
        self.assertEqual(quote(4999, 20, 0, 0), 99980)

    def test_quote_271_u19_q29_d0_t0(self):
        self.assertEqual(quote(19, 29, 0, 0), 551)

    def test_quote_272_u99_q24_d0_t0(self):
        self.assertEqual(quote(99, 24, 0, 0), 2376)

    def test_quote_273_u1_q25_d0_t0(self):
        self.assertEqual(quote(1, 25, 0, 0), 25)

    def test_quote_274_u4999_q26_d0_t0(self):
        self.assertEqual(quote(4999, 26, 0, 0), 129974)

    def test_quote_275_u1299_q40_d0_t0(self):
        self.assertEqual(quote(1299, 40, 0, 0), 51960)

    def test_quote_276_u5_q32_d0_t0(self):
        self.assertEqual(quote(5, 32, 0, 0), 160)

    def test_quote_277_u99_q19_d0_t0(self):
        self.assertEqual(quote(99, 19, 0, 0), 1881)

    def test_quote_278_u1_q27_d0_t0(self):
        self.assertEqual(quote(1, 27, 0, 0), 27)

    def test_quote_279_u19_q26_d0_t0(self):
        self.assertEqual(quote(19, 26, 0, 0), 494)

    def test_invalid_00(self):
        with self.assertRaises(ValueError):
            quote(100, 0, 0, 0)

    def test_invalid_01(self):
        with self.assertRaises(ValueError):
            quote(100, -1, 0, 0)

    def test_invalid_02(self):
        with self.assertRaises(ValueError):
            quote(100, 1, -1, 0)

    def test_invalid_03(self):
        with self.assertRaises(ValueError):
            quote(100, 1, 101, 0)

    def test_invalid_04(self):
        with self.assertRaises(ValueError):
            quote(100, 2, 150, 0)

    def test_invalid_05(self):
        with self.assertRaises(ValueError):
            quote(50, -5, 10, 5)

    def test_invalid_06(self):
        with self.assertRaises(ValueError):
            quote(10, 0, 5, 5)

    def test_invalid_07(self):
        with self.assertRaises(ValueError):
            quote(11, 0, 5, 5)

    def test_invalid_08(self):
        with self.assertRaises(ValueError):
            quote(12, 0, 5, 5)

    def test_invalid_09(self):
        with self.assertRaises(ValueError):
            quote(13, 0, 5, 5)

    def test_invalid_10(self):
        with self.assertRaises(ValueError):
            quote(14, 0, 5, 5)

    def test_invalid_11(self):
        with self.assertRaises(ValueError):
            quote(15, 0, 5, 5)

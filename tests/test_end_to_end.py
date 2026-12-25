import unittest, tempfile
from pathlib import Path
from gachicam.app import generate

ROOT=Path(__file__).resolve().parents[1]

class E2E(unittest.TestCase):
    def test_w1_w5_v021(self):
        with tempfile.TemporaryDirectory() as td:
            job,outs=generate(ROOT/'examples'/'gachicam_example.dxf',td,['W1','W5'])
            w1=Path(outs['W1']).read_text(encoding='cp1251')
            w5=Path(outs['W5']).read_text(encoding='utf-8')
            self.assertIn('TNO="157"',w1)
            self.assertIn('RK="WRKR"',w1)
            self.assertIn('ZA="-0.3"',w1)
            # Gachi drill modes -> WoodWOP modes from supplied documentation.
            self.assertIn('BM="LSL"',w1)   # SFS
            self.assertIn('BM="SSS"',w1)   # FFF
            self.assertIn('TI="8"',w1)      # VD_B8 means 8 mm from top
            self.assertIn('M06 T1',w5)
            self.assertIn('G41 D1',w5)       # W5 reversed wear compensation for semantic RIGHT
            # W5 -90° CW: for this 300x150 workpiece, X100 Y60 -> X60 Y200.
            self.assertIn('G81 X60 Y200 Z8',w5)
            self.assertIn('XY=rotate_90_cw_fit',w5)
            self.assertTrue('G02' in w5 or 'G03' in w5)
            # W5 controller-safe comment syntax: only //, never semicolon.
            self.assertTrue(any(line.startswith('//') for line in w5.splitlines()))
            self.assertFalse(any(line.lstrip().startswith(';') for line in w5.splitlines()))

if __name__=='__main__': unittest.main()

import unittest
from gachicam.geometry.primitives import Point,Line,Arc
from gachicam.geometry.offset import build_offset_path

class OffsetTests(unittest.TestCase):
    def test_arc_radius_equals_offset_collapses_to_point(self):
        src=[
            Line(Point(0,0),Point(10,0)),
            Arc(Point(10,0),Point(16,6),Point(10,6),6.0,True,1.5707963267948966),
            Line(Point(16,6),Point(16,20)),
        ]
        out=build_offset_path(src,6.0,False)
        self.assertEqual(len(out),2)
        self.assertAlmostEqual(out[0].end.x,10.0,6)
        self.assertAlmostEqual(out[0].end.y,6.0,6)
        self.assertAlmostEqual(out[1].start.x,10.0,6)
        self.assertAlmostEqual(out[1].start.y,6.0,6)

if __name__=="__main__": unittest.main()

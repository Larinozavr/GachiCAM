import unittest
from gachicam.geometry.primitives import Point, Line, Arc
from gachicam.geometry.transforms import transform_from_profile, SWAP_XY


def rect(w=100.0, h=30.0):
    return (
        Line(Point(0,0),Point(w,0)),
        Line(Point(w,0),Point(w,h)),
        Line(Point(w,h),Point(0,h)),
        Line(Point(0,h),Point(0,0)),
    )


class TransformTests(unittest.TestCase):
    def test_positive_90_is_supported_without_mirror(self):
        tr=transform_from_profile({'coordinates': {'xy':'rotate_90_ccw_fit'}}, rect())
        self.assertGreater(tr.determinant,0)
        # Canonical 100x30 becomes machine 30x100, kept in positive coordinates.
        self.assertEqual((tr.point(Point(0,30)).x,tr.point(Point(0,30)).y),(0,0))
        self.assertEqual((tr.point(Point(100,0)).x,tr.point(Point(100,0)).y),(30,100))

    def test_rotation_preserves_arc_handedness(self):
        tr=transform_from_profile({'coordinates': {'xy':'rotate_90_ccw_fit'}}, rect())
        arc=Arc(Point(1,0),Point(0,1),Point(0,0),1.0,True,1.5707963267948966)
        out=tr.segment(arc)
        self.assertTrue(out.ccw)

    def test_reflection_support_remains_available(self):
        p=SWAP_XY.point(Point(100,25))
        self.assertEqual((p.x,p.y),(25,100))
        self.assertLess(SWAP_XY.determinant,0)
        arc=Arc(Point(1,0),Point(0,1),Point(0,0),1.0,True,1.5707963267948966)
        self.assertFalse(SWAP_XY.segment(arc).ccw)


if __name__=='__main__': unittest.main()

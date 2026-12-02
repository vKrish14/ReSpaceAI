import unittest
from application.backend.floorplan import svg_floorplan

class FloorplanTests(unittest.TestCase):
    def test_svg_contains_dimensions_and_items(self):
        svg=svg_floorplan([{'name':'Sofa & chair','x':2,'y':1,'width':1.5,'depth':.8,'rotation':90}],5,4)
        self.assertIn('5 m',svg); self.assertIn('Sofa &amp; chair',svg); self.assertIn('<svg',svg)
        self.assertIn('stroke-dasharray',svg)

if __name__=='__main__': unittest.main()

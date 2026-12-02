import unittest
from application.backend.layout_engine import conversation_layout, generate, validate, overlap, _distance, score, _functional_grouping

class LayoutEngineTests(unittest.TestCase):
    def setUp(self): self.a={'name':'A','x':1.,'y':1.,'width':1.,'depth':1.,'rotation':0}; self.b={'name':'B','x':2.,'y':1.,'width':1.,'depth':1.,'rotation':0}
    def test_collision_detection(self):
        self.assertTrue(overlap(self.a,{**self.b,'x':1.5})); self.assertFalse(overlap(self.a,self.b))
    def test_rotated_collision_detection(self):
        p={'name':'A','x':1,'y':1,'width':2,'depth':.4,'rotation':45}
        q={'name':'B','x':1.9,'y':1.9,'width':.7,'depth':.7,'rotation':0}
        self.assertTrue(overlap(p,q))
    def test_clearance(self): self.assertAlmostEqual(_distance(self.a,self.b),0,places=5)
    def test_minimum_pairwise_clearance(self):
        far={**self.b,'x':2.25}; self.assertAlmostEqual(_distance(self.a,far),.25,places=5)
        self.assertTrue(any('clearance' in e for e in validate([self.a,far],4,4,clearance=.3)))
    def test_boundary_and_overlap_validation(self):
        self.assertTrue(validate([self.a,{**self.b,'x':1.5}],4,4)); self.assertTrue(validate([{**self.a,'x':-.5}],4,4))
    def test_opening_exclusion(self):
        p={'name':'Sofa','x':1.,'y':.4,'width':1.,'depth':.6,'rotation':0}
        self.assertTrue(validate([p],4,4,[{'kind':'door','wall':'south','offset':.5,'width':1.}]))
    def test_opening_outside_wall_is_invalid(self):
        errors=validate([self.a],4,4,[{'kind':'window','wall':'north','offset':3.5,'width':1.}],.3)
        self.assertTrue(any('outside the measured' in e for e in errors))
    def test_seeded_feasible_arrangements(self):
        items=[{'id':'s','name':'Sofa','width':1.6,'depth':.8,'quantity':1},{'id':'c','name':'Chair','width':.7,'depth':.7,'quantity':1}]
        first=generate(items,5,4,clearance=.4,seed=88,count=3); second=generate(items,5,4,clearance=.4,seed=88,count=3)
        self.assertEqual(first,second); self.assertGreaterEqual(len(first),3)
        for layout in first:self.assertEqual(validate(layout,5,4,clearance=.4),[])
    def test_objective_score_is_bounded_and_reproducible(self):
        layout=generate([{'id':'s','name':'Sofa','width':1.5,'depth':.8}],5,4,clearance=.45,seed=91,count=1)[0]
        value=score(layout,5,4,'Maximize open space',.45)
        self.assertGreaterEqual(value,0); self.assertLessEqual(value,100)
    def test_functional_grouping_rewards_role_related_furniture_proximity(self):
        clustered=[
            {'id':'s','category':'Sofa','x':2,'y':3,'width':2,'depth':.8},
            {'id':'t','category':'Coffee table','x':2,'y':1.65,'width':1,'depth':.6},
            {'id':'c','category':'Armchair','x':.8,'y':2.5,'width':.8,'depth':.8},
            {'id':'side','category':'Side table','x':3.25,'y':3,'width':.5,'depth':.5},
            {'id':'lamp','category':'Floor lamp','x':3.4,'y':2.8,'width':.36,'depth':.36},
        ]
        dispersed=[{**item,'x':(index%2)*4+(.5 if index%2==0 else 0),'y':(index//2)*2.5+.5} for index,item in enumerate(clustered)]
        self.assertGreater(_functional_grouping(clustered),_functional_grouping(dispersed))
    def test_conversation_layout_uses_measured_items_and_passes_opening_clearances(self):
        items=[
            {'id':'sofa','name':'Sofa','category':'Sofa','width':2.05,'depth':.88,'height':.82,'quantity':1},
            {'id':'chair','name':'Armchair','category':'Armchair','width':.74,'depth':.78,'height':.82,'quantity':1},
            {'id':'table','name':'Coffee table','category':'Coffee table','width':1.10,'depth':.62,'height':.42,'quantity':1},
            {'id':'side','name':'Side table','category':'Side table','width':.54,'depth':.50,'height':.58,'quantity':1},
            {'id':'lamp','name':'Floor lamp','category':'Floor lamp','width':.36,'depth':.36,'height':1.68,'quantity':1},
        ]
        openings=[{'kind':'door','wall':'south','offset':.35,'width':.9,'keepout':.85},
                  {'kind':'window','wall':'north','offset':1.8,'width':1.8,'keepout':.15}]
        layout=conversation_layout(items,5.6,4.8,openings,.45)
        self.assertIsNotNone(layout)
        self.assertEqual(validate(layout,5.6,4.8,openings,.45),[])
        self.assertEqual({p['id'] for p in layout},{item['id'] for item in items})
        self.assertEqual({p['width'] for p in layout},{item['width'] for item in items})

if __name__=='__main__': unittest.main()

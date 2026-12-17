import importlib.util
from pathlib import Path
import unittest

_spec = importlib.util.spec_from_file_location('breast_crossings', Path(__file__).resolve().parents[1]/'scripts'/'analyze-breast-crossings.py')
g = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(g)


class CrossingTests(unittest.TestCase):
    a = [(0,0,0),(1,0,0),(0,1,0)]
    b = [(.25,0,-1),(.25,0,1),(.25,1,0)]

    def length(self,a,b): return g.crossing_length(a,b,g.normal(a),g.normal(b))

    def test_proper_segment_is_symmetric(self):
        self.assertAlmostEqual(self.length(self.a,self.b),.75)
        self.assertAlmostEqual(self.length(self.b,self.a[::-1]),.75)

    def test_contacts_not_crossings(self):
        for b in (self.a,[(0,0,0),(1,0,0),(0,0,1)],[(1,0,-1),(1,0,1),(1,1,0)],[(0,0,0)]*3,
                  [(x+2,y+2,z) for x,y,z in self.b]):
            self.assertEqual(self.length(self.a,b),0)

    def test_baseline_subtraction_sweep_and_witness(self):
        before=self.a+[(x,y,z+2) for x,y,z in self.b]; after=self.a+self.b
        j={'baselineVertices':before,'stretchedVertices':after,'breastCentersLR':[(0,0,0)]*2,'indices':list(range(6)),
           'vertexCount':6,'baselineScale':1,'stretchedScale':1.6,'measuredSubtreeInfluenceLR':None,'model':'test','projection':0,'seconds':0}
        def run():return g.analyze(j,[1,1.3,1.6],5)
        r=run();self.assertEqual([i['addedVsBase'] for i in r['sweep']],[0,0,1]);self.assertEqual(r['sweep'][1]['source'],'linear-interpolation')
        case=r['islandPairsWithNewFaceCrossings'][0];self.assertEqual(case['islands'],(0,3));self.assertEqual(case['witnessCrossingLengthMm'],750)
        j['baselineVertices']=after;self.assertEqual(run()['sweep'][-1]['addedVsBase'],0)

    def test_seam_constraint_protects_drivers_and_independent_layers(self):
        base=[(0,0,0)]*3; end=[(.1,0,0),(.1,0,0),(.2,0,0)]; pred=[(.15,0,0),end[1],(.3,0,0)]
        tied=g.lock_seams(base,end,pred,[0,1,2],set())
        self.assertEqual(tied,[pred[0],pred[0],pred[2]])
        self.assertEqual(g.lock_seams(base,end,pred,[0,1,2],{1}),[end[0],end[1],pred[2]])

    def test_nearest_reference_and_taper(self):
        for point,expected in [((.2,.3,1),(.5,.2,.3)),((.7,.7,0),(0,.5,.5)),((-1,-1,0),(1,0,0))]:
            for a,b in zip(g.closest_weights(point,*self.a),expected):self.assertAlmostEqual(a,b)
        self.assertEqual(g.closest_weights((.1,0,0),*((0,0,0),)*3),(1,0,0))
        self.assertEqual(g.fade(.01,.025),1);self.assertEqual(g.fade(.025,.025),0)


    def test_uv_seams_are_not_false_crossings(self):
        base=[(0,0,0),(.5e-5,0,0),(.01,0,0)];end=[base[0],(.003,0,0),base[2]]
        s=g.seam_gaps(base,end,range(3)); self.assertEqual(s['pairsOpeningOver1mm'],1);self.assertEqual(s['maxGapMm'],3)
        self.assertEqual(g.islands([(1,2,3),(4,0,2)],5),[0]*5)


if __name__ == '__main__': unittest.main()

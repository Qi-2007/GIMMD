import math
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import barbara_ornament_mount as m


class UpperMountTests(unittest.TestCase):
    def test_rigid_hinge_does_not_stretch_tip_or_move_mount_axis(self):
        axes=((1,0,0),(0,1,0),(0,0,-1));pivot=(4,2,1);shift=(0,0,-.02)
        a,b=(4.02,2,1),(4.02,1.89,.99);angle=math.radians(15)
        rigid=lambda p:m.transform(p,pivot,axes,shift,angle)
        self.assertEqual(rigid(a),m.add(a,shift));self.assertLess(rigid(b)[2],b[2]+shift[2]);self.assertAlmostEqual(math.dist(rigid(a),rigid(b)),math.dist(a,b))

    def test_fixed_surface_point_and_frontmost_depth(self):
        tri=[(0,0,0),(.1,0,0),(0,.1,0),(0,0,.03),(.1,0,.03),(0,.1,.03)]
        s=m.DepthSurface(tri,[(19,(3,4,5)),(20,(0,1,2))],(0,0,0),((1,0,0),(0,1,0),(0,0,1)))
        depth,face,w=s.hit(.025,.025);self.assertEqual(face,(3,4,5));self.assertAlmostEqual(depth,.03);self.assertEqual(m.point(tri,face,w),(.025,.025,.03));self.assertIsNone(s.hit(.2,.2))

    def test_zero_and_known_pure_translation_no_double_follow(self):
        # Three ornament points over a moving triangular support. Simulate partial pre-existing breast influence.
        a=[(0,.06,-.01),(.02,.06,-.01),(.01,0,-.01),(-.3,-.3,0),(.3,-.3,0),(0,.4,0)];face=[3,4,5]
        j={'baselineVertices':a,'indices':face,'breastCentersLR':[(.1,0,0),(-.1,0,0)]}
        axes=((1,0,0),(0,1,0),(0,0,-1));surf=m.DepthSurface(a,[(0,face)],(0,0,0),axes)
        recipe={'model':m.MODEL,'indicesSHA256':m.INDEX_SHA,'referenceFaces':[0],'top':[0,1],'bottom':[2],'upper':[0,1],
                'supports':[(i,face,surf.hit(a[i][0],a[i][1])[2]) for i in range(3)]}
        with patch.object(m,'check_capture'),patch.object(m,'TARGET',range(3)):
            for move in (0,.027):
                end=[(x,y,z-move*(.35 if i<3 else 1)) for i,(x,y,z) in enumerate(a)];j['stretchedVertices']=end
                out,meta=m.apply(j,recipe);self.assertAlmostEqual(meta['translationMm'],1000*move);self.assertEqual(meta['swingDegrees'],0)
                self.assertEqual(out[3:],end[3:]);self.assertAlmostEqual(out[2][2],a[2][2]-move);self.assertEqual(j['stretchedVertices'],end)

    def test_author_delta_not_absolute_shape_and_game_capture_refused(self):
        j={'stretchedScale':1.6,'vertexCount':1,'baselineVertices':[(0,0,0)],'stretchedVertices':[(.03,0,0)]}
        with self.assertRaises(ValueError):m.residual(j,[(.04,0,0)])
        j['authoringSource']='unity-editor-owned-body-v1'
        with patch.object(m,'TARGET',range(1)):
            r=m.residual(j,[(.04,0,0)]);self.assertAlmostEqual(r['delta'][0]['x'],.01);self.assertEqual(r['shapeName'],'GIMMD_Barbara_OrnamentMount_160')

    def test_unrelated_model_and_degenerate_pose_refused(self):
        with self.assertRaises(ValueError):m.check_capture({'model':'Other','renderer':'Body'})
        with self.assertRaises(ValueError):m.frame([(0,0,0)]*2,[(0,0,0),(0,0,0)],[0],[1])


if __name__=='__main__':unittest.main()

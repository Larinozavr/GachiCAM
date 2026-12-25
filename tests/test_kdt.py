import io
import os
from pathlib import Path
import tempfile
import unittest
import zipfile
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gachicam_kdt.model import Panel, Operation, Program
from gachicam_kdt.xmlio import loads, xml_bytes, signature, number, resolved
from gachicam_kdt.dxf import from_dxf, drill_layer, to_preview_dxf
from gachicam_kdt.audit import audit
from gachicam_kdt.cam_adapter import from_cam_operations

class KDTTests(unittest.TestCase):
    def test_equations(self):
        self.assertEqual(number('L-(34)',{'L':100}),66)
        self.assertEqual(number('W-(173-116)',{'W':200}),143)
        self.assertEqual(number('0294'),294)
        self.assertRaises(ValueError,number,'__import__("os").system("true")')
        self.assertRaises(ValueError,number,'1e999')
        self.assertRaises(ValueError,number,'10**9999')

    def test_types_and_faces_roundtrip(self):
        ops=[Operation(1,{'X1':'10','Y1':'20','Depth':'7','Diameter':'5','Enable':'1'}),
             Operation(8,{'X1':'10','Y1':'20','Depth':'7','Diameter':'5','Enable':'1'}),
             Operation(2,{'X1':'0','Y1':'25','Z1':'8','Quadrant':'2','Depth':'38','Diameter':'5','Enable':'1'}),
             Operation(4,{'StartX':'0','StartY':'0','EndX':'10','EndY':'10','Radius':'5','Direction':'1','Depth':'17'}),
             Operation(5,{'CenterX':'30','CenterY':'30','Radius':'19.5','Depth':'17'}),
             Operation(14,{'StartX':'0','StartY':'0','EndX':'10','EndY':'10','Radius':'5'}),
             Operation(15,{'CenterX':'30','CenterY':'30','Radius':'19.5'})]
        source=Program(Panel(100,50,16,name='test',quantity=0),ops)
        other=loads(xml_bytes(source))
        self.assertEqual(signature(source),signature(other))
        self.assertEqual([o.type_no for o in other.operations],[1,8,2,4,5,14,15])

    def test_evil_xml(self):
        self.assertRaises(ValueError,loads,'<!DOCTYPE a [<!ENTITY x SYSTEM "file:///etc/passwd">]><KDTPanelFormat/>')

    def make_dxf(self,path,through=False,bad_mill=False,back=True):
        import ezdxf
        d=ezdxf.new();m=d.modelspace()
        m.add_lwpolyline([(20,30),(120,30),(120,80),(20,80)],close=True,
                         dxfattribs={'layer':'Workpiece_DSP_16'})
        m.add_circle((30,40),2.5,dxfattribs={'layer':'VD_B10'})
        if back:m.add_circle((100,75),4,dxfattribs={'layer':'VD_BACK_B5'})
        if through:m.add_circle((50,60),5,dxfattribs={'layer':'VD_T'})
        if bad_mill:m.add_line((20,30),(120,80),dxfattribs={'layer':'F_R_D12_Z-0.3'})
        d.saveas(path)

    def test_dxf_conversion(self):
        with tempfile.TemporaryDirectory() as td:
            src=Path(td)/'source.dxf';self.make_dxf(src,through=True)
            self.assertRaisesRegex(ValueError,'through-extra',from_dxf,src)
            p=from_dxf(src,through_extra=1)
            self.assertEqual((p.panel.length,p.panel.width,p.panel.thickness),(100,50,16))
            self.assertEqual([o.type_no for o in p.operations],[1,8,1])
            self.assertEqual([o.fields['Depth'] for o in p.operations],['10','5','17'])
            self.assertEqual(p.operations[0].fields['X1'],'10')
            xml=loads(xml_bytes(p));self.assertEqual(signature(p),signature(xml))
            v=Path(td)/'preview.dxf';to_preview_dxf(xml,v)
            self.assertTrue(v.exists())

    def test_cam_operation_adapter(self):
        p=Panel(100,60,16)
        ops=[{'kind':'vertical','face':'top','x':10,'y':10,'diameter':5,'depth':10},
             {'kind':'vertical','face':'back','x':20,'y':15,'diameter':8,'through':True},
             {'kind':'horizontal','x':0,'y':30,'z':8,'diameter':5,'depth':38,'quadrant':2}]
        self.assertRaises(ValueError,from_cam_operations,p,ops)
        out=from_cam_operations(p,ops,through_extra=1)
        self.assertEqual([o.type_no for o in out.operations],[1,8,2])
        self.assertEqual(out.operations[1].fields['Depth'],'17')
        self.assertEqual(signature(loads(xml_bytes(out))),signature(out))

    def test_unqualified_both_faces_opt_in(self):
        with tempfile.TemporaryDirectory() as td:
            src=Path(td)/'p.dxf';self.make_dxf(src,back=False)
            self.assertEqual([x.type_no for x in from_dxf(src).operations],[1])
            self.assertEqual([x.type_no for x in from_dxf(src,unqualified_face='BOTH').operations],[1,8])
            self.assertEqual([x.type_no for x in from_dxf(src,unqualified_face='BACK').operations],[8])

    def test_horizontal_drilling_block(self):
        import ezdxf
        with tempfile.TemporaryDirectory() as td:
            src=Path(td)/'h.dxf'
            d=ezdxf.new();m=d.modelspace()
            m.add_lwpolyline([(0,0),(100,0),(100,50),(0,50)], close=True,
                             dxfattribs={'layer':'Workpiece_DSP_16'})
            block=d.blocks.new(name='GC_HDRILL')
            block.add_circle((0,0),1)
            ins=m.add_blockref('GC_HDRILL',(0,25,8),dxfattribs={'layer':'KDT_HORIZONTAL'})
            ins.add_attrib('QUADRANT','2')
            ins.add_attrib('DEPTH','38')
            ins.add_attrib('DIAMETER','5')
            m.add_circle((25,25),2.5,dxfattribs={'layer':'VD_B10'})
            d.saveas(src)
            prog=from_dxf(src)
            self.assertEqual([x.type_no for x in prog.operations],[2,1])
            self.assertEqual(prog.operations[0].fields['Z1'],'8')
            self.assertEqual(prog.operations[0].fields['Quadrant'],'2')
            ins.dxf.insert=(30,25,8)
            # Existing data was already saved; generate invalid file anew.
            d.saveas(src)
            self.assertRaisesRegex(ValueError,'quadrant disagrees',from_dxf,src)

    def test_bad_geometry_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            src=Path(td)/'source.dxf';self.make_dxf(src,bad_mill=True)
            self.assertRaisesRegex(ValueError,'Unsupported machining layer',from_dxf,src)

    def test_layers(self):
        self.assertEqual(drill_layer('VD_B10'),('TOP',10.0,False))
        self.assertEqual(drill_layer('VD_BACK_B2.5'),('BACK',2.5,False))
        self.assertEqual(drill_layer('VD_T'),('TOP',None,True))
        self.assertIsNone(drill_layer('F_R_D12_Z10'))

    def test_real_archive_all_415(self):
        zipfile_path=Path('/mnt/data/DSPL_16_18.zip')
        if not zipfile_path.exists():self.skipTest('Optional reference corpus not available')
        rows,totals,issues=audit(zipfile_path)
        self.assertEqual(len(rows),415)
        self.assertEqual(sum(totals.values()),7217)
        self.assertEqual((totals[1],totals[8],totals[2]),(3039,3022,1092))
        self.assertEqual(len(issues),0)
        with zipfile.ZipFile(zipfile_path) as z:
            for name in z.namelist():
                if not name.endswith('.xml'):continue
                data=z.read(name)
                p=loads(data)
                self.assertEqual(signature(loads(xml_bytes(p))),signature(p),name)
                for op in p.operations:
                    if op.type_no in (1,8,2):
                        for field in ('X1','Y1'):
                            resolved(op,p.panel,field)

if __name__=='__main__':unittest.main()

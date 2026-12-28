"""导入中心的离线测试。示例尺寸和宏内容仅用于验证转换，不代表厂家资料。"""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

import openpyxl

import component_readers as readers
import component_search as search
from engine import validate
from library import blank
from server import Storage


class ComponentImportTest(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)
        self.store=Storage(self.home)
        self.center=self.store.components

    def sheet(self,rows):
        wb=openpyxl.load_workbook(BytesIO(readers.excel_template()))
        for i,values in enumerate(rows,2):
            for j,value in enumerate(values,1):
                wb.active.cell(i,j,value)
        out=BytesIO()
        wb.save(out)
        wb.close()
        return out.getvalue()

    def test_siemens_plc_search_and_direct_import(self):
        with patch.object(search,'search',side_effect=AssertionError('不应发起外部搜索')):
            for code in ['1214C','CPU 1214C','西门子 S7-1200 1214C','6ES7 214-1AG40-0XB0']:
                result=self.center.preview('search',query=dict(model=code))
                self.assertEqual([r['order'] for r in result['rows']],['6ES7214-1AG40-0XB0'])
            parts=self.center.commit(result)['parts']
            self.assertEqual(len(parts[0]['pins']),35)
            self.assertFalse(parts[0]['confirmed'])
            entries=self.center.preview('search',query=dict(model='西门子 PLC'))['rows']
            self.assertTrue(any('1212C' in r['model'] for r in entries))
        with patch.object(search,'search',return_value=([],'')):
            result=self.center.preview('search',query=dict(model='6ES7214-1BG40-0XB0'))
            self.assertEqual(result['rows'],[])

    def test_pending_dimensions_and_dragged_pins(self):
        result=self.center.preview('model',query=dict(model='QA-DEMO-MODEL'))
        result['rows'][0].update(pendingSize=True,terminals='L1, L2')
        part=self.center.commit(result)['parts'][0]
        self.assertTrue(part['pendingSize'])
        result=self.center.preview('library',query=dict(id=part['id']))
        points=[dict(no='L1',x=10,y=20),dict(no='L2',x=150,y=30)]
        result['rows'][0].update(w=90,h=100,d=72,pinLocations=points)
        with self.assertRaisesRegex(ValueError,'位置无效'):
            self.center.commit(result)
        points[1]['x']=18
        saved=self.center.commit(result)['parts'][0]
        self.assertEqual(saved['id'],part['id'])
        self.assertFalse(saved.get('pendingSize'))
        self.assertEqual([(t['x'],t['y']) for t in saved['pins']],[(10,20),(18,30)])

    def test_manual_and_ocr_text(self):
        row=readers.from_text('品牌：测试\n型号：TEST-501\nW × H × D：56 × 90 × 12 mm\n端子号：A1,A2\n额定电压：24V')
        self.assertEqual([row[k] for k in ('brand','model','w','h','d','terminals')],['测试','TEST-501',56,90,12,'A1,A2'])
        self.assertIn('24V',row['specs'])
        ambiguous=readers.from_text('尺寸 50×80×60 mm')
        self.assertNotIn('w',ambiguous)
        self.assertIn('轴顺序',ambiguous['note'])

    def test_excel_atomic_commit_and_reopen(self):
        results=self.center.preview('xlsx',self.sheet([
            ['演示', 'TEST','TEST-X','001002',30,40,50,'导轨','厂购','1,2,3'],
            ['另一个','TEST','TEST-Y','001003',20,30,None]]),'模板.xlsx')
        self.assertEqual(self.center.library(),[])
        with self.assertRaisesRegex(ValueError,'第 2 项'):
            self.center.commit(results)
        self.assertFalse(self.center.path.exists())
        results['rows'][1]['d']='60'
        saved=self.center.commit(results)
        self.assertEqual(saved['saved'],2)
        with self.assertRaisesRegex(ValueError,'预览已过期'):
            self.center.commit(results)
        part=Storage(self.home).components.library()[0]
        self.assertEqual(part['order'],'001002')
        self.assertEqual(len(part['pins']),3)
        self.assertFalse(part['confirmed'])
        p=blank()
        p['devices']=[part]
        validate(p)
        change=self.store.action('parts-edit',{'id':part['id']})
        change['rows'][0]['name']='修订名称'
        self.store.action('parts-confirm',change)
        self.assertEqual(p['devices'][0]['name'],'演示')
        self.assertEqual(len(self.center.library()),2)

    def test_duplicate_not_overwritten(self):
        data=self.sheet([['开关','TEST','DEMO-A','007',1,2,3]])
        self.center.commit(self.center.preview('xlsx',data))
        with self.assertRaisesRegex(ValueError,'已在共享库'):
            self.center.commit(self.center.preview('xlsx',data))
        self.assertEqual(len(self.center.library()),1)

    def test_edz_macro_path_and_cancel(self):
        data=BytesIO()
        with ZipFile(data,'w') as z:
            z.writestr('article.xml','<root><part P_ARTICLE_PARTNR="Z1" P_ARTICLE_WIDTH="31" P_ARTICLE_HEIGHT="90" '
                       'P_ARTICLE_DEPTH="17" P_ARTICLE_SYMBOLMACRO="$(MD_MACROS)\\demo.ema" '
                       'P_ARTICLE_DESCR1="en_US:Demo;zh_CN:演示;"/></root>')
            z.writestr('../../demo.ema',b'not executable - sample bytes')
        session=self.center.preview('edz',data.getvalue())
        self.assertEqual(session['rows'][0]['name'],'演示')
        self.store.action('parts-cancel',session)
        self.assertEqual(list((self.home/'assets').iterdir()),[])
        saved=self.center.commit(self.center.preview('edz',data.getvalue()))
        link=saved['parts'][0]['macro']
        self.assertRegex(link,r'^assets/[a-f0-9]{32}\.ema$')
        self.assertTrue((self.home/link).is_file())
        self.assertFalse((self.home/'demo.ema').exists())

    def test_cad_origin_and_hole_confirmation(self):
        import ezdxf
        doc=ezdxf.new('R2010')
        doc.units=4
        body=doc.modelspace()
        body.add_lwpolyline([(20,10),(75,10),(75,80),(20,80)],close=True)
        body.add_circle((30,20),2)
        body.add_circle((60,70),3)
        src=self.home/'part.dxf'
        doc.saveas(src)
        session=self.center.preview('dxf',src.read_bytes(),src.name)
        row=session['rows'][0]
        self.assertEqual((row['w'],row['h']),(55,70))
        row.update(model='CAD-A',d=14,holeIds=[1])
        self.assertEqual(self.center.commit(session)['parts'][0]['holes'],[dict(x=40,y=10,d=6)])

    def test_step_dimensions_and_stl(self):
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
        from OCP.STEPControl import STEPControl_Writer,STEPControl_AsIs
        out=self.home/'sample.stp'
        writer=STEPControl_Writer()
        writer.Transfer(BRepPrimAPI_MakeBox(21,38,90).Shape(),STEPControl_AsIs)
        writer.Write(str(out))
        session=self.center.preview('stp',out.read_bytes(),'sample.stp')
        row=session['rows'][0]
        self.assertEqual([row[k] for k in 'whd'],[21,38,90])
        self.assertGreater(len(self.center.asset(dict(token=session['token'],idx=0,key='modelFile'))),84)

    def test_search_candidates_and_allowlist(self):
        sample='<h1>LC1DQA40</h1>'+''.join(f'<div data-key="D_{k}">field</div><div class="field-items"><span>{v}</span></div>'
            for k,v in [('PRODUCT_OR_COMPONENT_TYPE','Test'),('WIDTH','45 mm'),('HEIGHT','7 cm'),('DEPTH','84 mm')])
        with patch.object(search,'_fetch',return_value=(sample,'https://www.proface.com/en/product/spec/LC1DQA40')), \
             patch.object(search,'_supplier',return_value=[]):
            result=self.store.action('parts-search',dict(model='LC1DQA40'))
        row=result['rows'][0]
        self.assertEqual((row['w'],row['h'],row['d']),(45,70,84))
        self.assertFalse(self.center.library())
        self.assertEqual(self.center.commit(result)['saved'],1)
        with self.assertRaises(ValueError):
            search._check('https://not-a-catalog.invalid/')

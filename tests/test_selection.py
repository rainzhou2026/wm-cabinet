"""现场需求、硬件约束与库存优先级。"""
import unittest

from hardware import inventory
from selection import parse, power_supply, select


class SelectionTest(unittest.TestCase):
    def test_counts(self):
        for text, expected in [
            ("单相 220 V，6 路输入、4 路输出，每路输出 80 mA，启停按钮，2 盏指示灯", (6,4,1,1,2)),
            ("单相 220V 6DI 4DO 启停按钮 2盏灯", (6,4,1,1,2)),
            ("6 DI 4 DO 启停按钮 2 盏灯", (6,4,1,1,2)),
            ("24 V 直流，Opta，16 路输入、8 路干接点输出", (16,8,0,0,0)),
            ("24 V，4 路 PNP 传感器，3 路输出，1 个启动按钮，1 盏绿灯", (4,3,1,0,1)),
            ("6入4出 启停", (6,4,1,1,0)),
            ("8DI 4DO", (8,4,0,0,0)),
            ("8 DI 4 DO", (8,4,0,0,0)),
            ("8路输入，4路24V输出", (8,4,0,0,0)),
            ("8路24V输入，4路输出", (8,4,0,0,0)),
            ("8路24V DC输入，4路DC24V输出，无启停按钮", (8,4,0,0,0)),
            ("DI 8 DO 4", (8,4,0,0,0)),
            ("输入8点 输出4点", (8,4,0,0,0)),
            ("2路按钮接收", (0,0,2,0,0)),
            ("按钮2个，指示灯3个", (0,0,2,0,3)),
            ("两个启动按钮，一个停止按钮，红灯1盏、绿灯2盏", (0,0,2,1,3)),
            ("十六路输入，八路输出，安装板 500 × 600", (16,8,0,0,0)),
        ]:
            with self.subTest(text=text):
                s=parse(text)
                self.assertEqual((s.di,s.do,s.start,s.stop,len(s.lamps)), expected)

    def test_distribution(self):
        for text,count,v in [
            ("24V 配电 6 路",6,24),
            ("220V 进线转24V分配8路，每路输出 100mA",8,220),
            ("6路24V直流分配",6,24),
        ]:
            with self.subTest(text=text):
                s=parse(text)
                self.assertEqual((s.branches,s.supply,s.inputs,s.outputs),(count,v,0,0))
                if v==220:self.assertEqual(s.milliamps,100)

    def test_conflicts(self):
        for req in ["24V 分配 6 路，4路输入","4DI 2DO，三相380V","急停按钮，4路输入",
                    "2路输出，负载为220V","2路输出，输出 AC 220V","4路输出，24VAC",
                    "8DI 4DO，2AI","4路输出，每路100mA，每路200mA","4路输出，每路0A",
                    "8DI，DI 10","8DI，干接点输出4路，晶体管输出","4路输出，24V进线和220V进线"]:
            with self.subTest(req=req),self.assertRaises(ValueError):
                select(parse(req),{})

    def test_currents(self):
        s=parse("4路PNP传感器，每只传感器10mA，3路输出，每路输出0.08A")
        self.assertEqual((s.di,s.do,s.sensor_ma,s.milliamps,s.load_known),(4,3,10,80,True))
        s=parse("4路PNP传感器，每只传感器10mA，4路输出，输出电流2A")
        self.assertEqual((s.sensor_ma,s.milliamps,s.load_known),(10,2000,True))
        with self.assertRaisesRegex(ValueError,'0.5 A'):
            select(s,{"s7-1200":1})
        with self.assertRaisesRegex(ValueError,'电流'):
            parse("4路PNP传感器，每只传感器10mA，4路输出，额定2A")

    def test_separate_signal_types(self):
        for req in ("4DI 4DO（干接点）","4路DO，输出类型为干接点","4路输入，4路输出（常开干接点）"):
            with self.subTest(req=req):
                s=parse(req)
                self.assertTrue(s.contact)
                channels=select(s,{"s7-1200":1})[2]
                self.assertEqual([c[2] for c in channels],["emr"]*4)
        for req in ("8DI 4DO，输出PNP","8DI（干接点） 4DO（PNP）","8路干接点输入，4路PNP输出","8DI 4DO，DO PNP"):
            with self.subTest(req=req):
                s=parse(req)
                self.assertFalse(s.pnp or s.contact)
                self.assertEqual(select(s,{"opta-03":1})[0],"s7-1200")
        s=parse("8DI（PNP），4DO（干接点）")
        self.assertTrue(s.pnp and s.contact)

    def test_unsupported_signal_types(self):
        for req in ("2路干接点输入，2路PNP输入","4DI，4DO（常闭干接点）","4DI 4DO，输出类型为未知",
                    "8DI 4DO（常闭）","8路输入、4路特殊输出","8DI 4DO，不要Opta"):
            with self.subTest(req=req),self.assertRaises(ValueError):
                select(parse(req),{"opta-03":1})

    def test_models(self):
        stock=inventory("AFX00003 1\nAFX00006 1\n6ES7214-1AG40-0XB0 1")[1]
        for req,key in [("Opta WiFi，8DI 4DO","opta-02"),("AFX00001 8DI 4DO","opta-01"),
                        ("6ES7 214-1AG40-0XB0 8DI 4DO","s7-1200"),("AKX00032 8DI 4DO","vcm-pmc"),
                        ("Opta RS485 8DI 4DO","opta-01")]:
            with self.subTest(req=req):
                self.assertEqual(select(parse(req),stock)[0],key)
        for req in ["AFX00003X，8DI", "AFX00003，AFX00007，8DI", "AKX00032，Opta Lite，8DI",
                    "S7-1200 CPU 1214C AC/DC/RLY，8DI", "Opta D1608X，8DI","Opta Lite，4路晶体管输出"]:
            with self.subTest(req=req),self.assertRaises(ValueError):
                select(parse(req),stock)

    def test_stock(self):
        s=parse("16路输入、8路干接点输出")
        stock=inventory("AFX00002 1\nAFX00006 1")[1]
        cpu,ext,channels,*_=select(s,stock)
        self.assertEqual((cpu,ext),("opta-02",["opta-dig"]))
        self.assertTrue(all(c[2] in ("emr","exp") for c in channels))
        self.assertEqual(select(parse("8DI 4DO"),{"s7-1200":1})[0],"s7-1200")
        self.assertEqual(select(parse("8DI 4DO"),{"s7-1200":1},excluded={"s7-1200"})[0],"opta-03")

    def test_supply(self):
        stock={"s7-1200":1,"mean-dr":1}
        # 已有主控超出指定电源预算，继续检查其他可行主控。
        s=parse("220V进线，DR-15-24，4路输出，每路80mA")
        cpu,_,_,supply,budget,_=select(s,stock)
        self.assertEqual((cpu,supply),("opta-03","mean-dr"))
        self.assertLessEqual(budget,.63)
        s=parse("220V进线转24V分配6路，NDR-120-24")
        self.assertEqual(power_supply(s,stock,.4),"vcmp-ndr")
        with self.assertRaises(ValueError):
            power_supply(parse("24V配电6路，DR-15-24"),stock,.4)

    def test_channel_type(self):
        s=parse("Opta D1608S，4路干接点输出，1盏绿灯")
        cpu,ext,channels,*_=select(s,{})
        self.assertEqual(ext,["opta-variants"])
        self.assertEqual([c[2] for c in channels],["ssr"]+["emr"]*4)
        s=parse("4路固态输出")
        self.assertEqual([c[2] for c in select(s,{})[2]],["ssr"]*4)

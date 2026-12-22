"""音圈轴的控制、反馈与执行器件。原厂图像和端子表使用相同的正视基准。"""
if __package__:
    from . import vcm_power, vcm_drive, vcm_door
else:
    import vcm_power, vcm_drive, vcm_door

PMC = 'https://docs.arduino.cc/resources/datasheets/AKX00032-datasheet.pdf'
PU = 'https://www.motrona.com/fileadmin/files/bedienungsanleitungen/Pu210_e.pdf'
US = 'https://www.usdigital.com/products/encoders/incremental/components/'
MOT = 'https://www.moticont.com/'


def controller():
    rows = []
    def bank(j, x, roles, lower=False):
        names = roles.split()
        rows.append([round(((764 if lower else 276)-176)/706, 6),
                     [f'J{j}.{i}/{name}' for i,name in enumerate(names,1)],
                     [round((x+27.58*i-302)/1328,6) for i in range(len(names))]])
    bank(4, 376, '24V 24V GND GND')
    bank(5, 514, '24V_OUT GND TXP TXN RXP RXN GND CANH CANL GND')
    bank(7, 820, 'TP0 TN0 RTD0 TP1 TN1 RTD1 TP2 TN2 RTD2')
    bank(9, 1093, '24V_OUT AI0 GND 24V_OUT AI1 GND 24V_OUT AI2 GND')
    bank(11, 1371, 'AO0 GND AO1 GND AO2 GND AO3 GND')
    bank(3, 377, 'DI0 DI1 DI2 DI3 DI4 DI5 DI6 DI7 GND', True)
    bank(6, 654, '24V_IN DO0 DO1 DO2 DO3 DO4 DO5 DO6 DO7 GND', True)
    bank(8, 957, '24V_IN '+' '.join(f'IO{i}' for i in range(12))+' GND', True)
    bank(10, 1369, '24V_OUT A0 B0 Z0 A1 B1 Z1 GND', True)
    return dict(group='运动控制与驱动',tag='A',kind='board',name='工业控制板',brand='Arduino',
                model='Portenta Machine Control',order='AKX00032',size=[170,90,50],mount='导轨',
                dimensionSource='Arduino 产品规格及第 5 节接线端子表',image='vcm-pmc.png',
                crop=[302,176,1328,706],view='原厂正面产品图',author='Arduino',license='厂商资料',
                url='https://store.arduino.cc/products/portenta-machine-control',doc=PMC+'#page=17',rows=rows,
                electrical='J4 供板卡，J6 另接 24 V 与公共地。J11 模拟量 0–10 V。J10 自带 10 kΩ 上拉至 24 V。')


def catalog():
    parts={**vcm_power.catalog(),**vcm_drive.catalog(),**vcm_door.catalog(),'vcm-pmc':controller()}
    def add(key, brand, name, model, size, image, crop, url, doc, rows, **kwargs):
        parts['vcm-'+key]=dict(group='运动控制与驱动',tag='B',kind='custom',
            brand=brand,name=name,model=model,order=model,size=size,mount='现场',face='field',
            dimensionSource='厂家外形资料，现场安装位置单独标定',image='vcm-'+image,crop=crop,
            view='原厂产品图',author=brand,license='厂商资料',url=url,doc=doc,rows=rows)
        parts['vcm-'+key].update(kwargs)
    def row(j,y,roles,reverse):
        labels=[f'X{j}.{i}/{k}' for i,k in enumerate(roles,1)]
        return [y, labels[::-1] if reverse else labels, [(i+.5)/9 for i in range(9)]]
    add('pu','motrona','编码器电平转换器','PU210',[22.5,102,102],'pu.png',[54,55,164,618],
        'https://www.motrona.com/en/products/signal-converters/level-converter-ttl-rs422-htl/pu210-universal-level-converter-and-direction-decoder.html',
        PU+'#page=6',[row(4,.025,['GND','VIN','A','/A','B','/B','Z','/Z','屏蔽'],True),
                     row(2,.975,['屏蔽','/Z','Z','/B','B','/A','A','V1','GND1'],False)],
        tag='K',face='panel',mount='导轨',dimensionSource='厂家图 5，端子排按手册第 6 页展开',
        panes=[dict(quad=[[55,61],[216,56],[214,671],[55,668]],span=[0,1])],
        electrical='X2 在下侧，X4 在上侧，纵深端子按手册第 6 页展开。X1、X3 为并联 D-sub，留空。X2.8 不输出电压。')
    add('coil','Moticont','音圈电机','LVCM-016-013-01',[20.7,15.9,15.9],'mot.jpg',[304,40,117,59],
        MOT+'lvcm-016-013-01.htm',MOT+'pdf/lvcm-016-013-01.pdf',
        [[.36,['L1/线圈引线一'],[.018]],[.43,['L2/线圈引线二'],[.09]]],
        tag='M',kind='motor',view='厂家侧视产品图 · 两引线展开',
        electrical='位移 6.4 mm，连续力 1.8 N，2.7 Ω、0.4 mH @1 kHz，25℃ 最大连续功率 4.2 W。L1/L2 为工程号，先核机械正向。')
    add('em','US Digital','透射式光栅读头','EM1-0-120-I',[26.62,17,12],'em.jpg',[701,545,277,236],
        US+'modules/em1/','https://www.usdigital.com/assets/datasheets/datasheet-EM1.pdf',
        [[.04,['1/GND','2/Index','3/A','4/5V','5/B'],[.303,.405,.511,.623,.731]]],
        tag='B', dimensionSource='26.62 mm 宽，深高包络待实测，插针端朝上',
        panes=[dict(quad=[[1014,620],[845,718],[777,694],[944,595]],span=[0,.37]),
               dict(quad=[[951,596],[760,678],[710,619],[849,538]],span=[.37,1])],
        electrical='Vcc 4.5–5.5 V。120 LPI，空载最大 33 mA。标记从 1 到 5 为 GND、I、A、+、B。')
    add('lin','US Digital','透射式直线光栅尺带','LIN-120-4-2',[101.6,17.78,.18],'lin.jpg',[64,310,724,122],
        US+'disks-and-strips/lin/','https://www.usdigital.com/assets/datasheets/datasheet-LIN.pdf',[],
        tag='G',order='LIN-120-4-2',passive=True,
        panes=[dict(quad=[[75,310],[778,310],[790,431],[64,431]],span=[0,1])],
        electrical='选配 4 英寸尺带、距左侧 2 英寸索引。下单前按机械安装长度、零位和厂家可选组合核实。尺带无电气端口。')
    return parts

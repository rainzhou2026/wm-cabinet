"""参考工程与按点表合成的配柜流程。"""
import re
from unicodedata import normalize

if __package__:
    from . import hardware, auto_panel, selection, servo_panel
    from .engine import analyze
    from .io_fixture import opta_sample
    from .procurement import plan
    from .vcm_fixture import voice_sample
else:
    import hardware, auto_panel, selection, servo_panel
    from engine import analyze
    from io_fixture import opta_sample
    from procurement import plan
    from vcm_fixture import voice_sample


def _voice(text, volts):
    multiple = r"(?:零|两|双|多|[二三四五六七八九十]|[02-9]|(?<!\d)\d{2,})"
    if re.search(multiple + r"(?:(?:个)?轴|-?ax(?:is|es)|(?:台|个|只|套|路)?(?:音圈|电机|vcm))", text) or re.search(
            r"音圈(?:电机)?(?:[x×])?" + multiple + r"(?:台|个|只|套|路)", text):
        raise ValueError("音圈方案仅有单轴驱动和一套反馈，不能套用到多轴或多电机。")
    if re.search(r"(?:di|do)\d|\d+(?:路|点)(?:开关量|数字量|模拟量)?(?:输入|输出|di|do)|(?:输入|输出)\d+(?:路|点)|afx\d|6es7|s7-?1200",text):
        raise ValueError("音圈回路已分配驱动、反馈与门件，额外 I/O 和指定控制器需要单独确认接点。")
    if re.search(r"开环|无位置反馈|绝对值编码器|旋变|ethercat|±10v", text):
        raise ValueError("音圈方案采用 0–10 V 电流指令和 ABZ 增量光栅反馈，所需控制方式不匹配。")
    bad_supply = (r"(?:进线|输入电源|电源输入|电源进线|整柜供电|(?<!v)输入)(?:为|:)?(?:dc|直流)?24v"
                  r"|24v(?:dc|直流)?(?:进线|电源输入|输入)"
                  r"|(?:dc|直流)2[23]0v|2[23]0v(?:dc|直流)|(?:ac|交流)24v|24v(?:ac|交流)")
    dc_only = not volts.intersection({220, 230}) and re.search(r"24v(?:dc|直流)?供电", text)
    if dc_only or not volts <= {0, 5, 10, 24, 220, 230} or re.search(bad_supply, text):
        raise ValueError("音圈柜要求单相交流进线，柜内使用 24 V 直流控制。请核对进线和驱动电压。")
    for label, limit, unit in (("行程", 6.4, "mm|毫米"), ("连续力", 1.8, "n|牛顿")):
        pattern = label + r"(?:不小于|至少|为|≥|[:=])?(\d+(?:\.\d+)?)(?:" + unit + ")"
        if any(float(v) > limit for v in re.findall(pattern, text)):
            raise ValueError(f"要求的{label}超出预选音圈电机的{label}，需重新选型。")
    scope = "单相 230 V 进线，柜内 24 V。Portenta Machine Control + ESCON 50/5，ABZ 光栅反馈，启停按钮和三色指示。"
    checks = "核对实际进线、负载、振幅、频率、线圈电流与现场线长。预选电机行程 6.4 mm、连续力 1.8 N，普通停止不能代替急停。"
    if 220 in volts:
        checks = "输入写明 220 V，模板标称 230 V，须核实供电范围和保护参数。" + checks
    return voice_sample, scope, checks


def _opta(text, volts):
    if not volts <= {0, 24} or re.search(
            r"交流|ac24v|24vac|模拟量|电机|运动控制|单轴|多轴|opta(?:wifi|rs485)|d1608e|afx(?!0000[36](?![a-z0-9]))|6es7|s7-?1200", text):
        raise ValueError("Opta Lite + D1608S 仅用于外供 24 V 直流的数字量回读，不包含交流进线或运动控制。")
    for label, capacity in (("机械触点|机械继电器|机械输出|emr", 4), ("固态输出|固态继电器|ssr", 8),
                            ("数字量输入|输入|di", 24), ("数字量输出|输出|do", 12)):
        counts = re.findall(r"(?<!\d)(\d+)(?:路|点|个)?(?:" + label + ")", text)
        counts.extend(re.findall(r"(?:"+label+r")(?:为|[:=])?(\d+)",text))
        if any(int(n) > capacity for n in counts):
            raise ValueError(f"需求超出回读方案中的 {capacity} 路{label.split('|')[0]}。")
    return (opta_sample,
            "Opta Lite + D1608S，4 路机械触点回读至 16 路输入，8 路固态输出回读至 8 路输入。",
            "核对回读点数、柜外 24 V 直流限流供电和三路分支保护。物料按柜内器件统计，另核柜体和接线辅材。")


def _match(requirement):
    text = re.sub(r"\s+", "", normalize("NFKC", requirement).casefold())
    voice = re.search(r"音圈|vcm|voicecoil", text)
    opta = re.search(r"opta|d1608s|(?:数字量|i/?o|继电器|开关量)(?:信号)?回读", text)
    if voice and opta:
        raise ValueError("音圈驱动与 Opta 回读属于两个独立回路，目前没有组合方案。")
    if not (voice or opta):
        raise ValueError("请明确用途。现有方案支持单轴音圈电机和 Opta 数字量回读。")
    if re.search(r"(?:不需要|不使用|不含|不要|不用|取消|去掉|无)(?:音圈|光栅|反馈|编码器|opta|d1608s|回读)", text):
        raise ValueError("需求排除了方案中的固定器件或反馈回路，需另行设计接线。")
    if re.search(r"三相|3相|3-?phase|变频|步进|异步电机|伺服电机|防爆|安全继电器|急停|安全回路|sto(?![a-z])", text):
        raise ValueError("现有两套回路均未包含三相供电、变频或步进等其他电机驱动、防爆及安全停机功能。")
    volts = {float(v) for v in re.findall(r"(?<![\d.])(\d+(?:\.\d+)?)(?:v(?!cm)|伏)", text)}
    return _voice(text, volts) if voice else _opta(text, volts)


def configure(requirement, stock=""):
    if not all(isinstance(s, str) and len(s) <= 16000 for s in (requirement, stock)):
        raise ValueError("需求和库存应分别为不超过 16000 字的文本")
    items,stock_by_id=hardware.inventory(stock)
    text=hardware.clean(requirement)
    if not text:raise ValueError('请填写用途或输入输出点数。')
    notes={}
    if servo_panel.matches(text):
        p,scope,checks,notes=servo_panel.build(requirement)
    elif re.search('音圈|VCM|VOICE ?COIL|回读|回环',text):
        template,scope,checks=_match(requirement)
        p=template()
        selection.check_fixture(requirement,p)
        if p['fixture']=='voice':
            notes['mean-dr']=('不适用','0.63 A 不能替代 5 A 驱动电源。')
            p['criteria']=dict(supply=230,budget=5)
        else:
            p['criteria']=dict(supply=24)
    else:
        p,scope,checks,notes=auto_panel.build(requirement,stock_by_id)
    p.update(number=p['number']+'-'+p['id'][:8].upper(),requirement=requirement,stock=stock,scope=scope,checks=checks)
    analysis=analyze(p)
    issues=[i['reason'] for i in analysis['issues'] if i['level']=='冲突']
    if issues:raise ValueError('自动布盘冲突 · '+'，'.join(dict.fromkeys(issues))[:220])
    p['selectionNotes']={k:list(v) for k,v in notes.items()}
    result=plan(p)
    verdicts=hardware.assess(items,result,notes)
    return dict(p=p,analysis=analysis,stamp=None,procurement=result,verdicts=verdicts,
                manuals=hardware.manuals(items,p,analysis['audit']),criteria=p.get('criteria',{}),scope=scope,checks=checks)

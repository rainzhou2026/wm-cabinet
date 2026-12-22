"""由器件和随柜附件计算采购缺口，保留工程中登记的供货归属。"""
from collections import defaultdict
import re

if __package__:
    from .mounting import purchase_parts
    from .appearance import product
else:
    from mounting import purchase_parts
    from appearance import product


def _key(text):
    return " ".join(text.split()).casefold()


def _stock(text, known):
    for line in text.splitlines():
        label = line.strip()
        if not label:
            continue
        if _key(label) not in known:
            # 兼容“型号 ×2”“型号 2台”，型号中的 X 和末尾数字不拆开。
            label=re.sub(r'(?:\s*[×*]\s*|\s+[Xx]\s*|\s+)(\d+)(?:台|只|个|套|件|片|根)?$',r' \1',label)
        # 完整型号可能含空格、末尾数字或小数逗号，例如 PT 2,5。
        qty = 1
        match = re.search(r"(?<=[\s,，])[0-9]+(?:\.[0-9]+)?$", label)
        if match and _key(label) not in known:
            part = label[:match.start()].rstrip().rstrip(",，").rstrip()
            count = match.group()
            decimal = (part[-1:].isdigit() and label == part + "," + count
                       and _key(part) not in known)
            if part and not decimal:
                label = part
                qty = float(count) if "." in count else int(count)
                if qty <= 0 or qty > 1_000_000:
                    raise ValueError("库存数量须大于 0 且不超过 1000000")
        yield label, qty


def _join(values):
    return "、".join(dict.fromkeys(v for v in values if v))


def plan(p):
    groups, aliases = defaultdict(list), defaultdict(set)
    devices,extras=purchase_parts(p)
    for d in [*devices,*extras]:
        if d.get("boundary"):
            continue
        order, model = d.get("order", "").strip(), d.get("model", "").strip()
        size = " × ".join(f"{d[k]:g}" for k in ("w", "h", "d") if k in d)
        identity = ("order", _key(order)) if order else (
            "model", _key(d.get("brand", "")), _key(model or d.get("name", "")), size)
        group = (identity, d.get("unit") or "件")
        groups[group].append((d, size))
        for alias in (order, model):
            if alias:
                aliases[_key(alias)].add(group)

    stocks, other = defaultdict(float), {}
    if __package__:
        from .hardware import inventory
    else:
        from hardware import inventory
    for entry in inventory(p.get("stock", ""),aliases)[0]:
        label,qty=entry['label'],entry['qty']
        alias = _key(entry['code'])
        if _key(label) in aliases:alias=_key(label)
        matches = aliases.get(alias, ())
        match = next(iter(matches)) if len(matches) == 1 else None
        if match and match[0][0] == "order":
            if match[1] in ('件','台','套','个','片','只','根') and int(qty)!=qty:
                raise ValueError(label+' 按'+match[1]+'计数，库存数量应为整数')
            stocks[match] += qty
        else:
            reason = ("匹配多个订货号或单位" if len(matches) > 1 else
                      "缺少订货号" if matches else "未找到对应订货号或完整型号")
            state='待匹配'
            if not matches and entry['key'] and p.get('fixture')=='assembled':
                state,reason=p.get('selectionNotes',{}).get(entry['key'],['未选用','本次方案没有使用该规格'])
            row = other.setdefault(alias, dict(order=label, stock=0, note=reason,status=state))
            row["stock"] += qty

    rows = []
    for key, entries in groups.items():
        def joined(field):
            return _join(d.get(field, "").strip() for d, _ in entries)

        supply = defaultdict(float)
        for d, _ in entries:
            supply[d.get("supplier", "厂购")] += d.get("qty", 1)
        demand, owner, site, factory = sum(supply.values()), supply["甲供"], supply["现场自备"], supply["厂购"]
        unknown = round(demand - owner - site - factory, 6)
        count = stocks[key]
        available = max(0, count - owner - site)
        used = min(available, factory)
        shortage = round(factory - used, 6)
        spare = round(max(0, available - factory - unknown), 6)
        order = entries[0][0].get("order", "").strip()
        notes = [joined("note")]
        for item,_ in entries:
            ref = product(item) or {}
            number = ref.get("facts",{}).get("part_number")
            if number and number!=order:
                notes.append("厂家物料号 "+str(number))
        status = ("订货待核" if not order else "供货待核" if unknown else
                  "待采购" if shortage else "有备用" if spare else "已覆盖" if factory else "已指定供货")
        rows.append(dict(status=status, order=order, model=joined("model"), name=joined("name"),
                         brand=joined("brand"), tags=joined("tag"), unit=key[1],
                         size=_join(size for _, size in entries), note=_join(notes),
                         demand=round(demand, 6), owner=round(owner, 6), site=round(site, 6),
                         factory=round(factory, 6), unknown=unknown, stock=round(count, 6),
                         used=round(used, 6), shortage=shortage, spare=spare))
    for item in other.values():
        rows.append(dict(status=item["status"], order=item["order"], model="", brand="", name="现有硬件",
                         size="", tags="", unit="", note=item["note"], stock=round(item["stock"], 6),
                         demand=0, owner=0, site=0, factory=0, unknown=0, used=0, shortage=0, spare=0))
    rows.sort(key=lambda r: (not r["shortage"], r["order"] or r["model"]))
    summary = dict(required=len(groups), shortage=sum(r["shortage"] > 0 for r in rows),
                   pending=sum(r["status"] in ("订货待核", "供货待核") for r in rows),
                   unmatched=sum(item["status"]=="待匹配" for item in other.values()), spare=sum(r["spare"] > 0 for r in rows))
    return dict(rows=rows, requirement=p.get("requirement", ""), summary=summary)


def sheet(p, book, _sheet):
    result = plan(p)
    headers = "状态 订货号 名称 需求 已有 厂购抵扣 采购缺口 备用 单位 甲供 现场自备 原厂购 归属待核 品牌 完整型号 宽×高×深(mm) 对应位号 备注"
    fields = ("status order name demand stock used shortage spare unit owner site factory "
              "unknown brand model size tags note").split()
    note = "已有数量先预留甲供和现场自备，余额抵扣厂购。订货待核、待匹配项未抵扣。"
    if result["requirement"]:
        note += "\n需求说明　" + result["requirement"]
    _sheet(book, "采购缺口", headers, ([r[k] for k in fields] for r in result["rows"]), note)

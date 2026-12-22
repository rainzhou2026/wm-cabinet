"""安装示例配方所用的器件参数和示意图。已有档案保持原样。"""
import json
from pathlib import Path
from appearance import WEB
from oem_store import Registry

root = Path(__file__).resolve().parent
if __name__ == '__main__':
    (root/'workspace').mkdir(exist_ok=True)
    registry = Registry(root/'workspace')
    records = json.loads((root/'recipes/servo-parts.json').read_text(encoding='utf8'))
    for key, item in records.items():
        if key in registry.entries:
            continue
        files = {item[k]:(WEB/'products'/item[k]).read_bytes()
                 for k in ('image','faceImage') if item.get(k)}
        registry._publish(item['order'],item,files)
    print('示例器件已就绪',len(records))

    checks = registry.root/'checks'
    checks.mkdir(exist_ok=True)
    path = checks/'oem-xb5avb1.json'
    if not path.exists():
        with path.open('xb') as f:
            f.write((root/'recipes/xb5avb1-check.json').read_bytes())

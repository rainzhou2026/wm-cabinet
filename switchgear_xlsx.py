"""成套柜方案工作簿。用户文本均作为字面量写入，报价小计由公式计算。"""
from math import ceil
from unicodedata import east_asian_width

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.properties import PageSetupProperties

if __package__:
    from .switchgear import MISSING, ROLES, cabinet_family
else:
    from switchgear import MISSING, ROLES, cabinet_family


def workbook(p, a):
    book = Workbook()
    book.remove(book.active)

    def sheet(title, fields, widths, data, note):
        ws = book.create_sheet(title)
        last = get_column_letter(len(fields))
        ws.sheet_view.showGridLines = False
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w
        for n, text in enumerate((p['code']+'   '+p['title']+'   /   '+title+'（方案草稿）',note), 1):
            ws.merge_cells(f'A{n}:{last}{n}')
            ws.cell(n,1,text).data_type = 's'
        ws.append(fields)
        for rec in data:
            ws.append(rec)
        for i, row in enumerate(ws.iter_rows(), 1):
            lines = 1
            for j, cell in enumerate(row):
                if i < 3 and j:
                    continue
                if isinstance(cell.value, str):
                    cell.data_type = 's'
                    length = sum(2 if east_asian_width(c) in 'WFA' else 1 for c in cell.value)
                    lines = max(lines,ceil(length / ((sum(widths) if i < 3 else widths[j])-3)))
                cell.font = Font(name='宋体',size=14 if i==1 else 12 if i==3 else 10.5,bold=i in (1,3))
                cell.alignment = Alignment(vertical='center',wrap_text=True)
                if i==3 or (i>3 and i%2):
                    cell.fill = PatternFill('solid',fgColor='E5EDF3' if i==3 else 'F5F8FA')
            ws.row_dimensions[i].height = max(30 if i<=3 else 23,lines*17+6)
        ws.freeze_panes = 'B4'
        ws.auto_filter.ref = f'A3:{last}{ws.max_row}'
        ws.print_title_rows = '1:3'
        ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
        ws.page_setup.orientation='landscape'
        ws.page_setup.paperSize = ws.PAPERSIZE_A4
        ws.page_setup.fitToWidth=1
        ws.page_setup.fitToHeight=0
        ws.oddFooter.center.text='&P / &N'
        return ws

    cabinets, bars, feeds = [], [], []
    for row,s in zip(p['rows'],a['summary']):
        bars.append([s['label'],s['width'] or MISSING,s['bar'],s['area'] or MISSING,
                     row['count'] or MISSING,s['length'] or MISSING])
        for c in row['cabinets']:
            cabinets.append([c['tag'], cabinet_family(row, c),row['voltage'], ROLES[c['role']], c['name'],
                             c['qty'] if c['role']=='out' else '—', '见出线回路' if c.get('feeds') else c['current'] or MISSING,
                             *(c[k] or MISSING for k in ['width','height','depth']), c['note']])
            for n,feed in enumerate(c.get('feeds',[]),1):
                feeds.append([c['tag'],cabinet_family(row,c),n,feed['name'],feed['current'] or MISSING,
                              *(feed['specs'].get(k) or MISSING for k in ['switch','ct']),
                              feed['specs'].get('relay') or (MISSING if cabinet_family(row,c)=='KYN28A-12' else '—')])
    sheet('柜列明细',['柜号','系列','系统电压 V','柜型','回路名称','出线回路数','电流 A','宽 mm','高 mm','深 mm','备注'],
          [13,15,14,17,21,14,12,11,11,11,32],cabinets,'按柜列从左至右排列。尺寸、选型与图纸需经专业复核。')
    sheet('母排估算',['柜列','总宽 mm','材质及规格','单根截面 mm²','贯通总根数','通长合计 m'],
          [14,16,35,20,18,18],bars,'按整列净宽乘总根数估算，未计分段、弯折、搭接、支路和损耗。不能作为下料依据。')
    data = [[x['location'],x['name'],x['detail'],x['spec'] or ('见规格' if x['part']=='bar' else MISSING),
             x['unit'],x['qty'],x['price'],None] for x in a['items']]
    ws = sheet('清单报价',['位置','项目','规格','选用型号或说明','单位','数量','单价 / 元','金额 / 元'],
               [15,19,29,32,9,13,18,21],data,'空白单价或数量不计金额。含所列功能单元、补充器件和母排，未计安装、税费及其他配套费用。')
    n=ws.max_row
    for i in range(4,n+1):
        ws[f'H{i}']=f'=IF(COUNT(F{i}:G{i})=2,ROUND(F{i}*G{i},2),"")'
        for col in 'GH':
            ws[f'{col}{i}'].number_format='#,##0.00'
    for i,(title,formula) in enumerate([
            ('待补项数', f'=ROWS(H4:H{n})-COUNT(H4:H{n})'),
            ('已报价小计',f'=IF(COUNT(H4:H{n})=0,"待确认",SUM(H4:H{n}))'),
            ('清单合计',f'=IF(H{n+1}=0,SUM(H4:H{n}),"待确认")')],n+1):
        ws.cell(i,7,title)
        ws.cell(i,8,formula)
        for c in (7,8):
            ws.cell(i,c).font=Font(name='宋体',size=10.5,bold=True)
        if i>n+1:
            ws.cell(i,8).number_format='#,##0.00'
        ws.row_dimensions[i].height=22
    issues=[]
    for entry in a['issues']:
        i,j=entry['row'],entry['cabinet']
        location='整站' if i is None else a['summary'][i]['label']
        if j is not None:
            location+=' / '+p['rows'][i]['cabinets'][j]['tag']
        issues.append([location,'结构冲突' if entry['conflict'] else '待确认',entry['text']])
    sheet('方案核对',['位置','类别','核对内容'],[26,17,88],issues,
          '方案未进行保护整定、短路、温升或绝缘验证。所有核对项均须由专业人员确认。')
    if feeds:
        sheet('出线回路',['柜号','系列','序号','回路名称','电流 A','主开关','电流互感器组','保护装置'],
              [14,16,10,24,15,27,25,26],feeds,'仅列逐路选型的出线柜。单价与数量见清单报价，每面柜只计一套柜体。')
    return book

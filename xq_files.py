"""Offline text import. No uploaded paths are opened and no attachment is saved."""
import io
import re
import threading
from pathlib import PurePath
from zipfile import ZipFile

MAX_UPLOAD = 16 * 1024 * 1024
MAX_TEXT = 200000
TEXT_EXT = set("""txt log md markdown rst csv tsv json jsonl xml html htm css js jsx ts tsx
py pyw ipynb java c h cpp cc cxx hpp cs go rs swift kt scala php lua rb sql sh ps1 bat cmd
ini cfg conf yaml yml toml vue tex srt vtt ass diff patch mjs mts cjs dart r
properties gradle less scss sass kotlin zig dockerfile""".split())
OFFICE = {'docx','xlsx','pptx'}
_pdf_lock = threading.Lock()

class ImportFailure(ValueError):
    pass

class Collector:
    def __init__(self):
        self.parts = []
        self.size = 0
        self.cut = False
    def put(self, value):
        if not value:
            return
        left = MAX_TEXT - self.size
        if len(value) > left:
            self.cut = True
        if left > 0:
            self.parts.append(value[:left])
            self.size += len(value[:left])

def pdf_text(data, out):
    import pypdfium2 as pdf
    with _pdf_lock:
        doc = pdf.PdfDocument(data)
        try:
            total = len(doc)
            missing = 0
            for i in range(min(total,300)):
                if out.cut:
                    break
                page = doc[i]
                try:
                    layer = page.get_textpage()
                    try:
                        text = layer.get_text_bounded().strip()
                    finally:
                        layer.close()
                finally:
                    page.close()
                if text:
                    out.put(f'\n[第 {i+1} 页]\n{text}\n')
                else:
                    missing += 1
            if total > 300:
                out.cut = True
            if not out.size:
                raise ImportFailure('PDF 没有可提取的文字。扫描件请把需要的页截图粘贴到输入框。')
            note = f'共 {total} 页'
            if total > 300:
                note += '，仅读取前 300 页'
            if missing:
                note += f'，跳过 {missing} 页无文字内容'
            return note
        finally:
            doc.close()

def office_text(data, ext, out):
    from lxml import etree as E
    with ZipFile(io.BytesIO(data)) as z:
        infos = z.infolist()
        if len(infos) > 4000 or sum(i.file_size for i in infos)>100*1024*1024:
            raise ImportFailure('文档解压后过大，请拆成较小的文件。')
        files=set(z.namelist())
        def xml(p):
            if z.getinfo(p).file_size > 24*1024*1024:
                raise ImportFailure('单个工作表或文档正文过大，请拆分。')
            body=z.read(p)
            if b'<!DOCTYPE' in body.upper():
                raise ImportFailure('不支持含自定义 XML 实体的文档。')
            return E.fromstring(body,parser=E.XMLParser(load_dtd=False,resolve_entities=False,no_network=True))
        def text_of(n):
            return ''.join(el.text or '' for el in n.iter('{*}t'))
        def paragraphs(tree):
            for p in tree.iter('{*}p'):
                line=text_of(p).strip()
                if line:
                    out.put(line+'\n')
                if out.cut:break
        def numbered(expr):
            return sorted((p for p in files if re.fullmatch(expr,p)),key=lambda p:int(re.search(r'(\d+)\.xml$',p)[1]))
        if ext=='docx':
            paragraphs(xml('word/document.xml'))
            return '正文与表格文字'
        if ext=='pptx':
            slides=numbered(r'ppt/slides/slide\d+\.xml')
            for i,p in enumerate(slides):
                pos=out.size
                paragraphs(xml(p))
                if out.size>pos:
                    out.put(f' 〔第 {i+1} 张结束〕\n')
                if out.cut:break
            return f'{len(slides)} 张幻灯片'
        strings=[]
        if 'xl/sharedStrings.xml' in files:
            strings=[text_of(s) for s in xml('xl/sharedStrings.xml').iter('{*}si')]
        book=xml('xl/workbook.xml')
        rels={e.get('Id'):e.get('Target','').lstrip('/') for e in xml('xl/_rels/workbook.xml.rels') if e.get('TargetMode')!='External'}
        sheets=[]
        for sheet in book.iter('{*}sheet'):
            if sheet.get('state','visible')!='visible':continue
            name=sheet.get('name','表')
            path=rels.get(sheet.get('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id'),'')
            if not path.startswith('xl/'):path='xl/'+path
            if path in files:sheets.append((name,path))
        for name,p in sheets:
            first=True
            for row in xml(p).iter('{*}row'):
                values=[]
                for cell in row.iter('{*}c'):
                    kind=cell.get('t','n')
                    val=cell.findtext('{*}v') or ''
                    if kind=='s' and val.isdigit():val=strings[int(val)]
                    elif kind=='inlineStr':val=text_of(cell)
                    elif kind=='b':val='TRUE' if val=='1' else 'FALSE'
                    if not val and cell.find('{*}f') is not None:val='='+str(cell.findtext('{*}f') or '')
                    if val:values.append(f"{cell.get('r','')}={val}")
                if values:
                    if first:
                        out.put(f'\n[工作表 {name}]\n')
                        first=False
                    out.put(' | '.join(values)+'\n')
                if out.cut:break
            if out.cut:break
        return f'{len(sheets)} 个可见工作表'

def extract(name,data):
    name=PurePath(name.replace('\\','/')).name[:200].strip()
    ext=name.rsplit('.',1)[-1].lower()
    if not data:raise ImportFailure('文件为空。')
    if len(data)>MAX_UPLOAD:raise ImportFailure('单个文件最多 16 MiB。')
    out=Collector()
    try:
        if ext=='pdf':
            note=pdf_text(data,out)
        elif ext in OFFICE:
            note=office_text(data,ext,out)
        elif ext in TEXT_EXT or name.lower() in ('readme','makefile','license'):
            s=None
            encs=['utf-16'] if data.startswith((b'\xff\xfe',b'\xfe\xff')) else ['utf-8-sig','gb18030']
            for enc in encs:
                try:s=data.decode(enc);break
                except UnicodeError:pass
            if s is None or '\x00' in s or any(ord(c)<8 for c in s[:2000]):
                raise ImportFailure('无法识别文本编码，请另存为 UTF-8。')
            out.put(s);note='纯文本'
        else:
            raise ImportFailure('暂不支持此格式。可用 TXT、代码、CSV、PDF、DOCX、XLSX、PPTX 或图片。')
    except ImportFailure:raise
    except Exception as e:
        raise ImportFailure('文件无法读取。请检查格式、文件是否损坏或有密码。') from e
    text=''.join(out.parts).replace('\r\n','\n').strip()
    if not text:raise ImportFailure('未提取到有效文字，请上传含有正文的文件。')
    if out.cut:note+=' · 仅取前 20 万字符以内的内容'
    return dict(name=name,text=text,chars=len(text),note=note,partial=out.cut)

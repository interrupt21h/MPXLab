"""Import an explicitly obtained OSM event-list HTML or event CSV into JSON."""
import argparse,csv,json
from html.parser import HTMLParser
from pathlib import Path
class Tables(HTMLParser):
    def __init__(self):super().__init__();self.rows=[];self.row=None;self.cell=None
    def handle_starttag(self,tag,attrs):
        if tag=='tr':self.row=[]
        if tag in ('td','th') and self.row is not None:self.cell=[]
    def handle_data(self,data):
        if self.cell is not None:self.cell.append(data)
    def handle_endtag(self,tag):
        if tag in ('td','th') and self.cell is not None and self.row is not None:self.row.append(' '.join(''.join(self.cell).split()));self.cell=None
        if tag=='tr' and self.row is not None:self.rows.append(self.row);self.row=None

def parse_html(html):
    p=Tables();p.feed(html);result={}
    for row in p.rows:
        # Verified OSM event table: Code, Description, N, Q, T, D, U, C, R.
        if len(row)<5 or not row[0].isdigit() or not 1<=int(row[0])<=2047 or not row[1]:continue
        code=str(int(row[0]));entry={'description':row[1],'columns':row}
        if code in result and result[code]!=entry:raise ValueError(f'Conflicting entries for code {code}')
        result[code]=entry
    return result

def main():
    p=argparse.ArgumentParser();p.add_argument('source');p.add_argument('output');p.add_argument('--minimum',type=int,default=1000);a=p.parse_args();src=Path(a.source)
    if src.suffix.lower()=='.csv':
        with src.open(newline='',encoding='utf-8-sig') as f: entries={str(int(r['code'])):{'description':r['description']} for r in csv.DictReader(f) if 0<int(r['code'])<=2047}
    else:entries=parse_html(src.read_text(encoding='utf-8'))
    if len(entries)<a.minimum:raise SystemExit(f'Only {len(entries)} codes; check input format/completeness')
    Path(a.output).write_text(json.dumps({'source':str(src),'events':entries},indent=2,ensure_ascii=False));print(f'{len(entries)} imported codes')
if __name__=='__main__':main()

from pathlib import Path
import sys,threading,secrets,json,io,base64,time,ipaddress,math
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from http.cookies import SimpleCookie
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'.cache/mobilelibs'))
import qrcode,pypdfium2 as pdf
from pypdf import PdfReader
from PIL import Image
build=root/'web'
pc='127.0.0.1'
lan=sys.argv[1] if len(sys.argv)>1 else pc
assert ipaddress.ip_address(lan).is_private
private=root/'workshop/mobile/private'
private.mkdir(exist_ok=True)
pin=private/'code.txt'
if not pin.exists():pin.write_text(str(secrets.randbelow(9000000000)+1000000000))
key=pin.read_text().strip()
session=secrets.token_urlsafe(32)
state=private/'state.json'
lock=threading.Lock()
attempts={}
def stringify(a):return json.dumps(a,ensure_ascii=False,separators=(',',':'))
def read():return json.loads(state.read_bytes()) if state.exists() else {'projects':[],'rev':0}
def project(data):
    with lock:
        previous=read()
        if data is None:return previous
        obj=json.loads(data)
        if obj['rev']!=previous['rev']:return {'error':'数据已更新，请刷新后重试'}
        ps=obj['projects']
        assert ps and any(p['id']==obj['selected'] for p in ps)
        for p in ps:
            assert 1<=len(p['points'])<=40 and isinstance(p['title'],str)
            for point in p['points']:
                assert isinstance(point['name'],str)
                for k in ['photo','ref']:
                    if point.get(k):assert point[k].startswith('data:image/jpeg;base64,')
        if 'venue' in previous:
            for k in ('reads28','unplaced','venue','version26'):
                if k in previous:obj[k]=previous[k]
            if [p for p in ps if p.get('studio')]!=[p for p in previous['projects'] if p.get('studio')]:return {'error':'照片场地请在 26 号工具中修改'}
            before=next(p for p in previous['projects'] if p['id']=='saig28-site')
            after=next(p for p in ps if p['id']=='saig28-site')
            if [p['name'] for p in before['points']]!=[p['name'] for p in after['points']]:return {'error':'请在场地方案中调整联动点位'}
            for p,q in zip(before['points'],after['points']):
                if p!=q:return {'error':'赛场请从手机或电脑实时看板上传并核数'}
        obj['rev']+=1
        tmp=state.with_suffix('.tmp')
        tmp.write_text(stringify(obj),encoding='utf8')
        tmp.replace(state)
        if 'tasks' in globals():tasks.notify()
        return {'rev':obj['rev']}
def render(raw):
    with lock:
        doc=pdf.PdfDocument(raw)
        try:
            if len(doc)!=1:return {'error':'请先将多页 PDF 拆分为单页设计稿'}
            page=doc[0]
            w,h=page.get_size()
            if not(1<w<5000 and 1<h<5000):return {'error':'PDF 版面大小超出范围'}
            info=PdfReader(io.BytesIO(raw)).pages[0]
            box=info.trimbox
            tw,th=map(float,(box.width,box.height))
            if page.get_rotation()%180:tw,th=th,tw
            if not 0<tw<=w+.05 or not 0<th<=h+.05:tw,th=w,h
            scale=min(340/72,math.sqrt(24000000/(w*h)))
            bitmap=page.render(scale=scale)
            im=bitmap.to_pil().convert('RGB')
            label=''
            # Exclude existing slug/crop marks when an explicit BleedBox exists.
            if '/BleedBox' in info and not page.get_rotation() and not info.cropbox.left and not info.cropbox.bottom:
                b=info.bleedbox
                if 0<=float(b.left)<float(b.right)<=w+.02 and 0<=float(b.bottom)<float(b.top)<=h+.02:
                    if h-float(b.top)>4:
                        strip=im.crop((0,0,im.width,max(1,int((h-float(b.top))*scale))))
                        bb=io.BytesIO();strip.save(bb,format='JPEG',quality=96)
                        label='data:image/jpeg;base64,'+base64.b64encode(bb.getvalue()).decode()
                    im=im.crop((float(b.left)*scale,(h-float(b.top))*scale,float(b.right)*scale,(h-float(b.bottom))*scale))
            buf=io.BytesIO();im.save(buf,format='JPEG',quality=98)
            return dict(label=label,w=round(tw*25.4/72,2),h=round(th*25.4/72,2),src='data:image/jpeg;base64,'+base64.b64encode(buf.getvalue()).decode())
        finally:doc.close()
def qr(value):
    b=io.BytesIO();qrcode.make(value).save(b,format='PNG')
    return base64.b64encode(b.getvalue()).decode()
def dashboard(local):
    template=Path(__file__).with_name('portal.html').read_text(encoding='utf8')
    link='http://'+lan+':18228/'
    code=('<img width=222 src="data:image/png;base64,'+qr(link+'#field='+key)+'"><p>安卓手机连同一 Wi-Fi，扫码直接打卡。<br>下方为手动连接码。</p><h2>'+key+'</h2><p>电脑 IP　'+lan+'</p>') if local else '<p>安卓安装后，从「连接电脑」输入此地址和电脑上的连接码。</p><h2>'+lan+'</h2>'
    return template.replace('{{code}}',code).replace('{{link}}',link).replace('{{pin}}',key)
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def out(self,data,mime='text/html; charset=utf-8',status=200,cookie=False):
        if isinstance(data,dict):
            mime='application/json';data=stringify(data)
        if isinstance(data,str):data=data.encode()
        self.send_response(status)
        for k,v in [('Content-Type',mime),('Content-Length',str(len(data))),('Cache-Control','private,no-store'),('X-Frame-Options','DENY'),('Referrer-Policy','no-referrer'),('X-Content-Type-Options','nosniff'),('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; script-src 'self' 'unsafe-inline' 'wasm-unsafe-eval'; worker-src 'self' blob:; connect-src 'self' blob: data:; base-uri 'none'; form-action 'self'")]:self.send_header(k,v)
        if cookie:self.send_header('Set-Cookie','hive='+session+'; HttpOnly; SameSite=Strict; Path=/')
        if mime=='application/vnd.android.package-archive':self.send_header('Content-Disposition','attachment; filename=Hive28.apk')
        self.end_headers();self.wfile.write(data)
    def do_GET(self):self.route(False)
    def do_POST(self):self.route(True)
    def route(self,post):
        addr=self.server.server_address[0]
        client=self.client_address[0]
        local=addr==pc
        if self.headers.get('Host')!=addr+':18228' or not ipaddress.ip_address(client).is_private:return self.out('Forbidden',status=403)
        if self.headers.get('Origin','http://'+addr+':18228')!='http://'+addr+':18228':return self.out('Forbidden',status=403)
        path=self.path.split('?')[0]
        if path=='/health':return self.out({'service':'Hive28-29','ready':True})
        if path in ['/tasks','/events','/board','/qr','/task','/feed'] or path.startswith('/install/'):
            return tasks.handle(self,path,local,post)
        jar=SimpleCookie(self.headers.get('Cookie',''))
        logged=local or ('hive' in jar and secrets.compare_digest(jar['hive'].value,session))
        supplied=self.headers.get('X-Project','')
        good=secrets.compare_digest(supplied.encode(),key.encode())
        if not logged and len([t for t in attempts.get(client,[]) if time.time()-t<60])>=12 and path=='/auth':return self.out({'error':'请稍后再试'},status=429)
        if not logged and not good:
            if path=='/' and not post:return self.out(Path(__file__).with_name('login.html').read_bytes())
            now=time.time()
            recent=[t for t in attempts.get(client,[]) if now-t<60]
            attempts[client]=recent+[now]
            return self.out({'error':'请核对电脑连接码'},status=429 if len(recent)>10 else 403)
        if path=='/auth' and good:return self.out({'ok':True},cookie=True)
        if path=='/':return self.out(dashboard(local))
        if path in ['/28','/29','/ocr.js','/Hive28.apk'] and not post:
            f={'/28':build/'field.html','/29':build/'print.html','/ocr.js':build/'ocr.js','/Hive28.apk':root/'deliverables/order-28/app/Hive28.apk'}[path]
            if not f.exists():return self.out('Preparing',status=503)
            return self.out(f.read_bytes(),{'/ocr.js':'application/javascript','/Hive28.apk':'application/vnd.android.package-archive'}.get(path,'text/html; charset=utf-8'))
        try:
            raw=None
            if post:
                size=int(self.headers['Content-Length'])
                if not 0<size<=(64 if path=='/api/28' else 30)*1024**2:return self.out({'error':'项目最多 64 MB，PDF 最多 30 MB'},status=413)
                self.connection.settimeout(20);raw=self.rfile.read(size)
            if path=='/api/28' and (good or local):return self.out(project(raw))
            if path=='/api/pdf' and post and raw.startswith(b'%PDF-'):return self.out(render(raw))
        except (ConnectionAbortedError,ConnectionResetError,BrokenPipeError):return
        except Exception:return self.out({'error':'内容解析失败，请检查文件结构或项目数据'},status=400)
        return self.out('Not found',status=404)
if __name__=='__main__':
    token=private/'feed.secret'
    if not token.exists():token.write_text(secrets.token_urlsafe(32))
    from dispatch28 import Tasks
    tasks=Tasks(sys.modules[__name__])

    main=ThreadingHTTPServer((pc,18228),Handler)
    if lan!=pc:
        other=ThreadingHTTPServer((lan,18228),Handler)
        threading.Thread(target=other.serve_forever,daemon=True).start()
    main.serve_forever()
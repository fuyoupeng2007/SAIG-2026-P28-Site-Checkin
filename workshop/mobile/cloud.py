from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from http.cookies import SimpleCookie
from pathlib import Path
from dispatch28 import Tasks
from PIL import Image
import threading,secrets,time,json,tempfile,os,shutil,html,base64,io
Image.MAX_IMAGE_PIXELS=12000000
pool={}
lock=threading.RLock()
photos=threading.BoundedSemaphore(1)
base=Path(__file__).parent
dashboard=(base/'tasks.html').read_text('utf8')
dashboard=dashboard[:dashboard.index('<a href="/26">')]+'''<a href="/28" target="_blank">打开现场打卡端 ↗</a><span id=signal>网页演练</span><button id=install hidden></button>'''+dashboard[dashboard.index('</div></header>'):]
dashboard=dashboard[:dashboard.index('phoneStatus();setInterval')] + """$('phone').textContent='先发布点位，再打开上方现场打卡端提交样例图，回到这里复核。请勿上传私人照片。演练数据闲置 30 分钟后失效。'
loadBoard();window.addEventListener('focus',()=>loadBoard())
</script></html>"""
dashboard=dashboard.replace('发布到手机','发布到打卡端').replace('项目内网','本站').replace('手机前台约每 3 秒同步。选点位拍照或从相册上传后，右侧会显示回执。','请在同一浏览器内打开现场打卡端。')
dashboard=dashboard.replace('? ??????','? ??????').replace('? ??','? ??').replace('????????????','????????????????').replace('??????','????????').replace('?????????????????','????????????????')
class Room:
 def __init__(self):
  self.private=Path(tempfile.mkdtemp())
  self.lock=threading.RLock()
  self.lan='localhost'
  self.state=self.private/'data.json'
  (self.private/'feed.secret').write_text(secrets.token_urlsafe(32))
  pts=[]
  for i,name in enumerate(['签到台','主舞台','指引牌']):
   b=io.BytesIO()
   Image.new('RGB',(300,160),['#32485c','#943a30','#367058'][i]).save(b,'JPEG')
   pts.append(dict(name=name,scope='请核对现场布置',ref='data:image/jpeg;base64,'+base64.b64encode(b.getvalue()).decode()))
  self.state.write_text(json.dumps(dict(selected='demo',rev=0,projects=[dict(id='demo',title='展会现场 · 体验项目',points=pts)])))
  self.tasks=Tasks(self)
 def stringify(self,data):return json.dumps(data)
 def read(self):return json.loads(self.state.read_bytes())
def field(room):
 rows=[]
 with room.lock:
  st=room.read()
  for k,v in room.tasks.tickets['live'].items():
   m=room.tasks.mobile(v,st)
   rows.append(f"""<section><h2>{html.escape(m['point'])}</h2><p>{html.escape(m['note'])}</p>
   <a href="{m['ref']}" download="sample.jpg">下载点位样例图</a>
   <p>状态 · {m['status']} {m['receipt']}</p><input type=file accept="image/jpeg,image/webp,image/png">
   <button onclick="upload(this,'{k}')">提交打卡</button><output></output></section>""")
 return """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>蜂鸟 · 现场打卡</title>
 <style>body{font:16px/1.6 system-ui;margin:32px auto;padding:0 16px;max-width:640px;background:#eef3f5;color:#193147}section{padding:24px;margin:20px 0;background:white;border-radius:18px}input,button,output{display:block;margin-top:18px;max-width:100%}button{background:#126355;color:white;border:0;padding:12px 24px;border-radius:10px;font:inherit}a{color:#126355}</style>
 <a href="/">← 主管调度台</a><h1>现场打卡</h1>请用点位样例图，勿上传私人照片。仅支持 6 MB 以内的 JPEG、PNG 或 WebP。
 <script>async function upload(b,k){const f=b.previousElementSibling.files[0],o=b.nextElementSibling;if(!f||f.size>6000000){o.textContent='请选择 6 MB 以内的图片';return}b.disabled=true;try{const r=await fetch('/task',{method:'POST',headers:{'X-Ticket':k,'X-Upload':crypto.randomUUID()},body:f});const a=await r.json();o.textContent=a.error||('回执 '+a.receipt+' · '+a.status)}catch{o.textContent='上传失败，请刷新重试'}finally{b.disabled=false}}</script>"""+(''.join(rows) or '<p>暂无任务，请先在主管调度台发布点位。</p>')
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*a):pass
 def out(self,data,mime='text/html; charset=utf-8',status=200):
  if isinstance(data,dict):data=json.dumps(data);mime='application/json'
  if isinstance(data,str):data=data.encode()
  self.send_response(status)
  self.send_header('Content-Type',mime)
  self.send_header('Content-Length',str(len(data)))
  self.send_header('Cache-Control','no-store')
  self.send_header('X-Frame-Options','DENY')
  self.send_header('X-Content-Type-Options','nosniff')
  if getattr(self,'issue',False):self.send_header('Set-Cookie','__Host-room='+self.key+'; Path=/; Secure; HttpOnly; SameSite=Strict')
  self.end_headers();self.wfile.write(data)
 def do_GET(self):self.route(False)
 def do_POST(self):self.route(True)
 def route(self,post):
  self.connection.settimeout(15)
  path=self.path.split('?')[0]
  if path=='/health':return self.out({'ok':True})
  if path not in ('/','/tasks','/28','/board','/task'):return self.out('',status=404)
  host=self.headers.get('Host','')
  if host not in ['p28.fuyoupeng.net','fuyoupeng-p28.onrender.com','127.0.0.1:18228']:return self.out('',status=403)
  if post and self.headers.get('Origin') not in ['https://'+host,'http://127.0.0.1:18228']:return self.out('',status=403)
  if post and (self.headers.get('Transfer-Encoding') or not self.headers.get('Content-Length','').isdecimal() or len(self.headers['Content-Length'])>7 or int(self.headers['Content-Length'])>6000000):return self.out('',status=413)
  jar=SimpleCookie(self.headers.get('Cookie',''))
  self.key=jar['__Host-room'].value if '__Host-room' in jar else ''
  with lock:
   now=time.monotonic()
   for k in list(pool):
    if pool[k].expiry<now:shutil.rmtree(pool.pop(k).private)
   if self.key not in pool:
    if post or path in ('/board','/task'):return self.out({'error':'演练已过期，请重新进入'},status=403)
    if len(pool)>=70:return self.out('请稍后重试',status=503)
    self.key=secrets.token_urlsafe(32);self.issue=True;pool[self.key]=Room()
   r=pool[self.key];r.expiry=now+1800;r.tasks.host='https://'+host
  if path in ('/','/tasks'):return self.out(dashboard)
  if path=='/28':return self.out(field(r))
  if path=='/task':
   if not self.headers.get('X-Ticket') or self.headers.get('X-Hive'):return self.out('',status=403)
   if not photos.acquire(False):return self.out({'error':'上传繁忙，请稍后再试'},status=429)
   try:return r.tasks.handle(self,path,False,post)
   finally:photos.release()
  return r.tasks.handle(self,path,True,post)
def reap():
 while True:
  time.sleep(60)
  with lock:
   for k in list(pool):
    if pool[k].expiry<time.monotonic():shutil.rmtree(pool.pop(k).private,ignore_errors=True)
threading.Thread(target=reap,daemon=True).start()
if __name__=='__main__':ThreadingHTTPServer(('0.0.0.0',int(os.getenv('PORT','18228'))),Handler).serve_forever()

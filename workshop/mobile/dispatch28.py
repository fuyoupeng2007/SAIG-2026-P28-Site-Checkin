"""Task-scoped mobile uploads, shared project state and desktop events."""
import base64, io, json, time, secrets, threading, datetime, hashlib, re
from pathlib import Path
from PIL import Image, ImageOps
from urllib.parse import urlsplit

def point_code(i):return 'P%02d'%(i+1)
def stamp():return datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
def image_bytes(raw):
    im=Image.open(io.BytesIO(raw))
    if im.format not in ('JPEG','PNG','WEBP') or im.width*im.height>25000000:raise ValueError('不支持的图像')
    im=ImageOps.exif_transpose(im).convert('RGB')
    im.thumbnail((1280,1280),Image.Resampling.LANCZOS)
    return im
def signature(im):
    im=im.resize((16,16),Image.Resampling.BOX)
    return list(im.get_flattened_data()) if hasattr(im,'get_flattened_data') else list(im.getdata())
def distance(a,b):
    d=[sum(abs(x-y) for x,y in zip(p,q))/3 for p,q in zip(a,b)]
    return round(sum(d)/256+sum(v>58 for v in d)/10)
def check(im,points,target):
    f=signature(im);scores=[]
    for i,p in enumerate(points):
        if not p.get('ref'):continue
        try:
            ref=image_bytes(base64.b64decode(p['ref'].split(',',1)[1]))
            scores.append((distance(f,signature(ref)),i))
        except Exception:continue
    own=next((d for d,i in scores if i==target),None)
    if own is None:return None
    best,at=min(scores)
    wrong=at!=target and best+6<own
    mismatch=wrong or own>38
    hint=('更接近 '+point_code(at) if wrong else '与参考图差异明显' if mismatch else '与参考图接近')
    return dict(bad=mismatch,reason=hint+' · 差异 '+str(own))
def status(p):
    if not p.get('photo'):return '缺项'
    if p.get('manual')=='通过':return '已完成'
    if p.get('manual')=='退回':return '退回整改'
    if not p.get('match'):return '待比对'
    return '不符待核' if p['match']['bad'] else '已完成'

class Tasks:
    def __init__(self,server):
        self.s=server
        self.folder=server.private
        self.access=(self.folder/'feed.secret').read_text().strip()
        self.file=self.folder/'published.json'
        self.tickets=json.loads(self.file.read_bytes()) if self.file.exists() else {}
        self.install=self.tickets.setdefault('install',secrets.token_urlsafe(20))
        self.tickets.setdefault('live',{})
        self.save()
        self.events=threading.Condition()
        self.seq=1
        self.last_phone=0;self.phone_version=''
        self.host='http://'+server.lan+':18228'
    def save(self):
        tmp=self.file.with_suffix('.part')
        tmp.write_text(self.s.stringify(self.tickets),encoding='utf8');tmp.replace(self.file)
    def notify(self):
        with self.events:self.seq+=1;self.events.notify_all()
    def stream(self,h):
        h.send_response(200)
        h.send_header('Content-Type','text/event-stream')
        h.send_header('Cache-Control','no-store')
        h.send_header('Connection','close')
        h.end_headers()
        h.close_connection=True
        try:
            while True:
                n=self.seq
                h.wfile.write(('data: %d\n\n'%n).encode());h.wfile.flush()
                with self.events:self.events.wait_for(lambda:self.seq!=n,timeout=15)
        except OSError:pass
    def resolve(self,t,st):
        proj=next((p for p in st['projects'] if p['id']==t['project']),None)
        if not proj or t['index']>=len(proj['points']):raise ValueError('点位已变更')
        return proj,proj['points'][t['index']]
    def mobile(self,t,st):
        proj,p=self.resolve(t,st)
        is_current=p.get('ticketId')==t['id']
        return dict(id=t['id'],project=proj['title'],point=point_code(t['index'])+'  '+p['name'],note=t['note'],tip=(p.get('scope','')+'　'+p.get('tip','')).strip(),ref=p.get('ref',''),
                    receipt=p.get('receipt','') if is_current else '',time=p.get('time','') if is_current else '',
                    status=status(p) if is_current else '待打卡',reason=(p.get('match') or {}).get('reason','') if is_current else '')
    def overview(self,st):
        projects=[]
        for proj in st['projects']:
            rows=[]
            for i,p in enumerate(proj['points']):
                t=next(((k,v) for k,v in self.tickets['live'].items() if v['project']==proj['id'] and v['index']==i),None)
                ticket=None
                if t:
                    k,v=t
                    ticket=dict(id=v['id'],note=v['note'],at=v['at'],done=p.get('ticketId')==v['id'])
                rows.append(dict(actual=p.get('actual',{}),target=p.get('target',{}),boxes=p.get('boxes',[]),scope=p.get('scope',''),xy=p.get('xy',[]),index=i,name=p['name'],code=point_code(i),ticket=ticket,ref=p.get('ref'),photo=p.get('photo'),
                                 receipt=p.get('receipt',''),status=status(p),time=p.get('time',''),reason=(p.get('match') or {}).get('reason','')))
            projects.append(dict(id=proj['id'],title=proj['title'],points=rows))
        return dict(unplaced=[v for v in st.get('unplaced',[]) if v.get('project28','saig28-site')==st['selected']],rev=st['rev'],selected=st['selected'],projects=projects,host=self.host,
                    install=self.host+'/install/'+self.install+'.apk')
    def update(self,st,cmd):
        if cmd['action']=='activate':
            proj=next(p for p in st['projects'] if p['id']==cmd['project'])
            st['selected']=proj['id'];self.persist(st);self.notify();return
        if cmd['action']=='all':
            if st['rev']!=cmd['rev']:raise ValueError('进度已更新')
            proj=next(p for p in st['projects'] if p['id']==cmd['project'])
            for i,p in reversed(list(enumerate(proj['points']))):
                if status(p)=='已完成' or any(t['project']==proj['id'] and t['index']==i for t in self.tickets['live'].values()):continue
                self.tickets['live'][secrets.token_urlsafe(24)]=dict(project=proj['id'],index=i,note='按点位清单拍摄，核对数量及位置。',at=stamp(),id=secrets.token_hex(4).upper())
            st['selected']=proj['id']
            self.save();self.persist(st);self.notify();return
        proj,p=self.resolve(cmd,st)
        i=cmd['index']
        if not isinstance(i,int) or i<0:raise ValueError()
        action=cmd['action']
        if action in ['publish','cancel']:
            keep={k:v for k,v in self.tickets['live'].items() if v['project']!=proj['id'] or v['index']!=i}
            if action=='publish':
                keep[secrets.token_urlsafe(24)]=dict(project=proj['id'],index=i,note=str(cmd.get('note','')).strip()[:140] or '按参考图拍摄现场，上传清晰照片。',at=stamp(),id=secrets.token_hex(4).upper())
            self.tickets['live']=keep;self.save()
            if action=='publish' and st['selected']!=proj['id']:
                st['selected']=proj['id']
                self.persist(st)
        elif action in ['approve','reject']:
            if action=='approve' and p.get('target') and p.get('actual')!=p['target']:raise ValueError('请先核对物料数量')
            if not p.get('photo') or cmd.get('rev')!=st['rev']:raise ValueError('进度已变化，请重试')
            p['manual']='通过' if action=='approve' else '退回';p['review']=stamp()
            self.persist(st)
        else:raise ValueError()
        self.notify()
    def persist(self,st):
        st['rev']+=1
        output=self.s.stringify(st).encode()
        if len(output)>64*1024*1024:raise ValueError('项目已满')
        path=self.s.state;tmp=path.with_suffix('.part');tmp.write_bytes(output);tmp.replace(path)
    def handle(self,h,path,local,post):
        s=self.s
        if path=='/feed' and not post:
            if not secrets.compare_digest(h.headers.get('X-Ticket','').encode(),self.access.encode()):
                return h.out({'error':'请使用此项目的新版客户端'},status=403)
            if h.client_address[0]!=s.lan and not h.client_address[0].startswith('127.'):
                self.last_phone=time.monotonic()
                self.phone_version='6.0' if h.headers.get('X-Hive-App')=='6' else '旧版'
            with s.lock:
                st=s.read()
                entries=[]
                for k,t in reversed(list(self.tickets['live'].items())):
                    if t['project']!=st['selected']:continue
                    row=self.mobile(t,st)
                    row.pop('ref',None)
                    row['key']=k
                    entries.append(row)
                proj=next((p for p in st['projects'] if p['id']==st.get('selected')),None)
                progress=[dict(code=point_code(i),name=p['name'],scope=p.get('scope',''),status=status(p),time=p.get('time',''),receipt=p.get('receipt',''),xy=p.get('xy',[])) for i,p in enumerate(proj['points'])] if proj else []
                if proj and (proj.get('studio') or proj['id']=='saig28-site') and 'venue' in st:
                    from accept28 import auto,revision
                    entries=[dict(**auto(st),key=self.access,revision=revision(st))]
                    for r,p in zip(progress,proj['points']):
                        r['actual']=p.get('actual',{})
                        r['target']=p['target']
                        if p.get('actual'):r['scope']=p['match']['reason']
            return h.out({'tasks':entries,'progress':progress,'project':proj['title'] if proj else ''})
        if path=='/install/'+self.install+'.apk' and not post:
            return h.out((s.root/'deliverables/order-28/app/Hive28.apk').read_bytes(),'application/vnd.android.package-archive')
        if local and path=='/tasks':return h.out(Path(__file__).with_name('tasks.html').read_text(encoding='utf8').replace('href="/28"','href="/28#k='+s.key+'"'))
        if local and path=='/events':return self.stream(h)
        try:
            if local and path=='/board':
                if not post and h.headers.get('X-Hive')=='phone-status':
                    return h.out(dict(age=int(time.monotonic()-self.last_phone) if self.last_phone else -1,version=self.phone_version))
                if post:
                    size=int(h.headers.get('Content-Length','0'))
                    if not 0<size<=4096 or h.headers.get('X-Hive')!='board':raise ValueError()
                    cmd=json.loads(h.rfile.read(size))
                    if cmd.get('action') in ('confirm','assign28'):
                        import accept28
                        return accept28.change(self,h,cmd)
                with s.lock:
                    st=s.read()
                    if post:self.update(st,cmd)
                    obj=self.overview(st)
                return h.out(obj)
            if local and path=='/qr' and post:
                size=int(h.headers.get('Content-Length','0'))
                if not 0<size<300:raise ValueError()
                link=h.rfile.read(size).decode()
                if not link.startswith(self.host+'/'):raise ValueError()
                return h.out(base64.b64decode(s.qr(link)),'image/png')
            if path=='/task':
                k=h.headers.get('X-Ticket','')
                with s.lock:t=self.tickets['live'].get(k)
                if (k and secrets.compare_digest(k.encode(),self.access.encode())) or (local and h.headers.get('X-Hive')=='auto') or (post and t and t['project']=='saig28-site' and 'venue' in s.read()):
                    import accept28
                    return accept28.handle(self,h,local,post,k)
                if not t:return h.out({'error':'任务已更新，请查看任务列表'},status=403)
                if post:
                    n=int(h.headers.get('Content-Length','0'))
                    if not 0<n<=8*1024*1024:raise ValueError()
                    h.connection.settimeout(18)
                    raw=h.rfile.read(n);im=image_bytes(raw)
                    buff=io.BytesIO();im.save(buff,format='JPEG',quality=87)
                    photo='data:image/jpeg;base64,'+base64.b64encode(buff.getvalue()).decode()
                    request=h.headers.get('X-Upload','')
                    if not re.fullmatch(r'[A-Za-z0-9-]{12,64}',request):raise ValueError()
                with s.lock:
                    if k not in self.tickets['live']:raise ValueError()
                    st=s.read();proj,p=self.resolve(t,st)
                    if post and p.get('lastUpload')!=request:
                        verdict=check(im,proj['points'],t['index'])
                        p.update(photo=photo,time=stamp(),match=verdict,manual='',review='',ticketId=t['id'],receipt='HN-'+secrets.token_hex(4).upper(),lastUpload=request)
                        self.persist(st);self.notify()
                    result=self.mobile(t,st)
                    if h.headers.get('X-Brief')=='1':result.pop('ref',None)
                return h.out(result)
        except OSError as error:
            if isinstance(error,ConnectionError):return
            return h.out({'error':'照片不可读或存储失败，请重新选择'},status=400)
        except Exception:return h.out({'error':'提交失败，请检查点位、图片大小或项目状态'},status=400)
        return h.out('Forbidden',status=403)

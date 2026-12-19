"""Automatic site intake. Geometry is used for localization only."""
import io,re,secrets,base64,threading
from dispatch28 import image_bytes,stamp,point_code,status
from PIL import Image
ID='saig28-site'
def site(st):
 return next(p for p in st['projects'] if p['id']==st['selected'] and (p['id']==ID or p.get('studio')))
def revision(st):
 return str(st['selected'])+'@'+str(site(st).get('revision',st['version26']))
import count28
gate=threading.Lock()
def auto(st):
 return dict(id='AUTO',point='上传后自动定位',project=site(st)['title'],note='大致拍到物料和一处地标即可打卡。',tip='带上窗框、海报或大屏更易定位。拍不全可先提交，数量待核。',receipt='',time='',reason='',status='拍照或相册上传')
def finish(t,st,entry,e,force=False):
 p=site(st)['points'][e['index']]
 if entry.get('version')!=revision(st):raise ValueError('方案有变化')
 match=count28.evaluate(p,e)
 old={k:p[k] for k in ('time','receipt','actual','manual','match') if k in p}
 if old.get('receipt'):p.setdefault('history',[]).append(old)
 p.update(entry,actual=e['actual'],boxes=e['boxes'],features=e['features'],manual='',match=match,review='',ticketId='AUTO')
 return {**auto(st),'point':point_code(e['index'])+' '+p['name'],'receipt':p['receipt'],'time':p['time'],'status':status(p),'reason':point_code(e['index'])+' '+p['name']+' · '+match['reason']}
def handle(t,h,local,post,k):
 s=t.s
 if not post:
  with s.lock:r=auto(s.read())
  return h.out(r)
 n=int(h.headers.get('Content-Length',0));uid=h.headers.get('X-Upload','')
 if not 0<n<=8*1024*1024 or not re.fullmatch(r'[A-Za-z0-9-]{12,64}',uid):raise ValueError()
 h.connection.settimeout(35)
 im=image_bytes(h.rfile.read(n))
 with gate:
  with s.lock:
   st=s.read()
   if not any(p['id']==st['selected'] and (p.get('studio') or p['id']==ID) for p in st['projects']):return h.out({'error':'当前项目已切换'},status=409)
   if uid in st.get('reads28',{}):return h.out(st['reads28'][uid])
   rev=h.headers.get('X-Venue-Revision','')
   if rev and rev!=revision(st):return h.out({'error':'项目已变化，请核对新项目再上传'},status=409)
  buff=io.BytesIO();im.save(buff,format='JPEG',quality=87)
  entry=dict(project28=st['selected'],photo='data:image/jpeg;base64,'+base64.b64encode(buff.getvalue()).decode(),time=stamp(),receipt='HN-'+secrets.token_hex(4).upper(),lastUpload=uid,version=revision(st))
  e=count28.inspect(im,site(st)['points'])
  with s.lock:
   st=s.read()
   if entry['version']!=revision(st):return h.out({'error':'方案已变更，请重试'},status=409)
   if e['index'] is None:
    q=st.setdefault('unplaced',[])
    if len(q)>=16:return h.out({'error':'待定位列表已满，请先处理'},status=409)
    q.append(entry)
    out={**auto(st),'receipt':entry['receipt'],'time':entry['time'],'status':'待定位','reason':e['reason']}
   else:out=finish(t,st,entry,e)
   cache=st.setdefault('reads28',{});cache[uid]=out
   if len(cache)>150:cache.pop(next(iter(cache)))
   t.persist(st);t.notify()
 return h.out(out)
def change(t,h,cmd):
 s=t.s
 with gate:
  with s.lock:
   st=s.read()
   if cmd['rev']!=st['rev']:raise ValueError()
   i=cmd['index']
   if type(i)!=int or not 0<=i<len(site(st)['points']) or cmd.get('project',st['selected'])!=st['selected']:raise ValueError()
   pts=site(st)['points'];p=pts[i]
   if cmd['action']=='confirm':
    a=cmd['actual']
    if not p.get('photo') or set(a)!=set(p['target']) or any(type(n)!=int or not 0<=n<=500 for n in a.values()):raise ValueError()
    good=a==p['target']
    p.update(actual=a,review=stamp(),manual='通过' if good else '退回',match=dict(bad=not good,reason='人工核数 · '+count28.result(p['target'],a)))
    t.persist(st);t.notify();return h.out(t.overview(st))
   row=next(v for v in st.get('unplaced',[]) if v['receipt']==cmd['receipt'] and v.get('project28',ID)==st['selected'])
  im=image_bytes(base64.b64decode(row['photo'].split(',')[1]))
  e=count28.inspect(im,pts,i)
  with s.lock:
   st=s.read()
   if st['rev']!=cmd['rev']:raise ValueError()
   st['unplaced'].remove(row);row['version']=revision(st)
   finish(t,st,row,e)
   t.persist(st);t.notify()
   return h.out(t.overview(st))

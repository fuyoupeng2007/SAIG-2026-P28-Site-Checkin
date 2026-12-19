import sys,base64,threading,os,time,math,json
from pathlib import Path
root=Path(__file__).resolve().parents[2]
folder=root/'.cache/count28'
sys.path.insert(0,str(folder/'libs'))
import cv2 as cv, numpy as np, onnxruntime as ort
cv.setNumThreads(2)
names={'T':'桌子','C':'椅子','W':'柱套','B':'海报展板','S':'大屏'}
lock=threading.Lock()
engine=None
def session():
 global engine
 if engine is None:
  opts=ort.SessionOptions();opts.intra_op_num_threads=6;opts.enable_cpu_mem_arena=False
  engine=ort.InferenceSession(str(folder/os.getenv('HIVE_MODEL','small.onnx')),sess_options=opts,providers=['CPUExecutionProvider'])
 return engine
def detect(im,kind=None):
 tags=[dict(T='table',C='chair',B='poster',W='black pillar',S='large screen',P='pillar',D='door',F='window')[kind]] if kind else ['table']
 vocab=(folder/'vocab.txt').read_text(encoding='utf8').splitlines()
 ids=[101];keys=[]
 for tag in tags:
  keys.append(len(ids)+len(tag.split())-1)
  ids.extend(vocab.index(t) for t in tag.split());ids.append(1012)
 ids=np.array([ids+[102]],np.int64)
 a=cv.resize(im,(800,800),interpolation=cv.INTER_LINEAR)[:,:,::-1].astype('float32')/255
 a=(a-np.array([.485,.456,.406],np.float32))/np.array([.229,.224,.225],np.float32)
 with lock:
  logits,boxes=session().run(None,dict(pixel_values=np.ascontiguousarray(a.transpose(2,0,1)[None]),input_ids=ids,token_type_ids=np.zeros_like(ids),attention_mask=np.ones_like(ids),pixel_mask=np.ones((1,800,800),np.int64)))
 prob=1/(1+np.exp(-np.clip(logits[0][:,keys],-40,40)))
 if __name__=='__main__':print(np.round(logits[0].max(axis=0)[:ids.size],2),ids)
 found=[]
 for i in np.argsort(-prob.max(axis=1)):
  j=int(np.argmax(prob[i]));v=float(prob[i,j])
  if v<.14:break
  x,y,w,h=map(float,boxes[0,i]);k=kind or 'T'
  if v<dict(T=.26,C=.23,B=.24,W=.20,S=.24,P=.23,D=.28,F=.28)[k]:continue
  if k=='P' and (h<.2 or h<w*1.3 or y-h/2>.52):continue
  if k=='D' and (h<.15 or h<w*.8):continue
  if k=='F' and w*h<.012:continue
  if k=='W' and (h<.24 or h<1.25*w or y-h/2>.51):continue
  if k=='B' and (h<.1 or h> .82 or w>.32 or w/h>1.35):continue
  if k=='S' and (w*h<.105 or y-h/2>.45):continue
  if min(w,h)<.022 or w*h>.86:continue
  l=max(0,x-w/2);t=max(0,y-h/2);r=min(1,x+w/2);b=min(1,y+h/2)
  if any(max(0,min(r,R)-max(l,L))*max(0,min(b,B)-max(t,T))>.63*min((r-l)*(b-t),(R-L)*(B-T)) and k==q for q,_,L,T,R,B in found):continue
  found.append([k,round(v,3),round(l,3),round(t,3),round(r,3),round(b,3)])
 return found
def decode(b):return cv.imdecode(np.frombuffer(b,np.uint8),cv.IMREAD_COLOR)
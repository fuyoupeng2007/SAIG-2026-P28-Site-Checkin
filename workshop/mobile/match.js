function features(im){
 const c=canvas(16,16),g=c.getContext('2d')
 g.imageSmoothingQuality='high';g.drawImage(im,0,0,16,16)
 const a=g.getImageData(0,0,16,16).data,hist=new Float32Array(64),lum=[]
 for(let i=0;i<1024;i+=4){
  hist[(a[i]>>6)*16+(a[i+1]>>6)*4+(a[i+2]>>6)]+=1/256
  lum.push((a[i]+a[i+1]*2+a[i+2])/4)
 }
 return {a,hist,lum}
}
function comparePhoto(one,two){
 let err=0,changed=0,edges=0,dist=0
 for(let i=0;i<256;i++){
  let d=0
  for(let k=4*i;k<4*i+3;k++)d+=Math.abs(one.a[k]-two.a[k])/3
  err+=d/256;if(d>58)changed++
  if(i%16)edges+=Math.abs(one.lum[i]-one.lum[i-1]-two.lum[i]+two.lum[i-1])/240
 }
 for(let i=0;i<64;i++)dist+=Math.abs(one.hist[i]-two.hist[i])/2
 return {diff:Math.round(err*.68+edges*.32+dist*22),changed}
}
function tokens(str){
 const txt=(str||'').replace(/布置示意|效果图|示意|[\s·/]/g,'').toUpperCase()
 return new Set((txt.match(/[\u4e00-\u9fa5]|[A-Z0-9]+/g)||[]).filter(x=>x.length>1||/[\u4e00-\u9fa5]/.test(x)))
}
async function rankPhoto(src){
 const im=await bitmap(src),a=features(im),points=active().points,rank=[]
 for(const [i,o] of points.entries()){
  if(!o.ref){rank.push({i,score:200});continue}
  const r=comparePhoto(a,features(await bitmap(o.ref)))
  rank.push({i,...r,score:r.diff})
 }
 if(!rank.some(r=>r.diff<=2)){
  const text=tokens(await recognize(im))
  for(const r of rank){
   const p=points[r.i],tt=tokens(p.name+' '+(p.text||'')+' '+code(r.i))
   const hits=[...tt].filter(t=>text.has(t))
   if(hits.length>=2||hits.includes(code(r.i))){r.score-=20;r.words=hits.join('')}
  }
 }
 return rank.sort((a,b)=>a.score-b.score)
}
function decide(r,rank){
 if(r.diff===undefined)return null
 const wrong=rank[0].i!==r.i&&rank[0].score+7<r.score
 const bad=wrong||r.diff>34||r.changed>92
 const note=wrong?'更接近 '+code(rank[0].i):bad?'与参考图差异明显':'画面接近参考图'
 return {bad,reason:note+' · 差异 '+r.diff+(r.words?' · 匹配文字 '+r.words:'')}
}
function ask(src,rank,reason){
 const p=active()
 $('live').src=src;$('reason').textContent=reason
 $('candidates').innerHTML=rank.map(r=>'<option value="'+r.i+'">'+code(r.i)+' '+esc(p.points[r.i].name)+(r.diff===undefined?' · 无参考':' · 差异 '+r.diff)+'</option>').join('')
 const update=()=>{$('target').src=p.points[+$('candidates').value].ref||src;$('target').hidden=!p.points[+$('candidates').value].ref}
 $('candidates').disabled=$('confirm').disabled=$('cancel').disabled=false
 $('candidates').onchange=update;update()
 return new Promise(done=>{
  const d=$('pick')
  $('cancel').onclick=()=>d.close('skip');$('confirm').onclick=()=>d.close('ok')
  d.returnValue='skip';d.onclose=()=>done(d.returnValue==='ok'?+$('candidates').value:-1)
  d.showModal()
 })
}
function handle(input,index=-1,role='auto'){
 const files=[...input.files];input.value=''
 task(async()=>{
  let n=0
  for(const f of files){
   tell('正在比对 '+(n+1)+' / '+files.length)
   const src=await prepare(f)
   if(role==='ref'){
    const text=await recognize(await bitmap(src))
    await commit((s,p)=>{const o=p.points[index];Object.assign(o,{ref:src,text,manual:'',review:'',match:null})})
    const o=active().points[index]
    if(o.photo){const rank=await rankPhoto(o.photo);await commit((s,p)=>p.points[index].match=decide(rank.find(r=>r.i===index),rank))}
    tell('已更新参考图');return
   }
   const rank=await rankPhoto(src),first=rank[0]
   let i=index
   if(i<0){
    const unclear=first.diff===undefined||first.diff>29||first.changed>78||(rank.length>1&&rank[1].score-first.score<8)
    if(unclear||active().points[first.i].photo){
     i=await ask(src,rank,unclear?'画面差异较大或存在相近点位，请核对后登记。':'此点位已打卡，请确认是否更新现场照片。')
    }else i=first.i
   }
   if(i<0)continue
   const match=decide(rank.find(r=>r.i===i),rank)
   filter=0
   await commit((s,p)=>Object.assign(p.points[i],{photo:src,time:stamp(),match,manual:'',review:'',ticketId:'',receipt:'',lastUpload:''}))
   n++
   tell(code(i)+' '+active().points[i].name+' · '+labels[status(active().points[i])])
  }
  if(files.length>1)tell('已登记 '+n+' / '+files.length+' 张')
 })
}
$('cam').onchange=e=>handle(e.target);$('album').onchange=e=>handle(e.target)
setInterval(async()=>{
 if(!online||busy||document.hidden||$('setup').open||document.querySelector('#list details[open]'))return
 try{
  const oldRev=rev
  const next=await api()
  if(online&&!busy&&next.rev!==oldRev&&rev===oldRev){data=next;rev=data.rev;draw()}
  if(online)$('net').textContent='● 电脑同步'
 }catch{$('net').textContent='同步中断'}
},12000)
task(startup)
// drawlib Web Canvas adapter runtime (P4 second real adapter).
// Consumes only the neutral drawlib model + L2 command contract (schema §6).
// No aster/.t concepts. Works in browsers (Canvas2D/DOM/IME) and Node
// (pure evaluate/behavior functions, used by the conformance suite).
export const ADAPTER_ID = "web-canvas/1";
export const SUPPORTED_SCHEMAS = ["drawlib/1","drawlib/1.1","drawlib/1.2","drawlib/1.3"];
export const CAPABILITIES = ["pathFill","pathStroke","textDraw","imageDraw","hitShape",
 "animationKeyframe","semantics","backdropBlur","imeComposition","gradientFill","shadow",
 "pathClip","scrollVirtualization","focusOrder","reducedMotionSignal","windowInsets",
 "nestedInstance","variantAxis","iconDraw","semanticBridge","layoutContainer","scroll",
 "focusTraversal","selection","valueDrag","pathScrub","gesture","overlay","stateMachine",
 "progressBinding","textEdit","clipboard","rootInsets","keyboardAvoidance","brushStamp",
 "radialGradient","strokeStyle"];
export const PRIMITIVES = ["tap","press","focus","layout","scroll","select","valueDrag",
 "gesture","overlay","rootContainer","textEdit"];
const STATE_ORDER=["normal","hover","focused","pressed","selected","expanded","disabled"];
const NO_BLEND=new Set(["shadowPath","backdropBlur","selectionRect","compositionUnderline","caretRect"]);
const BRUSH_SPEC={spacing:.25,scatter:0,angleFollow:1,baseAngle:0,angleJitter:0,sizeJitter:0,
 taperStart:0,taperEnd:0,speedWidth:0,pressureWidth:0,opacity:1,flow:1,grain:0,softness:0,glow:0,stampCount:1};
const BRUSH_ORDER=Object.keys(BRUSH_SPEC);
export class DrawlibError extends Error{constructor(code,msg){super(code+": "+msg);this.code=code;}}
const clone=o=>(o===undefined||o===null||typeof o==="string"||
 typeof o==="boolean"||(typeof o==="number"&&Number.isFinite(o)&&
 !Object.is(o,-0)))?o:JSON.parse(JSON.stringify(o));
const isNum=v=>typeof v==="number"&&Number.isFinite(v);
const clamp=(v,lo,hi)=>Math.min(hi,Math.max(lo,v));
const r6=v=>Math.round(v*1e6)/1e6;
const roundHalfEven=v=>{const f=Math.floor(v),d=v-f;
 return d>.5?f+1:d<.5?f:(f%2===0?f:f+1);};
const behaviors=c=>(c.behaviors||[]).filter(b=>b&&b.primitive);
const prim=b=>b.primitive==="input"?"textEdit":b.primitive;
const bid=b=>b.id||b.primitive;
const defaults=c=>Object.fromEntries((c.properties||[]).map(p=>[p.id,clone(p.default)]));
function snap(v,p){const lo=p.min??0,hi=p.max??1;v=clamp(v,lo,hi);
 if(isNum(p.step)&&p.step>0)v=clamp(lo+Math.round((v-lo)/p.step)*p.step,lo,hi);return r6(v);}

// ---------- geometry (schema §6: flatten + 64pt arc-length resample) ----------
function cubic(p0,c1,c2,p1,t){const u=1-t;return[u**3*p0[0]+3*u*u*t*c1[0]+3*u*t*t*c2[0]+t**3*p1[0],
 u**3*p0[1]+3*u*u*t*c1[1]+3*u*t*t*c2[1]+t**3*p1[1]];}
// Geometry cache keyed by shape content: overridden layers are
// cloned per evaluate round, so object identity would miss; the
// JSON content key hits across rounds and changes when a shape is
// edited. Bounded (cleared wholesale at the cap). Copies are
// returned so callers cannot pollute the cache.
const _geomCache=new Map();
function _geomCached(key,build){let hit=_geomCache.get(key);
 if(hit===undefined){if(_geomCache.size>=4096)_geomCache.clear();
  hit=build();_geomCache.set(key,hit);}
 return hit;}
export function flattenShape(shape){
 return _geomCached("f"+JSON.stringify(shape),
  ()=>_flattenShape(shape)).slice();}
function _flattenShape(shape){
 if(shape.type==="ellipse"){const[x,y,w,h]=shape.rect;return Array.from({length:288},(_,i)=>
  [x+w/2+w/2*Math.cos(2*Math.PI*i/288),y+h/2+h/2*Math.sin(2*Math.PI*i/288)]);}
 if(shape.type==="roundRect"){const[x,y,w,h]=shape.rect,r=Math.min(shape.radius||0,w/2,h/2),pts=[];
  for(const[cx,cy,s]of[[x+w-r,y+r,-90],[x+w-r,y+h-r,0],[x+r,y+h-r,90],[x+r,y+r,180]])
   for(let i=0;i<49;i++){const a=(s+90*i/48)*Math.PI/180;pts.push([cx+r*Math.cos(a),cy+r*Math.sin(a)]);}
  return pts;}
 const A=shape.anchors,H=shape.handles||A.map(()=>null),closed=shape.closed!==false;
 const n=closed?A.length:A.length-1,pts=[];
 for(let i=0;i<n;i++){const p0=A[i],p1=A[(i+1)%A.length],h0=H[i],h1=H[(i+1)%A.length];
  const c1=h0?h0[1]:p0,c2=h1?h1[0]:p1,steps=(h0||h1)?64:1;
  for(let s=0;s<steps;s++)pts.push(cubic(p0,c1,c2,p1,s/steps));}
 if(!closed)pts.push(A[A.length-1]);return pts;}
export function resampleClosed(points,n=64){if(!points.length)return[];
 const segs=[];let total=0;
 for(let i=0;i<points.length;i++){const a=points[i],b=points[(i+1)%points.length];
  const d=Math.hypot(b[0]-a[0],b[1]-a[1]);segs.push([a,b,d]);total+=d;}
 if(!total)return Array.from({length:n},()=>points[0]);
 const out=[];let idx=0,acc=0;
 for(let k=0;k<n;k++){const target=total*k/n;
  while(idx<segs.length-1&&acc+segs[idx][2]<target){acc+=segs[idx][2];idx++;}
  const[a,b,d]=segs[idx],t=d?(target-acc)/d:0;
  out.push([a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t]);}
 return out;}
function ease(motion,p){if(!motion)return p;
 if(motion.type==="bezier"){const[x1,y1,x2,y2]=motion.points;if(p<=0)return 0;if(p>=1)return 1;
  let t=p;for(let i=0;i<32;i++){const u=1-t,bx=3*u*u*t*x1+3*u*t*t*x2+t**3;
   const dx=3*u*u*x1+6*u*t*(x2-x1)+3*t*t*(1-x2);if(Math.abs(bx-p)<1e-9||!dx)break;
   t=clamp(t-(bx-p)/dx,0,1);}const u=1-t;return 3*u*u*t*y1+3*u*t*t*y2+t**3;}
 if(motion.type==="spring"){if(p<=0)return 0;if(p>=1)return 1;
  const om=Math.sqrt(Math.max(motion.stiffness,1e-9)),z=motion.damping;
  const t=z<1?p*4/(om*Math.max(z,.05)):p*4/om;
  if(z<1){const wd=om*Math.sqrt(1-z*z);
   return 1-Math.exp(-z*om*t)*(Math.cos(wd*t)+z*om/wd*Math.sin(wd*t));}
  return 1-Math.exp(-om*t)*(1+om*t);}
 throw new DrawlibError("bad-motion","未知动效 type："+motion.type);}
function layerBBox(l){if(l.kind==="path"&&l.shape){
  return _geomCached("b"+JSON.stringify(l.shape),()=>{
   const pts=_flattenShape(l.shape);
   let x0=pts[0][0],x1=x0,y0=pts[0][1],y1=y0;
   for(const[px,py]of pts){if(px<x0)x0=px;if(px>x1)x1=px;if(py<y0)y0=py;if(py>y1)y1=py;}
   return[x0,y0,x1-x0,y1-y0];}).slice();}
 return Array.isArray(l.rect)?[...l.rect]:null;}

// ---------- color / overrides ----------
function resolveColor(paint,lib,theme,layerId,opacity,over){
 if(paint.backdrop)return resolveColor(paint.backdrop,lib,theme,layerId,
  opacity*(paint.backdrop.opacity??.45),over);
 let raw=paint.color;
 if(raw===undefined){const name=paint.token;
  raw=over&&name in over?over[name]:((lib.tokens||{})[theme]||{})[name];
  if(raw===undefined)throw new DrawlibError("missing-token",
   `令牌缺失：${name}（主题族 ${theme}，图层 ${layerId}）`);}
 let hex=raw.slice(1).toUpperCase();if(hex.length===6)hex+="FF";
 const a=roundHalfEven(parseInt(hex.slice(6,8),16)*opacity);
 return "#"+hex.slice(0,6)+a.toString(16).toUpperCase().padStart(2,"0");}
const scaleAlpha=(c,f)=>f===1?c:c.slice(0,7)+
 roundHalfEven(parseInt(c.slice(7,9),16)*f).toString(16).toUpperCase().padStart(2,"0");
function tokenIf(lib,theme,name,id,op,over){
 if((over&&name in over)||name in ((lib.tokens||{})[theme]||{}))
  return resolveColor({token:name},lib,theme,id,op,over);return null;}
function stateList(comp,state){
 const states=Array.isArray(state)?state:[state||"normal"];
 const declared=comp.states||["normal"];
 const custom=new Set();const sm=comp.stateMachine;
 if(sm){if(sm.initial)custom.add(sm.initial);
  for(const t of sm.transitions||[]){custom.add(t.from);custom.add(t.to);}}
 for(const s of states){if(!STATE_ORDER.includes(s)&&!custom.has(s))
   throw new DrawlibError("unknown-state",`未知状态：${s}（组件 ${comp.id}）`);
  if(STATE_ORDER.includes(s)&&!declared.includes(s))
   throw new DrawlibError("unknown-state",`组件 ${comp.id} 无状态 ${s}`);}
 const key=s=>STATE_ORDER.includes(s)?[STATE_ORDER.indexOf(s),""]:
  [STATE_ORDER.indexOf("disabled")-.5,s];
 return[...new Set(states)].sort((a,b)=>{const ka=key(a),kb=key(b);
  return ka[0]-kb[0]||String(ka[1]).localeCompare(String(kb[1]));});}
function applyOverride(layer,spec){for(const[k,v]of Object.entries(spec||{})){
 if((k==="fill"||k==="stroke")&&v&&typeof v==="object"&&
   ["token","color","gradient","backdrop"].some(x=>x in v)){
  const merged=clone(v);
  if(k==="stroke"&&layer[k])for(const keep of["width","dash","cap","join","align"])
   if(!(keep in merged)&&keep in layer[k])merged[keep]=clone(layer[k][keep]);
  layer[k]=merged;}
 else if(v&&typeof v==="object"&&!Array.isArray(v)&&layer[k]&&typeof layer[k]==="object")
  layer[k]={...layer[k],...clone(v)};
 else layer[k]=clone(v);}return layer;}
function mergedLayers(comp,state,variants,extra){
 const axes=comp.variantAxes||[],chosen={};
 for(const a of axes)chosen[a.id]=a.default;
 for(const[id,val]of Object.entries(variants||{})){
  const axis=axes.find(a=>a.id===id);
  if(!axis)throw new DrawlibError("unknown-variant-axis",`组件 ${comp.id} 无变体轴 ${id}`);
  if(!(axis.values||[]).includes(val))
   throw new DrawlibError("unknown-variant-value",`变体轴 ${id} 无取值 ${val}`);
  chosen[id]=val;}
 // copy-on-write: layers without an override hit are shared with
 // the model (evaluate/hit only read layers; applyOverride is the
 // sole writer and runs on a fresh clone). Avoids a JSON deep clone
 // of every layer on every evaluate/hit round.
 const layers=[...(comp.layers||[])];
 const index=new Map(layers.map((l,i)=>[l.id,i])),copied=new Set();
 const apply=m=>{for(const[lid,spec]of Object.entries(m||{})){
   const i=index.get(lid);if(i===undefined)continue;
   if(!copied.has(i)){layers[i]={...layers[i]};copied.add(i);}
   applyOverride(layers[i],spec);}};
 for(const a of axes)apply(((comp.variantOverrides||{})[a.id]||{})[chosen[a.id]]);
 for(const name of stateList(comp,state))apply((comp.stateOverrides||{})[name]);
 apply(extra);
 return layers;}
function animFrame(comp,lib,animId,progress,reduced){
 if(progress===null||progress===undefined)return null;
 const anim=(comp.animations||[]).find(a=>animId==null||a.id===animId);
 if(!anim)throw new DrawlibError("unknown-animation",`组件 ${comp.id} 无动画 ${animId}`);
 if(reduced&&anim.reducedMotion==="final")progress=1;
 let motion=null;
 if(anim.motion){motion=(lib.motions||{})[anim.motion];
  if(!motion)throw new DrawlibError("unknown-motion","未知动效："+anim.motion);}
 const p=ease(motion,clamp(progress,0,1));
 const frames=[...anim.keyframes].sort((a,b)=>a.at-b.at);
 if(p<=frames[0].at)return[p,frames[0],frames[0],0];
 if(p>=frames[frames.length-1].at)return[p,frames.at(-1),frames.at(-1),0];
 for(let i=0;i<frames.length-1;i++){const a=frames[i],b=frames[i+1];
  if(a.at<=p&&p<=b.at)return[p,a,b,b.at===a.at?0:(p-a.at)/(b.at-a.at)];}
 return[p,frames.at(-1),frames.at(-1),0];}
function restPoints(shape){
 return _geomCached("r"+JSON.stringify(shape),
  ()=>resampleClosed(_flattenShape(shape)));}
function layerPoints(layer,frame){const rest=restPoints(layer.shape);
 if(!frame)return rest;const[,fa,fb,t]=frame;
 const side=f=>{const s=(f.layers||{})[layer.id]||{};
  return s.seed?rest.map(()=>s.seed):rest;};
 const pa=side(fa),pb=side(fb);
 return pa.map((a,i)=>[a[0]+(pb[i][0]-a[0])*t,a[1]+(pb[i][1]-a[1])*t]);}
function layerOpacity(layer,frame){const base=layer.opacity??1;if(!frame)return base;
 const[,fa,fb,t]=frame;
 const side=f=>{const s=(f.layers||{})[layer.id]||{};
  if("opacity"in s)return s.opacity;if(s.born==="fade")return 0;return base;};
 return side(fa)+(side(fb)-side(fa))*t;}
function axisMapper(cons,design,actual,axis){
 if(!cons){const s=actual/design;return v=>v*s;}
 const stretch=cons[axis==="x"?"stretchX":"stretchY"],delta=actual-design;
 if(stretch){const[a,b]=stretch,inner=b!==a?(b-a+delta)/(b-a):1;
  return v=>v<=a?v:v>=b?v+delta:a+(v-a)*inner;}
 const anchor=cons.anchor||{};
 const near=!!anchor[axis==="x"?"left":"top"],far=!!anchor[axis==="x"?"right":"bottom"];
 if(near&&far){const s=actual/design;return v=>v*s;}
 if(near)return v=>v;if(far)return v=>v+delta;return v=>v+delta/2;}
class Transform{constructor(layer,design,actual,placement,shift,bbox){
  this.sx=actual[0]/design[0];this.sy=actual[1]/design[1];this.shift=shift||[0,0];
  if(placement&&bbox){const[bx,by,bw,bh]=bbox,[px,py,pw,ph]=placement;
   this.mx=bw?v=>px+(v-bx)*pw/bw:()=>px+pw/2;
   this.my=bh?v=>py+(v-by)*ph/bh:()=>py+ph/2;}
  else{const cons=layer&&layer.constraints;
   this.mx=axisMapper(cons,design[0],actual[0],"x");
   this.my=axisMapper(cons,design[1],actual[1],"y");}}
 point(x,y){return[this.mx(x)+this.shift[0],this.my(y)+this.shift[1]];}
 points(pts){return pts.map(([x,y])=>[r6(this.mx(x)+this.shift[0]),r6(this.my(y)+this.shift[1])]);}
 rect(r){const x1=this.mx(r[0]),x2=this.mx(r[0]+r[2]),y1=this.my(r[1]),y2=this.my(r[1]+r[3]);
  return[r6(x1+this.shift[0]),r6(y1+this.shift[1]),r6(x2-x1),r6(y2-y1)];}
 rectPoly(r){const[x,y,w,h]=this.rect(r);
  return[[x,y],[r6(x+w),y],[r6(x+w),r6(y+h)],[x,r6(y+h)]];}}
function bboxScale(design,mapped,fb){const span=(pts,i)=>{
   let lo=pts[0][i],hi=lo;for(const p of pts){if(p[i]<lo)lo=p[i];if(p[i]>hi)hi=p[i];}
   return hi-lo;};
 return[0,1].map(i=>{const d=span(design,i);return d?span(mapped,i)/d:fb[i];});}
function gradientCmd(op,points,paint,lib,theme,id,opacity,over){
 const g=paint.gradient;
 const stops=g.stops.map(s=>({at:s.at,color:resolveColor(s,lib,theme,id,opacity,over)}));
 if((g.type||"linear")==="radial"){
  let x0=points[0][0],x1=x0,y0=points[0][1],y1=y0;
  for(const[px,py]of points){if(px<x0)x0=px;if(px>x1)x1=px;if(py<y0)y0=py;if(py>y1)y1=py;}
  const rel=g.center||[.5,.5];
  return{op,points,type:"radial",
   center:[r6(x0+rel[0]*(x1-x0)),r6(y0+rel[1]*(y1-y0))],
   radius:r6((g.radius??.5)*Math.max(x1-x0,y1-y0)),stops};}
 return{op,points,angle:g.angle||0,stops};}
function strokeStyle(cmd,stroke,scale){
 if(stroke.dash)cmd.dash={on:r6(stroke.dash.on*scale),off:r6(stroke.dash.off*scale),
  offset:r6((stroke.dash.offset||0)*scale)};
 if((stroke.cap||"butt")!=="butt")cmd.cap=stroke.cap;
 if((stroke.join||"miter")!=="miter")cmd.join=stroke.join;
 if((stroke.align||"center")!=="center")cmd.align=stroke.align;return cmd;}
function shadowCmd(points,shadow,lib,theme,id,opacity,over,sx,sy){
 return{op:"shadowPath",points,dx:r6((shadow.dx||0)*sx),dy:r6((shadow.dy||0)*sy),
  blur:r6((shadow.blur||0)*(sx+sy)/2),
  color:resolveColor(shadow,lib,theme,id,opacity*(shadow.opacity??1),over)};}
function applyBlend(cmds,blend,start=0){if(!blend||blend==="normal")return;
 for(let i=start;i<cmds.length;i++)if(!NO_BLEND.has(cmds[i].op)&&!("blend"in cmds[i]))
  cmds[i].blend=blend;}

// ---------- behavior state (pure) ----------
export function textParams(b){const p=(b&&b.params)||{},ml=!!p.multiline;
 return{multiline:ml,placeholder:p.placeholder||"",maxLength:p.maxLength??null,
  inputType:p.inputType||"text",action:p.action||(ml?"none":"done"),
  readOnly:!!p.readOnly,textLayer:p.textLayer||null,
  initialText:p.initialText??null,validate:p.validate||{},
  submitEvent:p.submitEvent||null};}
const cps=s=>[...String(s??"")];
function textValidate(params,text){const spec=params.validate||{},len=cps(text).length;
 if(spec.required&&!text)return[false,"required"];
 if(!text&&!spec.required)return[true,null];
 if(spec.minLength&&len<spec.minLength)return[false,"minLength"];
 if(params.maxLength&&len>params.maxLength)return[false,"maxLength"];
 if(spec.pattern&&!(new RegExp("^(?:"+spec.pattern+")$","u")).test(text))
  return[false,"pattern"];
 return[true,null];}
function normalizeText(e,params){e.text=String(e.text??"");
 const len=cps(e.text).length;
 e.caret=clamp(Number.isInteger(e.caret)?e.caret:len,0,len);
 e.selStart=clamp(Number.isInteger(e.selStart)?e.selStart:e.caret,0,len);
 e.selEnd=clamp(Number.isInteger(e.selEnd)?e.selEnd:e.caret,0,len);
 if(e.selStart>e.selEnd)[e.selStart,e.selEnd]=[e.selEnd,e.selStart];
 e.composing=e.composing||null;e.undo=e.undo||[];e.redo=e.redo||[];
 const[valid,error]=textValidate(params,e.text);e.valid=valid;e.error=error;return e;}
export function behaviorInitialState(comp){const def=defaults(comp),state={};
 for(const b of behaviors(comp)){const p=b.params||{},prop=b.property;
  if(b.primitive==="scroll")state[bid(b)]={offset:[0,0]};
  else if(b.primitive==="overlay")
   state[bid(b)]={open:!!(p.open??def[prop]??false)};
  else if(b.primitive==="select"){const mode=p.mode||"toggle";
   const initial=prop in def?def[prop]:p.value;let selected;
   if(mode==="toggle")selected=!!initial;
   else if(mode==="multiple")selected=Array.isArray(initial)?[...initial]:
     initial==null?[]:[initial];
   else if("value"in p)selected=(initial===p.value||initial===true)?p.value:null;
   else selected=initial;
   state[bid(b)]={selected:clone(selected),
    value:clone(mode==="single"&&"value"in p?initial:selected)};}
  else if(b.primitive==="valueDrag"){
   let initial=p.value??def[prop]??p.min??0;if(!isNum(initial))initial=p.min??0;
   state[bid(b)]={value:snap(Number(initial),p)};}
  else if(b.primitive==="focus"){const order=p.order||[];
   state[bid(b)]={focused:order[0]??null,index:order.length?0:-1};}
  else if(b.primitive==="gesture")state[bid(b)]={last:null};
  else if(b.primitive==="tap"||b.primitive==="press")state[bid(b)]={pressed:false};
  else if(prim(b)==="textEdit"){const tp=textParams(b);
   let initial=tp.initialText??def[prop]??"";initial=String(initial??"");
   state[bid(b)]=normalizeText({text:initial,caret:cps(initial).length,
    selStart:cps(initial).length,selEnd:cps(initial).length,
    composing:null,undo:[],redo:[]},tp);}
  else state[bid(b)]={};}
 if(comp.stateMachine&&comp.stateMachine.initial)
  state.stateMachine={current:comp.stateMachine.initial};
 return state;}
function mergedBState(comp,given){const state=behaviorInitialState(comp);
 for(const[k,v]of Object.entries(given||{}))
  state[k]=(v&&typeof v==="object"&&state[k]&&typeof state[k]==="object")?
   {...state[k],...clone(v)}:clone(v);
 for(const b of behaviors(comp))if(prim(b)==="textEdit"&&state[bid(b)])
  normalizeText(state[bid(b)],textParams(b));
 return state;}
function behaviorProps(comp,state){const values={};
 for(const b of behaviors(comp)){if(!b.property)continue;
  const e=state[bid(b)]||{};
  if(b.primitive==="select"&&"selected"in e)values[b.property]=clone(e.value??e.selected);
  else if(b.primitive==="valueDrag"&&"value"in e)values[b.property]=e.value;
  else if(b.primitive==="overlay"&&"open"in e)values[b.property]=!!e.open;
  else if(b.primitive==="scroll"&&"offset"in e)values[b.property]=clone(e.offset);
  else if(prim(b)==="textEdit"&&"text"in e)values[b.property]=e.text;}
 return values;}
function naturalRect(comp,lid){const l=(comp.layers||[]).find(x=>x.id===lid);
 if(!l)throw new DrawlibError("unknown-behavior-layer",
  `布局引用未知图层：${lid}（组件 ${comp.id}）`);
 const bb=layerBBox(l);return bb?[...bb]:[0,0,0,0];}
function findBehavior(comp,ref,primitive){
 const list=behaviors(comp);
 if(ref&&typeof ref==="object")return ref;
 if(typeof ref==="string")return list.find(b=>bid(b)===ref)||null;
 return list.find(b=>prim(b)===primitive||b.primitive===primitive)||null;}
export function layoutRects(comp,behavior,size){
 const entry=findBehavior(comp,behavior,"layout");if(!entry)return{};
 const params=entry.params||(entry.direction?entry:{});
 const[dw,dh]=comp.designSize,[aw,ah]=size||[dw,dh],sx=aw/dw,sy=ah/dh;
 const rect=params.rect||[0,0,dw,dh];
 const area=[rect[0]*sx,rect[1]*sy,rect[2]*sx,rect[3]*sy];
 const pad=isNum(params.padding??0)?Array(4).fill(params.padding||0):[...params.padding];
 const[pt,pr,pb,pl]=[pad[0]*sy,pad[1]*sx,pad[2]*sy,pad[3]*sx];
 const ax=area[0]+pl,ay=area[1]+pt;
 const awd=Math.max(0,area[2]-pl-pr),aht=Math.max(0,area[3]-pt-pb);
 const gap=params.gap||0,items=[...(params.items||[])],natural={};
 for(const lid of items){const n=naturalRect(comp,lid);natural[lid]=[n[2]*sx,n[3]*sy];}
 const direction=params.direction||"column",align=params.align||"stretch",
       justify=params.justify||"start",result={};
 const cross=(pos,avail,extent,mode)=>mode==="center"?
  [pos+(avail-extent)/2,extent]:mode==="end"?[pos+avail-extent,extent]:
  mode==="stretch"?[pos,avail]:[pos,extent];
 if(direction==="column"||direction==="row"){const vert=direction==="column";
  const gapMain=gap*(vert?sy:sx);
  const extents=items.map(l=>natural[l][vert?1:0]);
  const total=extents.reduce((a,b)=>a+b,0)+gapMain*Math.max(0,items.length-1);
  const availMain=vert?aht:awd;let start=vert?ay:ax,extra=0;
  if(justify==="center")start+=(availMain-total)/2;
  else if(justify==="end")start+=availMain-total;
  else if(justify==="spaceBetween"&&items.length>1)
   extra=Math.max(0,(availMain-total)/(items.length-1));
  const origin=vert?ay:ax;if(start<origin)start=origin;
  let cursor=start;
  items.forEach((lid,i)=>{const[nw,nh]=natural[lid];
   if(vert){const[x,w]=cross(ax,awd,nw,align);result[lid]=[x,cursor,w,nh];}
   else{const[y,h]=cross(ay,aht,nh,align);result[lid]=[cursor,y,nw,h];}
   cursor+=extents[i]+gapMain+extra;});}
 else if(direction==="stack"){for(const lid of items){
  const nat=naturalRect(comp,lid),[nw,nh]=natural[lid];
  if(align==="stretch"){result[lid]=[ax,ay,awd,aht];continue;}
  const[x,w]=(justify==="start"||justify==="spaceBetween")?
   [nat[0]*sx,nw]:cross(ax,awd,nw,justify);
  const[y,h]=align==="start"?[nat[1]*sy,nh]:cross(ay,aht,nh,align);
  result[lid]=[x,y,w,h];}}
 else if(direction==="grid"){
  const cols=params.columns||(items.length?
   Math.max(1,Math.ceil(Math.sqrt(items.length))):1);
  const rows=items.length?Math.ceil(items.length/cols):0;
  const gx=gap*sx,gy=gap*sy;
  const cw=cols?(awd-gx*(cols-1))/cols:0,ch=rows?(aht-gy*(rows-1))/rows:0;
  items.forEach((lid,i)=>{const col=i%cols,row=Math.floor(i/cols);
   const cx=ax+col*(cw+gx),cy=ay+row*(ch+gy),[nw,nh]=natural[lid];
   const[x,w]=cross(cx,cw,Math.min(nw,cw),align);
   let[y,h]=cross(cy,ch,Math.min(nh,ch),justify==="spaceBetween"?"center":justify);
   if(align==="stretch"){y=cy;h=ch;}
   result[lid]=[x,y,w,h];});}
 else throw new DrawlibError("bad-behavior-params","layout direction 未知："+direction);
 for(const k of Object.keys(result))result[k]=result[k].map(r6);
 return result;}
function scrollClamp(params,offset,comp){const axis=params.axis||"vertical";
 const vp=params.viewport||(comp?[0,0,...comp.designSize]:[0,0,0,0]);
 const content=params.contentSize||[vp[2],vp[3]];
 const mx=Math.max(0,content[0]-vp[2]),my=Math.max(0,content[1]-vp[3]);
 return[r6(axis==="horizontal"||axis==="both"?clamp(Number(offset[0])||0,0,mx):0),
        r6(axis==="vertical"||axis==="both"?clamp(Number(offset[1])||0,0,my):0)];}
export function scrollVisibleRange(comp,behavior,offset){
 const entry=findBehavior(comp,behavior,"scroll");if(!entry)return[0,0];
 const p=entry.params||{},items=p.items||[],count=p.itemCount??items.length;
 if(!p.itemSize||!count)return[0,count];
 const axis=p.axis||"vertical",vp=p.viewport||[0,0,...comp.designSize];
 let off=offset??[0,0];if(isNum(off))off=[off,off];
 off=scrollClamp(p,off,comp);
 const mainOff=axis==="horizontal"?off[0]:off[1];
 const mainView=axis==="horizontal"?vp[2]:vp[3];
 const sizeMain=Array.isArray(p.itemSize)?
  p.itemSize[axis==="horizontal"?0:1]:p.itemSize;
 const ov=p.overscan||0;
 const start=Math.max(0,Math.floor((mainOff-ov)/sizeMain));
 const end=Math.min(count,Math.ceil((mainOff+mainView+ov)/sizeMain));
 return[start,Math.max(start,end)];}
function pathPolyline(comp,lid){const l=(comp.layers||[]).find(x=>x.id===lid);
 if(!l)throw new DrawlibError("unknown-behavior-layer",
  `引用未知路径图层：${lid}（组件 ${comp.id}）`);
 if(!l.shape){const bb=layerBBox(l);if(!bb)
   throw new DrawlibError("unknown-behavior-layer","图层无形状："+lid);
  const[x,y,w,h]=bb;return{points:[[x,y],[x+w,y],[x+w,y+h],[x,y+h]],closed:true};}
 return{points:flattenShape(l.shape),
  closed:l.shape.type!=="path"||l.shape.closed!==false};}
function pointAtArc(points,closed,fraction){const segs=[];let total=0;
 const n=closed?points.length:points.length-1;
 for(let i=0;i<n;i++){const a=points[i],b=points[(i+1)%points.length];
  const d=Math.hypot(b[0]-a[0],b[1]-a[1]);segs.push([a,b,d]);total+=d;}
 if(!total)return points[0];
 const target=clamp(fraction,0,1)*total;let acc=0;
 for(const[a,b,d]of segs){if(acc+d>=target){const t=d?(target-acc)/d:0;
   return[a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t];}acc+=d;}
 return segs.at(-1)[1];}
function arcFraction(points,closed,point){const n=closed?points.length:points.length-1;
 const lengths=[];let total=0;
 for(let i=0;i<n;i++){const a=points[i],b=points[(i+1)%points.length];
  const d=Math.hypot(b[0]-a[0],b[1]-a[1]);lengths.push(d);total+=d;}
 if(!total)return 0;let best=Infinity,bestArc=0,acc=0;
 for(let i=0;i<n;i++){const a=points[i],b=points[(i+1)%points.length];
  const dx=b[0]-a[0],dy=b[1]-a[1],span=dx*dx+dy*dy;
  const t=span?clamp(((point[0]-a[0])*dx+(point[1]-a[1])*dy)/span,0,1):0;
  const dist=Math.hypot(point[0]-(a[0]+dx*t),point[1]-(a[1]+dy*t));
  if(dist<best){best=dist;bestArc=acc+lengths[i]*t;}acc+=lengths[i];}
 return bestArc/total;}
export function valueFromPoint(comp,behavior,point){
 if(point===undefined&&Array.isArray(behavior)){point=behavior;behavior=null;}
 const entry=findBehavior(comp,behavior,"valueDrag");
 if(!entry)throw new DrawlibError("unknown-behavior",`组件 ${comp.id} 无 valueDrag 行为`);
 const p=entry.params||{},lo=p.min??0,hi=p.max??1,axis=p.axis||"horizontal";
 let fraction;
 if(axis==="path"){const{points,closed}=pathPolyline(comp,p.pathLayer);
  fraction=arcFraction(points,closed,point);}
 else{const rect=p.trackLayer?naturalRect(comp,p.trackLayer):[0,0,...comp.designSize];
  fraction=axis==="vertical"?(rect[3]?(point[1]-rect[1])/rect[3]:0):
   (rect[2]?(point[0]-rect[0])/rect[2]:0);}
 return snap(lo+clamp(fraction,0,1)*(hi-lo),p);}
export function focusTraversal(comp,behavior){
 const e=findBehavior(comp,behavior,"focus");
 return e?[...((e.params||{}).order||[])]:[];}

// ---------- brush stamps (schema §4.1 deterministic LCG) ----------
function brushCommands(lib,layer,frame,opacity,tr,theme,over){
 const lb=layer.brush||{};
 let def=lb.definition;
 if(!def){def=(lib.brushes||[]).find(b=>b.id===lb.ref);
  if(!def)throw new DrawlibError("unknown-brush",
   `引用未知画笔：${lb.ref}（图层 ${layer.id}）`);}
 const size=lb.size??16;
 if(!(isNum(size)&&size>0))throw new DrawlibError("bad-brush-size","brush.size 须为正数");
 const params={...BRUSH_SPEC,...(def.params||{}),...(lb.params||{})};
 if(params.taperStart+params.taperEnd>1)
  throw new DrawlibError("bad-brush-taper","taperStart+taperEnd 大于 1");
 const fill=layer.fill||{};
 if(("token"in fill)===("color"in fill))
  throw new DrawlibError("bad-brush-paint","笔画 fill 须恰有 token/color");
 const alphaFactor=opacity*params.opacity*params.flow;
 const color=resolveColor(fill,lib,theme,layer.id,alphaFactor,over);
 const tipShapes=def.tipPath?[def.tipPath]:def.motif.paths;
 const outlines=tipShapes.map(s=>resampleClosed(flattenShape(s),32));
 let pts=flattenShape(layer.shape);const closed=layer.shape.closed!==false;
 if(frame){const[,fa,fb,t]=frame;
  const seedOf=f=>{const s=(f.layers||{})[layer.id]||{};return s.seed||null;};
  const sa=seedOf(fa),sb=seedOf(fb);
  if(sa||sb)pts=pts.map(([x,y])=>{const a=sa||[x,y],b=sb||[x,y];
   return[a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t];});}
 const segCount=closed?pts.length:pts.length-1,segs=[];let total=0;
 for(let i=0;i<Math.max(segCount,0);i++){const a=pts[i],b=pts[(i+1)%pts.length];
  const d=Math.hypot(b[0]-a[0],b[1]-a[1]);segs.push([a,b,d]);total+=d;}
 const step=params.spacing*size;let positions;
 if(!total)positions=[0];
 else{const count=Math.floor(total/step);
  positions=Array.from({length:count+1},(_,i)=>i*step);
  if(total-positions.at(-1)>1e-9)positions.push(total);}
 if(positions.length*Math.trunc(params.stampCount)>10000)
  throw new DrawlibError("brush-stamp-overflow","笔画盖印数超上限 10000");
 let state=lb.seed;
 if(state===undefined||state===null){
  const fmt=v=>{const s=Number(v).toPrecision(6);
   return s.includes(".")?s.replace(/\.?0+$/,""):s;};
  const parts=[String(layer.id),String(def.id),fmt(size),
   ...BRUSH_ORDER.map(k=>fmt(params[k]))];
  state=2166136261;
  for(const byte of new TextEncoder().encode(parts.join("|")))
   state=((state^byte)*16777619)>>>0;
  if(!state)state=0x9E3779B9;}
 else if(!state)state=0x9E3779B9;
 const draw=()=>{state=(1664525*state+1013904223)>>>0;return state/4294967296;};
 const sampleAt=(u,key,fb)=>{const p=(lb.samples||[])
   .filter(s=>s&&key in s&&isNum(s.at)).map(s=>[s.at,s[key]]);
  if(!p.length)return fb;if(u<=p[0][0])return p[0][1];
  if(u>=p.at(-1)[0])return p.at(-1)[1];
  for(let i=0;i<p.length-1;i++){const[a0,v0]=p[i],[a1,v1]=p[i+1];
   if(a0<=u&&u<=a1)return a1===a0?v0:v0+(v1-v0)*(u-a0)/(a1-a0);}
  return p.at(-1)[1];};
 const scale=(tr.sx+tr.sy)/2,cmds=[];let segIdx=0,acc=0,index=0;
 for(const s of positions){
  while(segIdx<segs.length-1&&acc+segs[segIdx][2]<s){acc+=segs[segIdx][2];segIdx++;}
  let cx,cy,tangent;
  if(segs.length){const[a,b,d]=segs[segIdx];
   const t=d?clamp((s-acc)/d,0,1):0;
   cx=a[0]+(b[0]-a[0])*t;cy=a[1]+(b[1]-a[1])*t;
   tangent=d?Math.atan2(b[1]-a[1],b[0]-a[0])*180/Math.PI:params.baseAngle;}
  else{[cx,cy]=pts[0];tangent=params.baseAngle;}
  const u=total?s/total:0;let taper=1;
  if(params.taperStart>0)taper=Math.min(taper,Math.sqrt(Math.min(1,u/params.taperStart)));
  if(params.taperEnd>0)taper=Math.min(taper,Math.sqrt(Math.min(1,(1-u)/params.taperEnd)));
  const speed=sampleAt(u,"speed",0),pressure=sampleAt(u,"pressure",1);
  const speedF=1-params.speedWidth*.7*clamp(speed/800,0,1);
  const pressF=(1-params.pressureWidth)+params.pressureWidth*clamp(pressure,0,1);
  const delta=((tangent-params.baseAngle+180)%360+360)%360-180;
  const follow=params.baseAngle+delta*params.angleFollow;
  const tx=Math.cos(tangent*Math.PI/180),ty=Math.sin(tangent*Math.PI/180);
  for(let k=0;k<Math.trunc(params.stampCount);k++){
   const rA=draw(),rP=draw(),rS=draw(),rAng=draw();
   const offA=(rA*2-1)*params.scatter*size,offP=(rP*2-1)*params.scatter*size;
   const center=[cx+tx*offA-ty*offP,cy+ty*offA+tx*offP];
   const factor=clamp(taper*speedF*pressF*(1+(rS*2-1)*params.sizeJitter),.02,4);
   const stampSize=size*factor;
   const angle=follow+(rAng*2-1)*params.angleJitter;
   const ca=Math.cos(angle*Math.PI/180),sa=Math.sin(angle*Math.PI/180);
   const paths=outlines.map(outline=>tr.points(outline.map(([x,y])=>
    [center[0]+(x*ca-y*sa)*stampSize,center[1]+(x*sa+y*ca)*stampSize])));
   const mc=tr.point(center[0],center[1]);
   cmds.push({op:"brushStamp",brush:def.id,index:index++,
    center:[r6(mc[0]),r6(mc[1])],size:r6(stampSize*scale),angle:r6(angle),
    paths,color,alpha:r6(alphaFactor),softness:params.softness,
    grain:params.grain,glow:params.glow,
    glowRadius:r6(params.glow*stampSize*scale)});}}
 return cmds;}
// ---------- evaluate (L2 command contract) ----------
function behaviorFraction(comp,b,entry){const p=b.params||{};
 if(b.primitive==="valueDrag"){const lo=p.min??0,hi=p.max??1;
  return hi>lo?clamp(((entry.value??lo)-lo)/(hi-lo),0,1):0;}
 if(b.primitive==="select")
  return entry.selected!==false&&entry.selected!=null&&
   !(Array.isArray(entry.selected)&&!entry.selected.length)?1:0;
 if(b.primitive==="overlay")return entry.open?1:0;
 if(b.primitive==="scroll"){const off=scrollClamp(p,entry.offset||[0,0],comp);
  const vp=p.viewport||[0,0,...comp.designSize];
  const content=p.contentSize||[vp[2],vp[3]],axis=p.axis||"vertical";
  const span=axis==="horizontal"?content[0]-vp[2]:content[1]-vp[3];
  const main=axis==="horizontal"?off[0]:off[1];
  return span>0?clamp(main/span,0,1):0;}
 if(prim(b)==="textEdit"){const text=entry.text||"";
  if(Number.isInteger(p.maxLength)&&p.maxLength>0)
   return clamp(cps(text).length/p.maxLength,0,1);
  return text?1:0;}
 if(b.primitive==="focus"){const order=p.order||[],idx=entry.index??-1;
  return order.length>1&&idx>=0?idx/(order.length-1):0;}
 return 0;}
function boundProgress(comp,animation,bstate,propValues){
 const anims=comp.animations||[];
 const chosen=anims.find(a=>animation!=null?a.id===animation:!!a.progressBinding);
 if(!chosen||!chosen.progressBinding)return[null,animation];
 const binding=chosen.progressBinding;
 if("property"in binding){let value=propValues[binding.property];
  const lo=binding.min??0,hi=binding.max??1;
  if(typeof value==="boolean"){const f=value?1:0;
   if(lo===0&&hi===1)return[f,chosen.id];value=lo+f*(hi-lo);}
  if(!isNum(value))throw new DrawlibError("unknown-progress-property",
   "progressBinding 属性无数值："+binding.property);
  return[clamp((value-lo)/(hi-lo),0,1),chosen.id];}
 const b=findBehavior(comp,binding.behavior);
 if(!b)throw new DrawlibError("unknown-progress-behavior",
  "progressBinding 引用未知行为："+binding.behavior);
 return[behaviorFraction(comp,b,bstate[bid(b)]||{}),chosen.id];}
function textRangeRects(display,start,end,rect,fontSize,align,ls,lineHeight){
 const chars=cps(display);
 start=clamp(start,0,chars.length);end=clamp(end,start,chars.length);
 const lines=[];let pos=0;
 for(const part of display.split("\n")){lines.push([pos,part]);
  pos+=cps(part).length+1;}
 const charW=ch=>(ch.codePointAt(0)<128?.6:1)*fontSize+ls;
 const rects=[];
 lines.forEach(([lineStart,part],index)=>{
  const pc=cps(part),lineEnd=lineStart+pc.length;
  const ss=Math.max(start,lineStart),se=Math.min(end,lineEnd);
  if(ss>se||(ss===se&&!(start===end&&lineStart<=start&&start<=lineEnd)))return;
  if(start===end&&!(lineStart<=start&&start<=lineEnd))return;
  if(start!==end&&ss===se)return;
  const lineW=pc.reduce((a,ch)=>a+charW(ch),0);
  const originX=align==="center"?rect[0]+Math.max(0,(rect[2]-lineW)/2):
   align==="right"?rect[0]+Math.max(0,rect[2]-lineW):rect[0];
  const x=originX+pc.slice(0,ss-lineStart).reduce((a,ch)=>a+charW(ch),0);
  const w=pc.slice(ss-lineStart,se-lineStart).reduce((a,ch)=>a+charW(ch),0);
  rects.push([r6(x),r6(rect[1]+index*lineHeight),r6(w),r6(lineHeight)]);});
 return start===end?rects.slice(0,1):rects;}
export function evaluate(lib,comp,opts={}){
 const{state="normal",theme="light",tokenOverrides=null,variants=null,
  reducedMotion=false,behaviorState=null,properties=null,props=null}=opts;
 let{progress=null,size=null,animation=null}=opts;
 const extra=opts._extraOverrides||null,stack=opts._stack||[comp.id];
 const components=opts.components||null;
 stateList(comp,state);
 const[dw,dh]=comp.designSize,[aw,ah]=size||[dw,dh],sx=aw/dw,sy=ah/dh;
 const bstate=mergedBState(comp,behaviorState);
 const propValues={...defaults(comp),...behaviorProps(comp,bstate),
  ...(props||{}),...(properties||{})};
 const explicit=new Set([...Object.keys(props||{}),...Object.keys(properties||{})]);
 const textEdits={};
 for(const b of behaviors(comp))if(prim(b)==="textEdit"){
  const p=textParams(b);
  if(p.textLayer)textEdits[p.textLayer]={behavior:b,params:p,entry:bstate[bid(b)]||{}};}
 if(progress===null||progress===undefined)
  [progress,animation]=boundProgress(comp,animation,bstate,propValues);
 const frame=animFrame(comp,lib,animation,progress,reducedMotion);
 const compMap=components&&!Array.isArray(components)?{...components}:
  Object.fromEntries((components||[]).map(c=>[c.id,c]));
 if(comp.id&&!(comp.id in compMap))compMap[comp.id]=comp;
 const merged=mergedLayers(comp,state,variants,extra);
 const placements={};
 for(const b of behaviors(comp))if(b.primitive==="layout")
  Object.assign(placements,layoutRects(comp,b,[aw,ah]));
 const shifts={},scrollClips=[],hidden=new Set(),deferred=[];
 for(const b of behaviors(comp)){const p=b.params||{},entry=bstate[bid(b)]||{};
  if(b.primitive==="scroll"){const off=scrollClamp(p,entry.offset||[0,0],comp);
   const items=[...(p.items||[])];
   const virtual=p.virtual??!!(p.itemSize&&p.itemCount);
   let visible=items;
   if(virtual){const[s,e]=scrollVisibleRange(comp,b,off);
    visible=items.slice(s,e);
    for(const lid of items)if(!visible.includes(lid))hidden.add(lid);}
   for(const lid of visible){const d=shifts[lid]||[0,0];
    shifts[lid]=[d[0]-off[0]*sx,d[1]-off[1]*sy];}
   const vp=p.viewport||[0,0,dw,dh];
   scrollClips.push([new Set(visible),
    [r6(vp[0]*sx),r6(vp[1]*sy),r6(vp[2]*sx),r6(vp[3]*sy)]]);}
  else if(b.primitive==="overlay"){const content=p.content||[];
   if(entry.open){for(const lid of content)if(!deferred.includes(lid))deferred.push(lid);}
   else for(const lid of content)hidden.add(lid);}}
 for(const lid of deferred)hidden.delete(lid);
 for(const layer of merged){const binding=layer.positionBinding;if(!binding)continue;
  const value=propValues[binding.property],lo=binding.min??0,hi=binding.max??1;
  let fraction;
  if(typeof value==="boolean")fraction=value?1:0;
  else if(isNum(value))fraction=clamp((value-lo)/(hi-lo),0,1);
  else throw new DrawlibError("unknown-position-property",
   `positionBinding 属性无数值：${binding.property}（图层 ${layer.id}）`);
  const{points,closed}=pathPolyline(comp,binding.pathLayer);
  const target=pointAtArc(points,closed,fraction),bbox=layerBBox(layer);
  if(!bbox)continue;
  const placement=placements[layer.id];let dx,dy;
  if(placement){dx=target[0]*sx-(placement[0]+placement[2]/2);
   dy=target[1]*sy-(placement[1]+placement[3]/2);}
  else{dx=(target[0]-(bbox[0]+bbox[2]/2))*sx;
   dy=(target[1]-(bbox[1]+bbox[3]/2))*sy;}
  const old=shifts[layer.id]||[0,0];shifts[layer.id]=[old[0]+dx,old[1]+dy];}
 const grouped=[];
 for(const layer of merged){
  if(layer.visible===false||hidden.has(layer.id)){grouped.push([layer.id,[]]);continue;}
  if(layer.blend&&!["normal","multiply","screen","overlay"].includes(layer.blend))
   throw new DrawlibError("bad-blend","图层 blend 非法："+layer.blend);
  const cmds=[],opacity=layerOpacity(layer,frame),kind=layer.kind;
  const tr=new Transform(layer,[dw,dh],[aw,ah],placements[layer.id],
   shifts[layer.id]||[0,0],layerBBox(layer));
  if(kind==="path"&&layer.brush)
   cmds.push(...brushCommands(lib,layer,frame,opacity,tr,theme,tokenOverrides));
  else if(kind==="path"){
   const designPts=layerPoints(layer,frame),pts=tr.points(designPts);
   const[scx,scy]=bboxScale(designPts,pts,[tr.sx,tr.sy]);
   if(layer.shadow)cmds.push(shadowCmd(pts,layer.shadow,lib,theme,layer.id,
    opacity,tokenOverrides,scx,scy));
   for(const part of["fill","stroke"]){const paint=layer[part];if(!paint)continue;
    const width=part==="stroke"?r6(paint.width*(scx+scy)/2):null;
    if(paint.backdrop)cmds.push({op:"backdropBlur",points:pts,
     blur:r6((paint.backdrop.blur||0)*(scx+scy)/2),
     tint:resolveColor(paint,lib,theme,layer.id,opacity,tokenOverrides)});
    else if(paint.gradient){const cmd=gradientCmd(
      part==="fill"?"fillGradient":"strokeGradient",pts,paint,lib,theme,
      layer.id,opacity,tokenOverrides);
     if(part==="stroke"){cmd.width=width;strokeStyle(cmd,paint,(scx+scy)/2);}
     cmds.push(cmd);}
    else if(part==="fill")cmds.push({op:"fillPath",points:pts,
     fill:resolveColor(paint,lib,theme,layer.id,opacity,tokenOverrides)});
    else cmds.push(strokeStyle({op:"strokePath",points:pts,width,
     stroke:resolveColor(paint,lib,theme,layer.id,opacity,tokenOverrides)},
     paint,(scx+scy)/2));}}
  else if(kind==="text"){
   const style=(lib.textStyles||{})[layer.style];
   if(!style)throw new DrawlibError("unknown-text-style",
    `未知文字样式：${layer.style}（图层 ${layer.id}）`);
   let text=propValues[layer.bind]??layer.text??"";
   const rect=tr.rect(layer.rect);
   const fontScale=layer.rect[3]?rect[3]/layer.rect[3]:tr.sy;
   if(layer.shadow)cmds.push(shadowCmd(tr.rectPoly(layer.rect),layer.shadow,
    lib,theme,layer.id,opacity,tokenOverrides,tr.sx,tr.sy));
   let paint=layer.fill;
   if(!paint&&style.colorToken)paint={token:style.colorToken};
   const fontSize=r6((layer.fontSize??style.fontSize)*fontScale);
   let color=resolveColor(paint||{color:"#000000FF"},lib,theme,layer.id,
    opacity,tokenOverrides);
   const edit=textEdits[layer.id];let placeholder=false,display;
   if(edit){const{behavior,params,entry}=edit;
    const explicitState=behaviorState&&typeof behaviorState==="object"&&
     behaviorState[bid(behavior)]&&"text"in behaviorState[bid(behavior)];
    if(explicitState)text=entry.text??"";
    else if(explicit.has(behavior.property))text=propValues[behavior.property]??"";
    else text=entry.text??"";
    text=String(text??"");
    if(!text&&!entry.composing&&params.placeholder){placeholder=true;
     display=params.placeholder;
     color=tokenIf(lib,theme,"placeholder",layer.id,opacity,tokenOverrides)||
      tokenIf(lib,theme,"muted",layer.id,opacity,tokenOverrides)||
      scaleAlpha(color,.5);}
    else if(params.inputType==="password")display="•".repeat(cps(text).length);
    else display=text;}
   else display=String(text??"");
   const cmd={op:"drawText",text:display,rect,fontSize,color,
    align:layer.align||"left"};
   if(placeholder)cmd.placeholder=true;
   if("letterSpacing"in style)cmd.letterSpacing=r6(style.letterSpacing*fontScale);
   if("overflow"in layer)cmd.overflow=layer.overflow;
   if("maxLines"in layer)cmd.maxLines=layer.maxLines;
   cmds.push(cmd);
   if(edit){const{params,entry}=edit;
    const ls=cmd.letterSpacing||0,lineHeight=fontSize*(style.lineHeight??1.25);
    const align=layer.align||"left",base=placeholder?"":display;
    const ss=entry.selStart??entry.caret??0,se=entry.selEnd??entry.caret??0;
    if(!placeholder&&Number.isInteger(ss)&&Number.isInteger(se)&&se>ss){
     const selColor=tokenIf(lib,theme,"selection",layer.id,opacity,tokenOverrides)||
      scaleAlpha(color,.35);
     for(const seg of textRangeRects(base,ss,se,rect,fontSize,align,ls,lineHeight))
      cmds.push({op:"selectionRect",rect:seg,color:selColor});}
    if(entry.composing&&!placeholder){
     const under=tokenIf(lib,theme,"caret",layer.id,opacity,tokenOverrides)||color;
     for(const seg of textRangeRects(base,entry.composing.start||0,
       entry.composing.end||0,rect,fontSize,align,ls,lineHeight))
      cmds.push({op:"compositionUnderline",
       rect:[seg[0],r6(seg[1]+seg[3]-2),seg[2],2],color:under});}
    let focusEntry={};
    for(const other of behaviors(comp))if(prim(other)==="focus")
     focusEntry=bstate[bid(other)]||{};
    const focused=stateList(comp,state).includes("focused")||
     focusEntry.focused===layer.id||!!entry.focused||!!entry.composing;
    if(focused){let caret=placeholder?0:(entry.caret??0);
     if(!Number.isInteger(caret))caret=cps(base).length;
     const caretColor=tokenIf(lib,theme,"caret",layer.id,opacity,tokenOverrides)||color;
     for(const seg of textRangeRects(base,caret,caret,rect,fontSize,align,ls,lineHeight))
      cmds.push({op:"caretRect",
       rect:[seg[0],seg[1],r6(Math.max(1,fontSize*.08)),seg[3]],color:caretColor});}}}
  else if(kind==="image"){
   if(layer.shadow)cmds.push(shadowCmd(tr.rectPoly(layer.rect),layer.shadow,
    lib,theme,layer.id,opacity,tokenOverrides,tr.sx,tr.sy));
   cmds.push({op:"drawImage",asset:layer.asset,rect:tr.rect(layer.rect),
    fit:layer.fit||"cover",opacity:r6(opacity)});}
  else if(kind==="icon"){
   const icon=(lib.icons||{})[layer.icon];
   if(!icon)throw new DrawlibError("unknown-icon",
    `未知图标：${layer.icon}（图层 ${layer.id}）`);
   const[vw,vh]=icon.viewBox,[rx,ry,rw,rh]=layer.rect;
   for(const il of icon.layers||[]){const start=cmds.length;
    const io=opacity*(il.opacity??1);
    const designPts=resampleClosed(flattenShape(il.shape))
     .map(([x,y])=>[rx+x/vw*rw,ry+y/vh*rh]);
    const pts=tr.points(designPts);
    const[scx,scy]=bboxScale(designPts,pts,[tr.sx,tr.sy]);
    const shadow=layer.shadow||il.shadow;
    if(shadow)cmds.push(shadowCmd(pts,shadow,lib,theme,layer.id,io,
     tokenOverrides,scx,scy));
    for(const part of["fill","stroke"]){
     const paint=layer[part]||il[part];if(!paint)continue;
     const width=part==="stroke"?r6(paint.width*(scx+scy)/2):null;
     if(paint.backdrop)cmds.push({op:"backdropBlur",points:pts,
      blur:r6((paint.backdrop.blur||0)*(scx+scy)/2),
      tint:resolveColor(paint,lib,theme,layer.id,io,tokenOverrides)});
     else if(paint.gradient){const cmd=gradientCmd(
       part==="fill"?"fillGradient":"strokeGradient",pts,paint,lib,theme,
       layer.id,io,tokenOverrides);
      if(part==="stroke"){cmd.width=width;strokeStyle(cmd,paint,(scx+scy)/2);}
      cmds.push(cmd);}
     else if(part==="fill")cmds.push({op:"fillPath",points:pts,
      fill:resolveColor(paint,lib,theme,layer.id,io,tokenOverrides)});
     else cmds.push(strokeStyle({op:"strokePath",points:pts,width,
      stroke:resolveColor(paint,lib,theme,layer.id,io,tokenOverrides)},
      paint,(scx+scy)/2));}
    applyBlend(cmds,il.blend,start);}}
  else if(kind==="instance"){
   const targetId=layer.component;
   if(stack.includes(targetId))throw new DrawlibError("instance-cycle",
    "instance 引用成环："+[...stack,targetId].join(" -> "));
   const target=compMap[targetId];
   if(!target)throw new DrawlibError("unknown-instance-component",
    `instance 引用未知组件：${targetId}（图层 ${layer.id}）`);
   const rect=tr.rect(layer.rect);
   if(layer.shadow)cmds.push(shadowCmd(tr.rectPoly(layer.rect),layer.shadow,
    lib,theme,layer.id,opacity,tokenOverrides,tr.sx,tr.sy));
   const child=evaluate(lib,target,{state:layer.state||"normal",
    size:[rect[2],rect[3]],theme,props:layer.properties,tokenOverrides,
    variants:layer.variants,components:compMap,reducedMotion,
    _extraOverrides:layer.overrides,_stack:[...stack,targetId]});
   for(const command of child){ // fresh child commands, mutate in place
    if(command.points)command.points=command.points.map(([x,y])=>
     [r6(x+rect[0]),r6(y+rect[1])]);
    if(command.paths)command.paths=command.paths.map(sub=>sub.map(([x,y])=>
     [r6(x+rect[0]),r6(y+rect[1])]));
    if(command.center)command.center=[r6(command.center[0]+rect[0]),
     r6(command.center[1]+rect[1])];
    if(command.rect)command.rect=[r6(command.rect[0]+rect[0]),
     r6(command.rect[1]+rect[1]),command.rect[2],command.rect[3]];
    if(opacity!==1){for(const k of["fill","stroke","color","tint"])
      if(k in command)command[k]=scaleAlpha(command[k],opacity);
     for(const s of command.stops||[])s.color=scaleAlpha(s.color,opacity);
     if("opacity"in command)command.opacity=r6(command.opacity*opacity);
     if("alpha"in command)command.alpha=r6(command.alpha*opacity);}
    cmds.push(command);}}
  else throw new DrawlibError("unknown-layer-kind","未知图层 kind："+kind);
  applyBlend(cmds,layer.blend);
  grouped.push([layer.id,cmds]);}
 const deferredSet=new Set(deferred);
 let entries=grouped.filter(([lid])=>!deferredSet.has(lid));
 entries.push(...deferred.map(lid=>[lid,(grouped.find(g=>g[0]===lid)||[])[1]||[]]));
 for(const[itemIds,clipRect]of scrollClips){
  const indices=entries.map((e,i)=>itemIds.has(e[0])&&e[1].length?i:-1)
   .filter(i=>i>=0);
  if(!indices.length)continue;
  entries.splice(indices.at(-1)+1,0,[null,[{op:"clipEnd"}]]);
  entries.splice(indices[0],0,[null,[{op:"clipRect",rect:clipRect}]]);}
 let commands=entries.flatMap(([,cmds])=>cmds);
 if(stack.length<=1&&lib.root&&typeof lib.root==="object"){
  const root=lib.root,rootState=(bstate.root&&typeof bstate.root==="object")?
   bstate.root:{},rootCmds=[];
  if("insets"in root||"insets"in rootState){
   const insets={...(root.insets||{}),...(rootState.insets||{})};
   rootCmds.push({op:"rootInsets",
    insets:Object.fromEntries(["top","bottom","left","right"].map(side=>
     [side,isNum(insets[side]??0)?r6(insets[side]??0):insets[side]??0])),
    keyboardAvoidance:root.keyboardAvoidance||"resize",
    darkMode:root.darkMode||"follow"});}
  let kh=rootState.keyboardHeight??0;
  if(!isNum(kh)||kh<0)kh=0;
  const mode=root.keyboardAvoidance||"resize";
  if(kh>0&&mode==="resize")rootCmds.push({op:"rootResize",keyboardHeight:r6(kh),
   width:r6(aw),height:r6(Math.max(0,ah-kh))});
  else if(kh>0&&mode==="pan"){rootCmds.push({op:"rootPan",dy:r6(-kh),
    keyboardHeight:r6(kh)});
   for(const command of commands){
    if(command.points)command.points=command.points.map(([x,y])=>[x,r6(y-kh)]);
    if(command.paths)command.paths=command.paths.map(sub=>
     sub.map(([x,y])=>[x,r6(y-kh)]));
    if(command.center)command.center=[command.center[0],r6(command.center[1]-kh)];
    if(command.rect)command.rect=[command.rect[0],r6(command.rect[1]-kh),
     command.rect[2],command.rect[3]];}}
  commands=[...rootCmds,...commands];}
 return commands;}
export function hitTest(lib,comp,point,opts={}){
 const size=opts.size||comp.designSize;
 // Hit areas follow drawn shapes via a merged-layer polygon check
 // (rect fallback). No full evaluate: its commands were discarded
 // here, and reference hit_test likewise resolves no colors --
 // state validation still runs inside mergedLayers.
 const merged=mergedLayers(comp,opts.state||"normal",opts.variants,null);
 const byId=Object.fromEntries(merged.map(l=>[l.id,l]));
 const[dw,dh]=comp.designSize,sx=size[0]/dw,sy=size[1]/dh;
 const inPoly=(pt,poly)=>{let inside=false;
  for(let i=0,j=poly.length-1;i<poly.length;j=i++){
   const[xi,yi]=poly[i],[xj,yj]=poly[j];
   if((yi>pt[1])!==(yj>pt[1])&&
     pt[0]<(xj-xi)*(pt[1]-yi)/(yj-yi)+xi)inside=!inside;}
  return inside;};
 for(const area of comp.hitAreas||[]){
  if(area.rect){const[x,y,w,h]=area.rect;
   if(point[0]>=x*sx&&point[0]<=(x+w)*sx&&point[1]>=y*sy&&point[1]<=(y+h)*sy)
    return{hit:true,event:area.event};}
  else if(area.follow){const layer=byId[area.follow];if(!layer)continue;
   let polys=[];
   if(layer.kind==="path")polys=[layerPoints(layer,
     animFrame(comp,lib,opts.animation||null,opts.progress??null,
      opts.reducedMotion)).map(([x,y])=>[x*sx,y*sy])];
   else if(layer.rect){const[x,y,w,h]=layer.rect;
    polys=[[[x*sx,y*sy],[(x+w)*sx,y*sy],[(x+w)*sx,(y+h)*sy],[x*sx,(y+h)*sy]]];}
   if(polys.some(p=>inPoly(point,p)))return{hit:true,event:area.event};}}
 return{hit:false,event:null};}

// ---------- behavior events ----------
function announcement(comp,state,value){
 const sem=comp.semantics||{},def=defaults(comp);
 const props={...def,...behaviorProps(comp,state)};
 let label=sem.label||(sem.labelFrom?props[sem.labelFrom]:null)||comp.name||comp.id;
 let val=value;
 if(val===undefined&&sem.valueFrom)val=props[sem.valueFrom];
 if(sem.valueText&&val!==undefined)
  val=String(sem.valueText).replace("{value}",String(val));
 return{role:sem.role||"custom",label:String(label),value:val??null,
  state:state.stateMachine?state.stateMachine.current:null};}
export function applyBehaviorEvent(comp,givenState,event){
 const state=mergedBState(comp,clone(givenState||{}));
 const emitted=[];const type=event.type;
 const emit=(b,value,extra={})=>{if(b&&b.event)
  emitted.push({event:b.event,behavior:bid(b),value:clone(value),
   ...(b.property?{property:b.property}:{}),...extra});};
 const byPrim=p=>behaviors(comp).filter(b=>prim(b)===p);
 const target=event.behavior?findBehavior(comp,event.behavior):null;
 if(type==="tap"||type==="press"){
  for(const b of byPrim("tap").concat(byPrim("press"))){
   state[bid(b)].pressed=type==="press";
   emitted.push({event:type,behavior:bid(b),value:true});}
 }else if(type==="select"){const b=target||byPrim("select")[0];
  if(b)applySelect(b,event.value);}
 else if(type==="value"){const b=target||byPrim("valueDrag")[0];
  if(b){const v=event.point?valueFromPoint(comp,b,event.point):
    snap(Number(event.value??0),b.params||{});
   state[bid(b)].value=v;emit(b,v);}}
 else if(type==="scroll"){const b=target||byPrim("scroll")[0];
  if(b){const cur=state[bid(b)].offset||[0,0];
   const next=event.offset||[cur[0]+(event.delta?.[0]||0),
    cur[1]+(event.delta?.[1]||0)];
   state[bid(b)].offset=scrollClamp(b.params||{},next,comp);
   emit(b,state[bid(b)].offset);}}
 else if(type==="overlayOpen"||type==="overlayClose"){
  const b=target||byPrim("overlay")[0];
  if(b){state[bid(b)].open=type==="overlayOpen";emit(b,state[bid(b)].open);}}
 else if(type==="focusNext"||type==="focusPrev"||type==="focus"){
  const b=target||byPrim("focus")[0];
  if(b){const order=focusTraversal(comp,b),wrap=(b.params||{}).wrap!==false;
   const e=state[bid(b)];let idx=order.indexOf(e.focused);
   if(type==="focus"&&event.target){idx=order.indexOf(event.target);}
   else{const step=type==="focusPrev"?-1:1;
    idx=idx<0?(step>0?0:order.length-1):
     wrap?(idx+step+order.length)%order.length:clamp(idx+step,0,order.length-1);}
   e.index=idx;e.focused=order[idx]??null;
   emitted.push({event:type,behavior:bid(b),value:e.focused});}}
 else if(type==="gesture"){const b=target||byPrim("gesture")[0];
  if(b){state[bid(b)].last={kind:event.kind||null};
   emitted.push({event:"gesture",behavior:bid(b),value:event.kind});}}
 else if(type==="transition")transition(event.trigger,event.to);
 else if(type.startsWith("text")||type.startsWith("composition")||
   ["setSelection","clipboard","undo","redo","submit","key"].includes(type)){
  const b=target||byPrim("textEdit")[0];
  if(b)applyText(b,event);}
 return{state,emitted,announcement:announcement(comp,state)};
 function applyText(b,ev){const params=textParams(b),e=state[bid(b)];
  const snapshot=()=>({text:e.text,caret:e.caret,selStart:e.selStart,selEnd:e.selEnd});
  const pushUndo=()=>{e.undo.push(snapshot());if(e.undo.length>64)e.undo.shift();e.redo=[];};
  const chars=()=>cps(e.text);
  const setText=(arr,caret)=>{e.text=arr.join("");e.caret=caret;e.selStart=caret;e.selEnd=caret;};
  const changed=(extra={})=>{normalizeText(e,params);emit(b,e.text,extra);};
  const insert=(text,record=true,extra={})=>{if(params.readOnly){
     emitted.push({event:b.event||"textChanged",behavior:bid(b),value:e.text,rejected:"readOnly"});return;}
    let ins=String(text??"");if(!params.multiline)ins=ins.replace(/[\r\n]/g,"");
    if(record)pushUndo();
    const arr=chars(),a=Math.min(e.selStart,e.selEnd),z=Math.max(e.selStart,e.selEnd);
    let next=[...arr.slice(0,a),...cps(ins),...arr.slice(z)];
    let caret=a+cps(ins).length,truncated=false;
    if(params.maxLength&&next.length>params.maxLength){
     next=next.slice(0,params.maxLength);caret=Math.min(caret,params.maxLength);truncated=true;}
    setText(next,caret);changed({...extra,...(truncated?{truncated:true}:{})});};
  const del=(dir)=>{if(params.readOnly)return;
   if(e.composing){const c=e.composing,arr=chars();
    const comp=cps(c.text);comp.splice(Math.max(0,comp.length-1),1);
    const next=[...arr.slice(0,c.start),...comp,...arr.slice(c.end)];
    e.text=next.join("");e.composing=comp.length?
     {start:c.start,end:c.start+comp.length,text:comp.join("")}:null;
    e.caret=c.start+comp.length;e.selStart=e.selEnd=e.caret;changed();return;}
   pushUndo();const arr=chars();let a=e.selStart,z=e.selEnd;
   if(a===z){if(dir<0)a=Math.max(0,a-1);else z=Math.min(arr.length,z+1);}
   setText([...arr.slice(0,a),...arr.slice(z)],a);changed();};
  switch(ev.type){
   case "textInsert":insert(ev.text);break;
   case "textDelete":del(ev.dir??-1);break;
   case "setSelection":{const len=chars().length;
    e.selStart=clamp(ev.start??0,0,len);e.selEnd=clamp(ev.end??e.selStart,0,len);
    if(e.selStart>e.selEnd)[e.selStart,e.selEnd]=[e.selEnd,e.selStart];
    e.caret=e.selEnd;normalizeText(e,params);
    emitted.push({event:"selectionChange",behavior:bid(b),
     value:[e.selStart,e.selEnd],...(b.property?{property:b.property}:{}),
     caret:e.caret});break;}
   case "compositionStart":{const a=e.selStart;
     e.composing={start:a,end:a,text:""};normalizeText(e,params);break;}
   case "compositionUpdate":{const text=String(ev.text??"");
     if(!e.composing)e.composing={start:e.selStart,end:e.selEnd,text:""};
     const c=e.composing,arr=chars();
     e.text=[...arr.slice(0,c.start),...cps(text),...arr.slice(c.end)].join("");
     e.composing={start:c.start,end:c.start+cps(text).length,text};
     e.caret=e.composing.end;e.selStart=e.selEnd=e.caret;
     changed({composition:"update"});break;}
   case "compositionCommit":{const text=ev.text??(e.composing?e.composing.text:"");
     if(e.composing){const c=e.composing,arr=chars();
      // undo 快照为组词前文本
      e.undo.push({text:[...arr.slice(0,c.start),...arr.slice(c.end)].join(""),
       caret:c.start,selStart:c.start,selEnd:c.start});
      if(e.undo.length>64)e.undo.shift();e.redo=[];
      e.selStart=c.start;e.selEnd=c.end;e.composing=null;
      insert(text,false,{composition:"commit"});}
     else insert(text,true,{composition:"commit"});break;}
   case "compositionCancel":if(e.composing){const c=e.composing,arr=chars();
     e.text=[...arr.slice(0,c.start),...arr.slice(c.end)].join("");
     e.composing=null;e.caret=c.start;e.selStart=e.selEnd=c.start;changed();}break;
   case "clipboard":{const arr=chars();
     const sel=arr.slice(e.selStart,e.selEnd).join("");
     if(ev.op==="copy"||ev.op==="cut"){
      emitted.push({event:"clipboard",behavior:bid(b),value:sel,
       ...(b.property?{property:b.property}:{}),op:ev.op});
      if(ev.op==="cut"&&sel&&!params.readOnly){pushUndo();
       setText([...arr.slice(0,e.selStart),...arr.slice(e.selEnd)],e.selStart);changed();}}
     else if(ev.op==="paste"){if(!ev.text)
       emitted.push({event:b.event||"textChanged",behavior:bid(b),value:e.text,rejected:"emptyClipboard"});
      else insert(ev.text,true,{clipboard:"paste"});}break;}
   case "undo":if(e.undo.length){e.redo.push(snapshot());
     Object.assign(e,e.undo.pop());e.composing=null;changed({undo:true});}break;
   case "redo":if(e.redo.length){e.undo.push(snapshot());
     Object.assign(e,e.redo.pop());e.composing=null;changed({redo:true});}break;
   case "submit":{normalizeText(e,params);
     emitted.push({event:params.submitEvent||"submitted",behavior:bid(b),
      value:e.text,...(b.property?{property:b.property}:{}),
      valid:e.valid,error:e.error,action:params.action});break;}
   case "key":{const k=ev.key;
     if(k==="backspace")del(-1);else if(k==="delete")del(1);
     else if(k==="enter"){if(params.multiline)insert("\n");
      else applyText(b,{type:"submit"});}
     else if(k==="home"){e.caret=0;e.selStart=e.selEnd=0;}
     else if(k==="end"){e.caret=chars().length;e.selStart=e.selEnd=e.caret;}
     else if(k==="selectAll"){e.selStart=0;e.selEnd=chars().length;e.caret=e.selEnd;}
     else if(k==="left"){e.caret=Math.max(0,(e.selStart!==e.selEnd?e.selStart:e.caret)-1);
      e.selStart=e.selEnd=e.caret;}
     else if(k==="right"){e.caret=Math.min(chars().length,
       (e.selStart!==e.selEnd?e.selEnd:e.caret)+1);e.selStart=e.selEnd=e.caret;}
     else if(k==="copy")applyText(b,{type:"clipboard",op:"copy"});
     else if(k==="cut")applyText(b,{type:"clipboard",op:"cut"});
     else if(k==="paste")applyText(b,{type:"clipboard",op:"paste",text:ev.text});
     else if(k==="undo")applyText(b,{type:"undo"});
     else if(k==="redo")applyText(b,{type:"redo"});
     normalizeText(e,params);break;}
  }}
 function applySelect(b,value){const p=b.params||{},mode=p.mode||"toggle",e=state[bid(b)];
  if(mode==="toggle")e.selected=!e.selected;
  else if(mode==="multiple"){const v=value??p.value;
   e.selected=Array.isArray(e.selected)?e.selected:[];
   e.selected=e.selected.includes(v)?e.selected.filter(x=>x!==v):[...e.selected,v];}
  else if("value"in p){const chosen=e.selected===p.value;
   e.selected=chosen?null:p.value;e.value=chosen?null:p.value;}
  else e.selected=value??p.value;
  if(mode!=="single"||!("value"in p))e.value=clone(e.selected);
  emit(b,clone(e.value??e.selected));}
 function transition(trigger,to){const sm=comp.stateMachine;if(!sm)return;
  const cur=state.stateMachine?.current||sm.initial;
  const t=(sm.transitions||[]).find(x=>x.from===cur&&
   (to?x.to===to:x.trigger===trigger));
  if(t){state.stateMachine={current:t.to};
   emitted.push({event:trigger||"transition",behavior:"stateMachine",
    value:t.to,...(t.animation?{animation:t.animation}:{})});}}}

// ---------- Canvas2D rendering of L2 commands ----------
const cssColor=c=>{const a=parseInt(c.slice(7,9),16)/255;
 return `rgba(${parseInt(c.slice(1,3),16)},${parseInt(c.slice(3,5),16)},${parseInt(c.slice(5,7),16)},${a})`;};
function pathOf(ctx,points){ctx.beginPath();
 // midpoint quadratic smoothing (sharp turns >55deg keep vertex),
 // same口径 as aster-t kernel: 64pt resample chords -> one stroke
 if(points.length>=12){const n=points.length;
  ctx.moveTo((points[n-1][0]+points[0][0])/2,(points[n-1][1]+points[0][1])/2);
  for(let i=0;i<n;i++){const p=points[i],q=points[(i+1)%n],r=points[(i-1+n)%n];
   const ix=p[0]-r[0],iy=p[1]-r[1],ox=q[0]-p[0],oy=q[1]-p[1];
   const il=ix*ix+iy*iy,ol=ox*ox+oy*oy;
   const cos=(il>1e-4&&ol>1e-4)?(ix*ox+iy*oy)/Math.sqrt(il*ol):1;
   const mx=(p[0]+q[0])/2,my=(p[1]+q[1])/2;
   if(cos<0.57){ctx.lineTo(p[0],p[1]);ctx.lineTo(mx,my);}
   else ctx.quadraticCurveTo(p[0],p[1],mx,my);}}
 else points.forEach(([x,y],i)=>i?ctx.lineTo(x,y):ctx.moveTo(x,y));
 ctx.closePath();}
function gradientOf(ctx,cmd){let g;
 if(cmd.type==="radial")g=ctx.createRadialGradient(
  cmd.center[0],cmd.center[1],0,cmd.center[0],cmd.center[1],Math.max(cmd.radius,.01));
 else{const xs=cmd.points.map(p=>p[0]),ys=cmd.points.map(p=>p[1]);
  const cx=(Math.min(...xs)+Math.max(...xs))/2,cy=(Math.min(...ys)+Math.max(...ys))/2;
  const rad=(cmd.angle||0)*Math.PI/180;
  const half=Math.max(Math.max(...xs)-Math.min(...xs),
   Math.max(...ys)-Math.min(...ys))/2||1;
  g=ctx.createLinearGradient(cx-Math.cos(rad)*half,cy-Math.sin(rad)*half,
   cx+Math.cos(rad)*half,cy+Math.sin(rad)*half);}
 for(const s of cmd.stops)g.addColorStop(clamp(s.at,0,1),cssColor(s.color));
 return g;}
export function renderCommands(ctx,commands,opts={}){
 const images=opts.images||{};
 for(const cmd of commands){
  if(cmd.op==="clipRect"){ctx.save();ctx.beginPath();ctx.rect(...cmd.rect);ctx.clip();continue;}
  if(cmd.op==="clipEnd"){ctx.restore();continue;}
  ctx.save();
  if(cmd.blend)ctx.globalCompositeOperation=cmd.blend;
  switch(cmd.op){
   case "rootInsets":case "rootResize":case "rootPan":break;
   case "shadowPath":pathOf(ctx,cmd.points);
    ctx.shadowColor=cssColor(cmd.color);ctx.shadowBlur=cmd.blur;
    ctx.shadowOffsetX=cmd.dx;ctx.shadowOffsetY=cmd.dy;
    ctx.fillStyle=cssColor(cmd.color);ctx.fill();break;
   case "backdropBlur":{ // blur what is already painted under the shape
    const canvas=ctx.canvas;
    if(canvas&&typeof document!=="undefined"){
     const xs=cmd.points.map(p=>p[0]),ys=cmd.points.map(p=>p[1]);
     const x=Math.min(...xs),y=Math.min(...ys);
     const w=Math.max(...xs)-x,h=Math.max(...ys)-y;
     const tmp=document.createElement("canvas");
     tmp.width=Math.max(1,Math.ceil(w));tmp.height=Math.max(1,Math.ceil(h));
     const tctx=tmp.getContext("2d");
     tctx.filter=`blur(${Math.max(0,cmd.blur)}px)`;
     tctx.drawImage(canvas,-x,-y);
     pathOf(ctx,cmd.points);ctx.clip();ctx.drawImage(tmp,x,y);}
    pathOf(ctx,cmd.points);ctx.fillStyle=cssColor(cmd.tint);ctx.fill();break;}
   case "fillPath":pathOf(ctx,cmd.points);ctx.fillStyle=cssColor(cmd.fill);ctx.fill();break;
   case "fillGradient":pathOf(ctx,cmd.points);
    ctx.fillStyle=gradientOf(ctx,cmd);ctx.fill();break;
   case "strokePath":case "strokeGradient":pathOf(ctx,cmd.points);
    ctx.lineWidth=cmd.width;
    ctx.strokeStyle=cmd.op==="strokeGradient"?gradientOf(ctx,cmd):cssColor(cmd.stroke);
    if(cmd.dash)ctx.setLineDash([cmd.dash.on,cmd.dash.off]),
     ctx.lineDashOffset=cmd.dash.offset||0;
    if(cmd.cap)ctx.lineCap=cmd.cap;if(cmd.join)ctx.lineJoin=cmd.join;
    ctx.stroke();break;
   case "drawText":{const[x,y,w,h]=cmd.rect;
    ctx.fillStyle=cssColor(cmd.color);
    ctx.font=`${cmd.fontSize}px system-ui,-apple-system,"PingFang SC","Microsoft YaHei",sans-serif`;
    ctx.textBaseline="top";
    if("letterSpacing"in ctx)ctx.letterSpacing=(cmd.letterSpacing||0)+"px";
    let text=cmd.text;
    const maxLines=cmd.maxLines||1;
    let lines=String(text).split("\n");
    if(cmd.overflow==="wrap"&&w>0){const wrapped=[];
     for(const line of lines){let cur="";
      for(const ch of line){if(ctx.measureText(cur+ch).width>w&&cur){
        wrapped.push(cur);cur=ch;}else cur+=ch;}
      wrapped.push(cur);}
     lines=wrapped;}
    lines=lines.slice(0,maxLines);
    lines.forEach((line,i)=>{let t=line;
     if(cmd.overflow==="ellipsis"&&ctx.measureText(t).width>w){
      while(t&&ctx.measureText(t+"…").width>w)t=t.slice(0,-1);t+="…";}
     const tw=ctx.measureText(t).width;
     const tx=cmd.align==="center"?x+Math.max(0,(w-tw)/2):
      cmd.align==="right"?x+Math.max(0,w-tw):x;
     ctx.fillText(t,tx,y+i*cmd.fontSize*1.25);});
    break;}
   case "drawImage":{const img=images[cmd.asset];
    ctx.globalAlpha=cmd.opacity??1;
    if(img)ctx.drawImage(img,...cmd.rect);
    else{ctx.strokeStyle="rgba(120,120,120,.6)";ctx.strokeRect(...cmd.rect);}
    break;}
   case "selectionRect":ctx.fillStyle=cssColor(cmd.color);
    ctx.fillRect(...cmd.rect);break;
   case "compositionUnderline":ctx.fillStyle=cssColor(cmd.color);
    ctx.fillRect(...cmd.rect);break;
   case "caretRect":ctx.fillStyle=cssColor(cmd.color);
    ctx.fillRect(...cmd.rect);break;
   case "brushStamp":for(const sub of cmd.paths){pathOf(ctx,sub);
     if(cmd.glow>0){ctx.shadowColor=cssColor(cmd.color);
      ctx.shadowBlur=cmd.glowRadius;}
     ctx.fillStyle=cssColor(cmd.color);ctx.fill();}break;
   default:throw new DrawlibError("unknown-command","未知绘制命令："+cmd.op);}
  ctx.restore();}
 return commands.length;}

// ---------- component mount (browser) ----------
export function capabilityReport(library){
 const declared=library.capabilities||{};
 const missingRequired=(declared.required||[]).filter(c=>!CAPABILITIES.includes(c));
 const missingOptional=(declared.optional||[]).filter(c=>!CAPABILITIES.includes(c));
 return{adapter:ADAPTER_ID,supported:[...CAPABILITIES],primitives:[...PRIMITIVES],
  missingRequired,missingOptional,
  downgrades:missingOptional.map(c=>({capability:c,
   action:"具名降级：该可选能力不可用，相关工具/图元禁用，不静默兜底"})),
  blocked:missingRequired.length>0};}
export function createLibrary(model){
 const library=model.library,components=model.components;
 if(!SUPPORTED_SCHEMAS.includes(library.schema))
  throw new DrawlibError("unsupported-schema",
   `适配器支持 ${SUPPORTED_SCHEMAS.join("/")}，模型为 ${library.schema}`);
 const report=capabilityReport(library);
 if(report.blocked)throw new DrawlibError("target-capability-missing",
  "目标缺必需能力："+report.missingRequired.join(","));
 const api={library,components,capabilities:report,
  componentIds:library.components,
  evaluate:(id,opts={})=>evaluate(library,components[id],
   {components,...opts}),
  hit:(id,point,opts={})=>hitTest(library,components[id],point,
   {components,...opts}),
  behaviorInitialState:id=>behaviorInitialState(components[id]),
  applyEvent:(id,state,event)=>applyBehaviorEvent(components[id],state,event),
  inspect:(id,opts={})=>{const comp=components[id];
   const cmds=api.evaluate(id,opts);
   return{id,stableId:comp.semantics?.stableId||id,
    role:comp.semantics?.role||"custom",designSize:comp.designSize,
    states:comp.states,commandCount:cmds.length,commands:cmds};},
  mount:(canvas,id,opts={})=>mountComponent(api,canvas,id,opts)};
 return api;}
function mountComponent(api,canvas,id,opts){
 const comp=api.components[id];
 if(!comp)throw new DrawlibError("missing-component","包内无组件 "+id);
 const ctx=canvas.getContext("2d");
 const dpr=opts.devicePixelRatio||
  (typeof window!=="undefined"?window.devicePixelRatio||1:1);
 const size=opts.size||comp.designSize;
 canvas.width=size[0]*dpr;canvas.height=size[1]*dpr;
 if(canvas.style){canvas.style.width=size[0]+"px";canvas.style.height=size[1]+"px";
  canvas.style.touchAction="none";}
 let state=opts.state||"normal";
 let bstate=opts.behaviorState||behaviorInitialState(comp);
 let properties={...(opts.properties||{})};
 const theme=opts.theme||
  (typeof matchMedia!=="undefined"&&matchMedia("(prefers-color-scheme: dark)").matches
   &&(api.library.root?.darkMode||"follow")==="follow"?"dark":"light");
 const reduced=opts.reducedMotion||
  (typeof matchMedia!=="undefined"&&
   matchMedia("(prefers-reduced-motion: reduce)").matches);
 let progress=opts.progress??null,raf=null,startTime=null;
 const sem=comp.semantics||{};
 if(canvas.setAttribute){canvas.setAttribute("role",
   {button:"button",switch:"switch",slider:"slider",textbox:"textbox",
    checkbox:"checkbox",radio:"radio",tab:"tab",list:"list",
    listItem:"listitem",image:"img",text:"text",container:"group"}[sem.role]||"group");
  canvas.setAttribute("data-stable-id",sem.stableId||id);
  if(sem.focusable)canvas.tabIndex=0;}
 function draw(){
  const cmds=evaluate(api.library,comp,{components:api.components,state,
   size,theme,progress,properties,behaviorState:bstate,
   variants:opts.variants,tokenOverrides:opts.tokenOverrides,
   reducedMotion:reduced});
  ctx.setTransform(dpr,0,0,dpr,0,0);
  ctx.clearRect(0,0,size[0],size[1]);
  renderCommands(ctx,cmds,{images:opts.images});
  if(canvas.setAttribute){const ann=announcement(comp,bstate);
   canvas.setAttribute("aria-label",ann.label);
   if(ann.value!==null&&ann.value!==undefined)
    canvas.setAttribute("aria-valuetext",String(ann.value));}
  return cmds;}
 function dispatch(event){
  const result=applyBehaviorEvent(comp,bstate,event);
  bstate=result.state;draw();
  for(const e of result.emitted)if(opts.onEvent)opts.onEvent(e,result);
  return result;}
 function play(animationId){const anim=(comp.animations||[])
   .find(a=>!animationId||a.id===animationId);
  if(!anim||typeof requestAnimationFrame==="undefined"){progress=1;draw();return;}
  startTime=null;
  const step=ts=>{if(startTime===null)startTime=ts;
   progress=clamp((ts-startTime)/(anim.durationMs||300),0,1);draw();
   if(progress<1)raf=requestAnimationFrame(step);
   else if(anim.loop&&(anim.loop.count==="infinite")){startTime=null;
    raf=requestAnimationFrame(step);}};
  raf=requestAnimationFrame(step);}
 const pointOf=e=>{const r=canvas.getBoundingClientRect?
   canvas.getBoundingClientRect():{left:0,top:0,width:size[0],height:size[1]};
  return[(e.clientX-r.left)*size[0]/r.width,(e.clientY-r.top)*size[1]/r.height];};
 let downAt=null,downPoint=null,longTimer=null;
 const onDown=e=>{downAt=Date.now();downPoint=pointOf(e);
  if(canvas.setPointerCapture&&e.pointerId!==undefined)
   try{canvas.setPointerCapture(e.pointerId);}catch(_){}
  state="pressed";dispatch({type:"press"});
  const gesture=behaviors(comp).find(b=>b.primitive==="gesture");
  const kinds=(gesture?.params?.kinds)||[];
  if(kinds.includes("longPress")&&typeof setTimeout!=="undefined")
   longTimer=setTimeout(()=>dispatch({type:"gesture",kind:"longPress"}),
    gesture.params.longPressMs||450);
  const vd=behaviors(comp).find(b=>b.primitive==="valueDrag");
  if(vd)dispatch({type:"value",point:[downPoint[0]*comp.designSize[0]/size[0],
   downPoint[1]*comp.designSize[1]/size[1]]});
  focusText();};
 const onMove=e=>{if(!downPoint)return;const p=pointOf(e);
  const vd=behaviors(comp).find(b=>b.primitive==="valueDrag");
  if(vd)dispatch({type:"value",point:[p[0]*comp.designSize[0]/size[0],
   p[1]*comp.designSize[1]/size[1]]});
  const sc=behaviors(comp).find(b=>b.primitive==="scroll");
  if(sc)dispatch({type:"scroll",delta:[downPoint[0]-p[0],downPoint[1]-p[1]]});
  downPoint=p;};
 const onUp=e=>{if(longTimer)clearTimeout(longTimer);
  const p=pointOf(e),hit=hitTest(api.library,comp,p,
   {components:api.components,size,state:"normal"});
  state="normal";
  if(hit.hit){dispatch({type:"tap"});
   if(behaviors(comp).some(b=>b.primitive==="select"))
    dispatch({type:"select"});
   const ov=behaviors(comp).find(b=>b.primitive==="overlay");
   if(ov)dispatch({type:bstate[bid(ov)]?.open?"overlayClose":"overlayOpen"});
   if(comp.stateMachine)dispatch({type:"transition",trigger:"toggle"});
   if(opts.onEvent)opts.onEvent({event:hit.event,behavior:"tap",value:true});}
  else{const ov=behaviors(comp).find(b=>b.primitive==="overlay");
   if(ov&&(ov.params?.dismissOnOutside??true)&&bstate[bid(ov)]?.open)
    dispatch({type:"overlayClose"});draw();}
  downPoint=null;};
 const onWheel=e=>{const sc=behaviors(comp).find(b=>b.primitive==="scroll");
  if(sc){if(e.preventDefault)e.preventDefault();
   dispatch({type:"scroll",delta:[e.deltaX||0,e.deltaY||0]});}};
 const onKey=e=>{const k=e.key;
  if(k==="Tab"){if(e.preventDefault)e.preventDefault();
   dispatch({type:e.shiftKey?"focusPrev":"focusNext"});}
  else if(k==="Enter"||k===" "){if(e.preventDefault)e.preventDefault();
   dispatch({type:"tap"});
   if(behaviors(comp).some(b=>b.primitive==="select"))dispatch({type:"select"});
   const ov=behaviors(comp).find(b=>b.primitive==="overlay");
   if(ov)dispatch({type:bstate[bid(ov)]?.open?"overlayClose":"overlayOpen"});
   if(comp.stateMachine)dispatch({type:"transition",trigger:"toggle"});}
  else if(k==="Escape"){const ov=behaviors(comp).find(b=>b.primitive==="overlay");
   if(ov&&bstate[bid(ov)]?.open&&(ov.params?.dismissOnBack??true))
    dispatch({type:"overlayClose"});}
  else if(k.startsWith("Arrow")){const vd=behaviors(comp)
     .find(b=>b.primitive==="valueDrag");
   if(vd){const cur=bstate[bid(vd)].value||0;
    const step=(vd.params?.step||1)*((k==="ArrowRight"||k==="ArrowUp")?1:-1);
    dispatch({type:"value",value:cur+step});}
   else dispatch({type:(k==="ArrowLeft"||k==="ArrowUp")?"focusPrev":"focusNext"});}};
 // hidden textarea bridges IME composition + clipboard (textEdit)
 let textarea=null;
 function focusText(){const te=behaviors(comp).find(b=>prim(b)==="textEdit");
  if(!te||typeof document==="undefined")return;
  if(!textarea){textarea=document.createElement("textarea");
   textarea.style.position="fixed";textarea.style.opacity="0";
   textarea.style.pointerEvents="none";
   textarea.setAttribute("aria-label",announcement(comp,bstate).label);
   document.body.appendChild(textarea);
   let composing=false;
   textarea.addEventListener("compositionstart",()=>{composing=true;
    dispatch({type:"compositionStart",text:""});});
   textarea.addEventListener("compositionupdate",e=>
    dispatch({type:"compositionUpdate",text:e.data||""}));
   textarea.addEventListener("compositionend",e=>{composing=false;
    dispatch({type:"compositionCommit",text:e.data||""});textarea.value="";});
   textarea.addEventListener("input",e=>{if(composing)return;
    if(e.data)dispatch({type:"textInsert",text:e.data});
    else if(e.inputType==="deleteContentBackward")
     dispatch({type:"textDelete",dir:-1});
    textarea.value="";});
   textarea.addEventListener("keydown",e=>{
    if(e.key==="Enter"){e.preventDefault();dispatch({type:"submit"});}
    if(e.key==="Backspace"&&!textarea.value)
     dispatch({type:"textDelete",dir:-1});});}
  textarea.focus();}
 const listeners=[["pointerdown",onDown],["pointermove",onMove],
  ["pointerup",onUp],["wheel",onWheel],["keydown",onKey],
  ["focus",()=>{state="focused";draw();}],
  ["blur",()=>{state="normal";draw();}],
  ["pointerenter",()=>{if(state==="normal"){state="hover";draw();}}],
  ["pointerleave",()=>{if(state==="hover"){state="normal";draw();}}]];
 for(const[name,fn]of listeners)if(canvas.addEventListener)
  canvas.addEventListener(name,fn);
 draw();
 if(opts.autoplay!==false&&(comp.animations||[]).length&&progress===null&&
   !(comp.animations[0].progressBinding))play();
 return{draw,dispatch,play,
  get state(){return state;},set state(v){state=v;draw();},
  get behaviorState(){return bstate;},
  setProperties(p){properties={...properties,...p};draw();},
  setProgress(p){progress=p;draw();},
  destroy(){for(const[name,fn]of listeners)
    if(canvas.removeEventListener)canvas.removeEventListener(name,fn);
   if(raf&&typeof cancelAnimationFrame!=="undefined")cancelAnimationFrame(raf);
   if(textarea&&textarea.remove)textarea.remove();}};}

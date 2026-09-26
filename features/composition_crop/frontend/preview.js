import {constrain,dragBounds} from './geometry.js';

export function preview(context,canvas,after,onChange,lockedRatio){
 const image=new Image();let crop=null,size=null,drag=null,loaded=false;
 const point=e=>{const r=canvas.getBoundingClientRect();return [(e.clientX-r.left)/r.width,(e.clientY-r.top)/r.height];};
 function draw(){
  if(!loaded||!crop)return;
  const scale=Math.min(1,900/image.naturalWidth);canvas.width=Math.round(image.naturalWidth*scale);canvas.height=Math.round(image.naturalHeight*scale);
  const ctx=canvas.getContext('2d'),{x,y,width:w,height:h}=crop,W=canvas.width,H=canvas.height;
  ctx.drawImage(image,0,0,W,H);ctx.fillStyle='#0009';ctx.fillRect(0,0,W,H);ctx.drawImage(image,x*image.naturalWidth,y*image.naturalHeight,w*image.naturalWidth,h*image.naturalHeight,x*W,y*H,w*W,h*H);ctx.strokeStyle='#ccff77';ctx.lineWidth=3;ctx.strokeRect(x*W,y*H,w*W,h*H);ctx.fillStyle='#ccff77';ctx.fillRect((x+w)*W-7,(y+h)*H-7,14,14);
  const s=Math.min(1,450/(image.naturalWidth*w),450/(image.naturalHeight*h));after.width=Math.max(1,Math.round(image.naturalWidth*w*s));after.height=Math.max(1,Math.round(image.naturalHeight*h*s));after.getContext('2d').drawImage(image,x*image.naturalWidth,y*image.naturalHeight,w*image.naturalWidth,h*image.naturalHeight,0,0,after.width,after.height);
 }
 context.scope.on(canvas,'pointerdown',e=>{if(!crop||!loaded)return;const [x,y]=point(e);const resize=Math.hypot((x-crop.x-crop.width)*canvas.clientWidth,(y-crop.y-crop.height)*canvas.clientHeight)<24;if(!resize&&(x<crop.x||x>crop.x+crop.width||y<crop.y||y>crop.y+crop.height))return;drag={point:[x,y],crop:{...crop},resize};canvas.setPointerCapture(e.pointerId);e.preventDefault();});
 context.scope.on(canvas,'pointermove',e=>{if(!drag)return;const [x,y]=point(e);crop=dragBounds(drag.crop,x-drag.point[0],y-drag.point[1],drag.resize,size[0],size[1],lockedRatio());draw();onChange({...crop},false);});
 const end=()=>{if(drag){drag=null;onChange({...crop},true);}};
 context.scope.on(canvas,'pointerup',end);context.scope.on(canvas,'pointercancel',end);
 context.scope.cleanup(()=>{image.onload=null;image.src='';});
 return {load(url,dimensions,value){size=dimensions;crop=value;loaded=false;image.onload=()=>{loaded=true;draw();};image.src=url;},set(value){crop=constrain(value,...size,lockedRatio());draw();return crop;},draw};
}

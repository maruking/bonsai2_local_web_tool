export function constrain(b,width,height,ratio=null){
 let {x,y,width:w,height:h}=b;
 if(![x,y,w,h,width,height].every(Number.isFinite)||width<16||height<16)throw Error('Invalid crop dimensions');
 w=Math.max(16/width,Math.min(1,w));h=Math.max(16/height,Math.min(1,h));
 if(ratio){const r=ratio*height/width;w=Math.max(16/width,16/height*r,Math.min(w,h*r));h=w/r;if(w>1){w=1;h=w/r;}if(h>1){h=1;w=h*r;}}
 return {x:Math.max(0,Math.min(1-w,x)),y:Math.max(0,Math.min(1-h,y)),width:w,height:h};
}

export function dragBounds(start,dx,dy,resize,width,height,ratio){
 return constrain(resize?{...start,width:start.width+dx,height:start.height+dy}:{...start,x:start.x+dx,y:start.y+dy},width,height,ratio);
}

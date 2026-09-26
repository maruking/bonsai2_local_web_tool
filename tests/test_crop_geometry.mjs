import test from 'node:test';
import assert from 'node:assert/strict';
import {constrain,dragBounds} from '../features/composition_crop/frontend/geometry.js';
test('drag stays inside source and preserves pixel aspect ratio',()=>{
 const source={x:.2,y:.1,width:.4,height:.6};const moved=dragBounds(source,2,-3,false,300,400,9/16);
 assert.equal(moved.y,0);assert.ok(moved.x+moved.width<=1);assert.ok(Math.abs(moved.width*300/(moved.height*400)-9/16)<1e-8);
});
test('resize has minimum size, supports free aspect and clamps negative/outside drag',()=>{
 const b=dragBounds({x:.2,y:.2,width:.4,height:.4},-10,-10,true,300,400,null);
 assert.ok(b.width*300>=16);assert.ok(b.height*400>=16);
 const large=constrain({x:-3,y:4,width:9,height:9},300,400,9/16);assert.ok(large.x>=0&&large.y>=0&&large.x+large.width<=1&&large.y+large.height<=1);
 assert.throws(()=>constrain({x:NaN,y:0,width:.5,height:.5},300,400));
});

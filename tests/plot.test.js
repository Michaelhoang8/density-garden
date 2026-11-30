import test from 'node:test';
import assert from 'node:assert/strict';
import { bounds, colorScale } from '../web/plot.js';
test('plot domain handles coincident points without zero divisors',()=>{
  assert.deepEqual(bounds([{x:4,y:2},{x:4,y:2}]),{x0:4,x1:5,y0:2,y1:3});
  assert.throws(()=>bounds([{x:NaN,y:1}]));
});
test('expression scale clamps and keeps zero distinct from detected counts',()=>{
  assert.equal(colorScale(-1,10),colorScale(0,10));
  assert.equal(colorScale(20,10),colorScale(10,10));
  assert.notEqual(colorScale(0,10),colorScale(1,10));
});

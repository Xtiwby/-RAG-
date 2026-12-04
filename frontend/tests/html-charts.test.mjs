import test from 'node:test'
import assert from 'node:assert/strict'
import { extractChartConfigs } from '../src/html-charts.mjs'

test('extracts data, palette and simple options functions without executing scripts', () => {
 const specs=extractChartConfigs(`const dark=matchMedia('dark').matches;
 const color=dark?'white':'black'; const values=[10,20];
 function options(){return {responsive:true,scales:{y:{ticks:{callback:v=>v+'%'}}}}}
 new Chart(document.getElementById('c1'),{type:'bar',data:{labels:['a','b'],datasets:[{data:values,backgroundColor:color}]},options:options()});`)
 assert.equal(specs.length,1)
 assert.deepEqual(specs[0].config.data.datasets[0].data,[10,20])
 assert.equal(specs[0].config.data.datasets[0].backgroundColor,'black')
 assert.equal(specs[0].config.options.scales.y.ticks.callback,undefined)
})
test('does not execute network calls, mutations, property access or injected constructors', () => {
 for(const expression of ['fetch("https://example.invalid")','globalThis.secret','({}).constructor','Function("return 1")()','(()=>{throw 1})()']) {
  assert.deepEqual(extractChartConfigs(`new Chart(document.getElementById('c'),${expression});`),[])
 }
 assert.deepEqual(extractChartConfigs(`new Chart(document.getElementById('c'),{type:'bar',__proto__:{bad:1}});`),[])
})
test('preserves chart data through object spreads and independent definitions', () => {
 const scripts=`function options(){return {responsive:true,scales:{y:{min:0}}}}
 const palette=['red','green'];
 `+Array.from({length:9},(_,i)=>`new Chart(document.getElementById('c${i+1}'),{
 type:'bar',data:{labels:['a','b'],datasets:[{data:[${i},${i+1}],backgroundColor:palette}]},
 options:{...options(),animation:false}});`).join('\n')
 const configs=extractChartConfigs(scripts)
 assert.equal(configs.length,9)
 assert.deepEqual(configs[0].config.data.datasets[0].data,[0,1])
 assert.equal(configs[8].config.options.scales.y.min,0)
})

import { collectEvents } from "./solution";
function eq(a:unknown,b:unknown):void{if(JSON.stringify(a)!==JSON.stringify(b))throw new Error(JSON.stringify(a));}
export async function test_normal():Promise<void> {
  const source=(async function*(){yield 2;yield 0;yield 9;})();eq(await collectEvents(source,new AbortController().signal),[2,0,9]);
}
export async function test_preaborted():Promise<void> {
  const c=new AbortController();c.abort();let called=false;
  const source:AsyncIterable<number>={[Symbol.asyncIterator](){called=true;return {next:async()=>({done:true,value:undefined})};}};
  eq(await collectEvents(source,c.signal),[]);if(called)throw new Error("iterator acquired");
}
export async function test_abort_pending_cleanup():Promise<void> {
  const c=new AbortController();let returned=0;let calls=0;let mark!:()=>void;
  const pending=new Promise<void>(r=>{mark=r;});
  const source:AsyncIterable<number>={[Symbol.asyncIterator](){return {next(){calls++;if(calls===1)return Promise.resolve({done:false,value:7});mark();return new Promise<IteratorResult<number>>(()=>{});},return(){returned++;return Promise.resolve({done:true,value:undefined});}};}};
  const work=collectEvents(source,c.signal);await pending;c.abort();eq(await work,[7]);if(returned!==1||calls!==2)throw new Error("cleanup or calls incorrect");
}
export async function test_failure_propagates():Promise<void> {
  const expected=new Error("broken");const source:AsyncIterable<number>={[Symbol.asyncIterator](){return {next:()=>Promise.reject(expected)};}};
  let seen:unknown;try{await collectEvents(source,new AbortController().signal);}catch(e){seen=e;}if(seen!==expected)throw new Error("original failure lost");
}

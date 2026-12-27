export async function collectEvents(source:AsyncIterable<number>,signal:AbortSignal):Promise<number[]> {
  if(signal.aborted)return [];
  const it=source[Symbol.asyncIterator]();
  const stop=new Promise<null>(r=>signal.addEventListener("abort",()=>r(null),{once:true}));
  while(!signal.aborted){const n=await Promise.race([it.next(),stop]);if(n===null||n.done)break;}
  return [];
}

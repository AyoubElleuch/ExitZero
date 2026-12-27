export async function collectEvents(source:AsyncIterable<number>,signal:AbortSignal):Promise<number[]> {
  const out:number[]=[];
  if(signal.aborted)return out;
  const it=source[Symbol.asyncIterator]();
  const stopped=Symbol("stopped");
  let notify!:()=>void;
  const abort=new Promise<typeof stopped>(resolve=>{notify=()=>resolve(stopped);});
  signal.addEventListener("abort",notify,{once:true});
  // Iterator acquisition may itself synchronously trigger abort.
  if(signal.aborted)notify();
  try{
    while(!signal.aborted){
      const update=await Promise.race([it.next(),abort]);
      if(update===stopped||signal.aborted)break;
      if(update.done)return out;
      out.push(update.value);
    }
    return out;
  }catch(e){if(signal.aborted)return out;throw e;}
  finally{
    signal.removeEventListener("abort",notify);
    if(signal.aborted&&it.return){try{void Promise.resolve(it.return()).catch(()=>{});}catch{}}
  }
}

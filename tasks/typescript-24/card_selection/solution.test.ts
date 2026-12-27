import {Card,selectCards} from "./solution";
function eq(a:unknown,b:unknown):void{if(JSON.stringify(a)!==JSON.stringify(b))throw new Error(JSON.stringify(a));}
const c=(id:string,title:string,status:string,priority:number):Card=>({id,title,status,priority});
export function test_query():void{const inCards=[c("a","Hello World","ready",1),c("b","other","ready",2)];eq(selectCards(inCards," WORLD ").map(x=>x.id),["a"]);}
export function test_status():void{const inCards=[c("a","x","",1),c("b","x","ready",1),c("c","x","Ready",1)];eq(selectCards(inCards,"","").map(x=>x.id),["a"]);eq(selectCards(inCards,"","ready").map(x=>x.id),["b"]);}
export function test_priority_and_ties():void{const data=[c("z","z","r",1),c("b","first","r",5),c("A","second","r",5),c("b","third","r",5)];eq(selectCards(data,"").map(x=>x.title),["second","first","third","z"]);}
export function test_isolation():void{const data=[c("b","two","r",1),c("a","one","r",2)];const out=selectCards(data,"");out[0].title="changed";eq(data,[c("b","two","r",1),c("a","one","r",2)]);}

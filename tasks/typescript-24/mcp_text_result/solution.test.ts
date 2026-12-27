import {formatResult} from "./solution";
function eq(a:string,b:string):void {if(a!==b)throw new Error(JSON.stringify(a));}
export function test_text_order():void {eq(formatResult({content:[{type:"text",text:" first "},{type:"text",text:"second\nline"}]}),"first\nsecond\nline");}
export function test_non_text_ignored():void {eq(formatResult({content:[null,5,"value",{type:"image",text:"secret"},{type:"text",text:42},{type:"text",text:"   "},{type:"text",text:"ok",extra:"never show"}]}),"ok");}
export function test_error():void {eq(formatResult({isError:true,content:[{type:"text",text:"failure"},{type:"text",text:"details"}]}),"Error: failure\ndetails");}
export function test_empty():void {eq(formatResult({}),"No textual result.");eq(formatResult({content:[{type:"resource",uri:"private"}]}),"No textual result.");eq(formatResult({isError:true,content:[]}),"Tool failed.");}

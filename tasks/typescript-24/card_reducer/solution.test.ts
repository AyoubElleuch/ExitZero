import { reduceCards, Card } from "./solution";
function eq(actual:unknown,expected:unknown):void {if(JSON.stringify(actual)!==JSON.stringify(expected))throw new Error(JSON.stringify(actual));}
export function test_add_and_order():void {
  const cards:Card[]=[{id:"old",status:"active"}];eq(reduceCards(cards,{kind:"add",id:"new"}),[{id:"old",status:"active"},{id:"new",status:"ready"}]);
}
export function test_duplicate_and_empty():void {
  const cards:Card[]=[{id:"A",status:"done"}];eq(reduceCards(cards,{kind:"add",id:"A"}),cards);eq(reduceCards(cards,{kind:"add",id:""}),cards);
}
export function test_transition():void {
  const cards:Card[]=[{id:"x",status:"ready"}];const a=reduceCards(cards,{kind:"advance",id:"x"});const b=reduceCards(a,{kind:"advance",id:"x"});eq(a,[{id:"x",status:"active"}]);eq(b,[{id:"x",status:"done"}]);eq(reduceCards(b,{kind:"advance",id:"x"}),b);
}
export function test_immutable_unknown():void {
  const cards:Card[]=[{id:"x",status:"active"}];const out=reduceCards(cards,{kind:"advance",id:"X"});if(out===cards||out[0]===cards[0])throw new Error("input aliased");out[0].status="done";eq(cards,[{id:"x",status:"active"}]);
}

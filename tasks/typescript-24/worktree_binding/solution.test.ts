import { resolveWorktree, Binding } from "./solution";
function eq(a:unknown,b:unknown):void{if(a!==b)throw new Error(String(a));}
export function test_scope():void {
  const entries:Binding[]=[{repository:"a",branch:"fix",path:"/one"},{repository:"b",branch:"fix",path:"/two"},{repository:"a",branch:"main",path:"/three"}];
  eq(resolveWorktree("b","fix",entries),"/two");
}
export function test_ambiguous():void {
  const e={repository:"a",branch:"fix",path:"/same"};eq(resolveWorktree("a","fix",[e,{...e}]),null);eq(resolveWorktree("a","fix",[e,{...e,path:"/other"}]),null);
}
export function test_exact_case():void {
  const e=[{repository:"Repo",branch:"Fix",path:"path with space"}];eq(resolveWorktree("repo","Fix",e),null);eq(resolveWorktree("Repo","fix",e),null);eq(resolveWorktree("Repo","Fix",e),"path with space");
}
export function test_invalid_or_missing():void {
  eq(resolveWorktree("","fix",[{repository:"",branch:"fix",path:"/bad"}]),null);eq(resolveWorktree("a","fix",[{repository:"a",branch:"fix",path:""}]),null);eq(resolveWorktree("a","fix",[]),null);
}

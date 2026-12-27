export type Binding = { repository:string;branch:string;path:string };
export function resolveWorktree(repository:string,branch:string,entries:readonly Binding[]):string|null {
  if(!repository||!branch)return null;
  const matches=entries.filter(e=>e.repository===repository&&e.branch===branch);
  return matches.length===1&&matches[0].path!==""?matches[0].path:null;
}

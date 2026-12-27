export type Binding = { repository:string;branch:string;path:string };
export function resolveWorktree(repository:string,branch:string,entries:readonly Binding[]):string|null {return entries.find(e=>e.branch===branch)?.path??null;}

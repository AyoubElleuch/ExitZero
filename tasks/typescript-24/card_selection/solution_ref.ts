export type Card={id:string;title:string;status:string;priority:number};
export function selectCards(cards:readonly Card[],query:string,status?:string):Card[]{
  const term=query.trim().toLowerCase();
  return cards.filter(c=>c.title.toLowerCase().includes(term)&&(status===undefined||c.status===status)).map(c=>({...c})).sort((a,b)=>b.priority-a.priority||(a.id<b.id?-1:a.id>b.id?1:0));
}

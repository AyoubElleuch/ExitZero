export type Card={id:string;title:string;status:string;priority:number};
export function selectCards(cards:readonly Card[],query:string,status?:string):Card[]{return [...cards];}

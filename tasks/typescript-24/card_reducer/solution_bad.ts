export type Status = "ready" | "active" | "done";
export type Card = { id: string; status: Status };
export type Event = { kind: "add"; id: string } | { kind: "advance"; id: string };
export function reduceCards(cards: readonly Card[],event:Event):Card[]{return [];}

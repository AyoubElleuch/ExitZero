export type Status = "ready" | "active" | "done";
export type Card = { id: string; status: Status };
export type Event = { kind: "add"; id: string } | { kind: "advance"; id: string };
export function reduceCards(cards: readonly Card[], event: Event): Card[] {
  const out=cards.map(c=>({...c}));
  const card=out.find(c=>c.id===event.id);
  if(event.kind==="add"&&event.id!==""&&!card) out.push({id:event.id,status:"ready"});
  if(event.kind==="advance"&&card) {if(card.status==="ready")card.status="active";else if(card.status==="active")card.status="done";}
  return out;
}

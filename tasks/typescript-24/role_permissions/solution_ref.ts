export function can(role:string,action:string,isOwner:boolean):boolean{
  if(!["read","edit","approve","delete"].includes(action))return false;
  switch(role){case "admin":return true;case "viewer":return action==="read";case "developer":return action==="read"||(action==="edit"&&isOwner);case "reviewer":return action==="read"||(action==="approve"&&!isOwner);default:return false;}
}

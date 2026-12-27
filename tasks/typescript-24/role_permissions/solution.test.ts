import {can} from "./solution";
function eq(a:boolean,b:boolean):void{if(a!==b)throw new Error("permission mismatch");}
export function test_viewer():void {eq(can("viewer","read",false),true);eq(can("viewer","edit",true),false);eq(can("viewer","approve",false),false);}
export function test_developer():void {eq(can("developer","edit",true),true);eq(can("developer","edit",false),false);eq(can("developer","approve",false),false);eq(can("developer","read",false),true);}
export function test_reviewer():void {eq(can("reviewer","approve",false),true);eq(can("reviewer","approve",true),false);eq(can("reviewer","edit",true),false);}
export function test_admin_unknown():void {for(const a of ["read","edit","approve","delete"])eq(can("admin",a,false),true);eq(can("admin","unknown",true),false);eq(can("Admin","read",true),false);eq(can("stranger","read",true),false);}

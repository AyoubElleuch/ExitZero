export type ToolResult={isError?:boolean;content?:readonly unknown[]};
export function formatResult(result:ToolResult):string{
  const parts:string[]=[];
  for(const entry of result.content??[]){if(typeof entry!=="object"||entry===null)continue;const item=entry as Record<string,unknown>;if(item.type==="text"&&typeof item.text==="string"&&item.text.trim())parts.push(item.text.trim());}
  if(!parts.length)return result.isError?"Tool failed.":"No textual result.";
  return (result.isError?"Error: ":"")+parts.join("\n");
}

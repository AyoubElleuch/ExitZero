export type ToolResult={isError?:boolean;content?:readonly unknown[]};
export function formatResult(result:ToolResult):string {return JSON.stringify(result.content??[]);}

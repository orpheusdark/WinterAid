export type CommandBody=Record<string,string|number|boolean|string[]>;
export type Command=(name:string,body:CommandBody)=>Promise<boolean|undefined>;
export type Api=<T>(path:string,method?:string,body?:CommandBody,key?:string)=>Promise<T>;
export type Category={id:string;name:string;group:string;unit:string;active:boolean};
export type Pledge={id:string;centerId:string;sku:string;pledged:number;accepted:number;status:string;title?:string;description?:string;condition?:string;photos?:string[];reservedQty?:number;inTransitQty?:number;deliveredQty?:number;tracking?:{id:string;status:string;quantity:number;shelterName:string}[]};
export type Need={id:string;sku:string;priority:string;need:number;shelterName:string;address:string};
export type Notice={id:string;kind:string;text:string;createdAt:number;quantity:number};
export type SupportRequest={id:string;memberName:string;name:string;email:string;phone:string;reason:string;status:string};

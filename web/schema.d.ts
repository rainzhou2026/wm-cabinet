// JSON 文件结构，所有尺寸使用 mm，原点为左上。XY 对应关门后的同一正视坐标，Z 从背板向柜门递增。
export type Face = "panel"|"door"|"field"
export type Kind = "rail"|"duct"|"board"|"drive"|"power"|"terminal"|"lamp"|"motor"|"custom"
export type Pin = {id:string,no:string,layer:string,side:string,role:string,x:number,y:number,capacity:number|null,direction:string,source:string}
export type Device = {
  id:string, tag:string,kind:Kind,name:string,model:string,brand:string,order:string,supplier:string,face:Face,
  x:number,y:number,w:number,h:number,d:number,rotation:0|90|180|270,
  mount:string,holes:{x:number,y:number,d:number}[],cutout:null|{x:number,y:number,w:number,h:number},pins:Pin[],
  circuit:string,version:string,source:string,confirmed:boolean,macro:string,macro3d:string,modelFile:string,photoFile?:string,catalogId?:string,
  disabled?:boolean,boundary?:boolean,viewSlot?:string,passive?:boolean
}
export type Wire = {id:string,no:string,from:string,to:string,signal:string,color:string,area:number|null,material:string,bundle:string,cable:string,core:string,note:string,stage:string,
  group?:string,outerDiameter?:number|null,fieldLength?:number|null,extraA:number|null,extraB:number|null,slack:number|null,included:boolean,confirmed:boolean,locked:boolean,via:string[],lockPath:string[]}
export type Point={x:number,y:number,face:Face}
export type Project={schemaVersion:1,id:string,number:string,cabinet:string,title:string,revision:string,parent:string,date:string,status:string,units:"mm",
  panel:{w:number,h:number},door:{w:number,h:number,mode?:"single"|"double",split?:number|null},depth:number,hinge:{y:number,length:number,rightY?:number|null,rightLength?:number|null},entry:{x:number,y:number},
  scope?:string,checks?:string,doorHeader?:number,criteria?:{supply:number,budget?:number,di?:number,do?:number,cpu?:string},
  selectionNotes?:Record<string,[string,string]>,
  manualResults?:{model:string,status:string,verified:boolean,fit?:string,reason?:string,source?:string,url?:string,evidence?:string,facts?:Record<string,number>}[],
  requirement?:string,stock?:string,bridges?:{ids:string[],label:string,order:string}[],
  extras?:{tag:string,brand:string,order:string,model:string,name:string,qty:number,unit:string,supplier:string,note:string}[],
  fixture?:string,devices:Device[],wires:Wire[],feedback:{object:string,text:string,state:string}[],library:Device[],rules:object,reviewer:string}
export type Issue={id:string,level:"冲突"|"待核实"|"建议",reason:string,basis:string,related:string[]}
export type Analysis={
  routes:Record<string,{points:Point[],front?:Point[],path:string[],length:number|null,cut:number|null,reason:string,type:string}>,
  overview?:{w:number,h:number,areas:{x:number,y:number,w:number,h:number,label:string}[],
    items:{id:string,x:number,y:number,w:number,h:number,mode:"part"|"face",tag:string}[],
    routes:Record<string,Point[]>,bridges:{x1:number,x2:number,y:number,label:string}[]},
  issues:Issue[],changes:{id:string,label:string,field:string,old:string,new:string}[]
}
// 设备旋转以外接矩形左上为定位点，90°顺时针时坐标变为 (h-y,x) 且占宽 h 高 w。端点 x,y 以未旋转器件左上为原点。
// wire.from / to 为全局唯一 pin.id；type 取 柜内线、过门线、现场线；供货方 甲供、厂购、现场自备；status 草稿 或 正式。
// 导轨和线槽沿长边的中线。field 为现场接口，不在柜内。设备 mounted 在 panel z=0 或 door z=depth 处。
// modelFile / macro / macro3d 均为相对路径。对象属性中空字符串或 null 表示待核实。

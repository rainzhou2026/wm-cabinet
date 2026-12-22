// 从目标矩形反投影到照片中的平面。角点从左上开始顺时针排列。
function homography([[x0,y0],[x1,y1],[x2,y2],[x3,y3]],width,height) {
  const ux=x1-x2, uy=y1-y2, vx=x3-x2, vy=y3-y2
  const dx=x0-x1+x2-x3, dy=y0-y1+y2-y3
  const det=ux*vy-uy*vx
  const g=(dx*vy-dy*vx)/det, h=(ux*dy-uy*dx)/det
  return [
    (x1*(1+g)-x0)/width, (x3*(1+h)-x0)/height, x0,
    (y1*(1+g)-y0)/width, (y3*(1+h)-y0)/height, y0,
    g/width, h/height
  ]
}

// 每张贴图只在载入时生成一次。直接在像素中心采样，避免三角网格的抗锯齿缝隙。
export function projectFront(ctx,img,panes) {
  const {width,height}=ctx.canvas
  const source=document.createElement('canvas')
  const w=source.width=img.naturalWidth||img.width
  const h=source.height=img.naturalHeight||img.height
  const read=source.getContext('2d',{willReadFrequently:true})
  read.drawImage(img,0,0)
  const pixels=read.getImageData(0,0,w,h).data
  const result=ctx.createImageData(width,height)
  const out=result.data
  for (const {quad,span} of panes) {
    // 相邻两层共用同一个整数边界，首行包含、末行不包含。
    const top=Math.round(span[0]*height), bottom=Math.round(span[1]*height)
    if (bottom<=top) continue
    const [a,b,c,d,e,f,g,k]=homography(quad,width,bottom-top)
    let offset=top*width*4
    for (let row=top;row<bottom;row++) {
      const v=row-top+.5
      let tx=a*.5+b*v+c, ty=d*.5+e*v+f, scale=g*.5+k*v+1
      for (let col=0;col<width;col++,tx+=a,ty+=d,scale+=g) {
        const x=Math.max(0,Math.min(w-1,tx/scale-.5))
        const y=Math.max(0,Math.min(h-1,ty/scale-.5))
        const ix=Math.floor(x), iy=Math.floor(y), fx=x-ix, fy=y-iy
        const tl=(iy*w+ix)*4, tr=ix+1<w?tl+4:tl
        const stride=iy+1<h?w*4:0
        const bl=tl+stride, br=tr+stride
        const ul=(1-fx)*(1-fy), ur=fx*(1-fy), ll=(1-fx)*fy, lr=fx*fy
        for (let i=0;i<4;i++) {
          out[offset++]=pixels[tl+i]*ul+pixels[tr+i]*ur+pixels[bl+i]*ll+pixels[br+i]*lr
        }
      }
    }
  }
  ctx.putImageData(result,0,0)
}

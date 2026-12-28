"""Hoja de contacto del motor de partsFX: python.exe sheet.py <salida.png> <foto>..."""
import sys,os,time,cv2,numpy as np
d=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','..','builds','partsFX'); sys.path.insert(0,d)
import engine as E
raw=open(os.path.join(d,'parts16.bin'),'rb').read()
C=np.array([[30,30,30],[255,60,60],[250,210,60],[60,200,90],[70,120,255],[230,80,230],[0,255,255],[255,255,255],[255,140,0],[160,0,60]],np.float32)
cells=[]
for f in sys.argv[2:]:
    im=cv2.imdecode(np.fromfile(f,np.uint8),1)[...,::-1]; t=time.time()
    m,fs=E.analyse(raw,np.dstack([im,np.full(im.shape[:2],255,np.uint8)])); t=time.time()-t
    print(os.path.basename(f)[:10],im.shape[:2],'caras',len(fs),'%.2fs'%t,'suma',m.astype(int).sum(2).min(),m.astype(int).sum(2).max(),flush=True)
    h,w=m.shape[:2]; im=cv2.resize(im,(w,h)); c=(m[...,:10].astype(np.float32)/255)@C
    c=(c*.72+im*.28).clip(0,255).astype(np.uint8); H=420; cells.append(cv2.resize(np.hstack([im,c]),(int(2*w*H/h),H),interpolation=cv2.INTER_AREA))
W=max(c.shape[1] for c in cells); cells=[np.pad(c,((0,0),(0,W-c.shape[1]),(0,0))) for c in cells]; n=3
while len(cells)%n: cells.append(cells[0]*0)
cv2.imwrite(sys.argv[1],np.vstack([np.hstack(cells[i:i+n]) for i in range(0,len(cells),n)])[...,::-1])

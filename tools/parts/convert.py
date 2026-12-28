"""Pasa selfie_multiclass_256x256.tflite a un .onnx que cv2.dnn sí carga:  python.exe convert.py <tflite> <salida.onnx>
Necesita flatbuffers (pip install flatbuffers), en el Python o en tools/cutout/pylibs."""
import sys, os, struct
here=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[os.path.join(here,'..','cutout','pylibs'),here]
import numpy as np, tfl
from flatbuffers import number_types as N
def vi(v):
    v&=(1<<64)-1; o=b''
    while v>127: o+=bytes([v&127|128]); v>>=7
    return o+bytes([v])
I=lambda n,v: vi(n<<3)+vi(v)
B=lambda n,b: vi(n<<3|2)+vi(len(b))+b
S=lambda n,s: B(n,s.encode())
def attr(k,v):
    a=S(1,k)
    if isinstance(v,float): a+=vi(2<<3|5)+struct.pack('<f',v)+I(20,1)
    elif isinstance(v,int): a+=I(3,v)+I(20,2)
    elif isinstance(v,str): a+=S(4,v)+I(20,3)
    else: a+=b''.join(I(8,int(x)) for x in v)+I(20,7)
    return B(5,a)
nodes=[];inits=[];cnt=[0]
def node(op,ins,out=None,**kw):
    if out is None: cnt[0]+=1; out='x%d'%cnt[0]
    nodes.append(B(1,b''.join(S(1,x) for x in ins)+S(2,out)+S(3,'n%d'%len(nodes))+S(4,op)+b''.join(attr(k,v) for k,v in kw.items()))); return out
def const(a):
    a=np.ascontiguousarray(a); cnt[0]+=1; n='c%d'%cnt[0]
    inits.append(B(5,b''.join(I(1,d) for d in a.shape)+I(2,{'float32':1,'int64':7}[a.dtype.name])+S(8,n)+B(9,a.tobytes()))); return n
def info(n,sh): return S(1,n)+B(2,B(1,I(1,1)+B(2,b''.join(B(1,I(1,d)) for d in sh))))
ts,ops,gi,go=tfl.load(sys.argv[1]); name={gi[0]:'input'}      # nombre -> tensor en NCHW
nchw=lambda s:[s[0],s[3],s[1],s[2]]
sc=tfl.scal; b8=N.Int8Flags; i32=N.Int32Flags
def act(x,a):
    if a==0: return x
    if a==1: return node('Relu',[x])
    if a==3: return node('Clip',[x,const(np.array(0,np.float32)),const(np.array(6,np.float32))])
    raise Exception('act %d'%a)
def get(k):
    if k in name: return name[k]
    d=ts[k]['data'].astype(np.float32); d=d.reshape((1,)*(4-d.ndim)+d.shape).transpose(0,3,1,2); name[k]=const(d); return name[k]
seen=set()
for x in ops:
    op,i,o,opt=x['op'],x['i'],x['o'][0],x['opt']; osh=ts[o]['shape']
    if op in('CONV_2D','DEPTHWISE_CONV_2D'):
        dw=op[0]=='D'; w=ts[i[1]]['data']; ish=ts[i[0]]['shape']
        sw,sh=sc(opt,1,i32),sc(opt,2,i32); a=sc(opt,4 if dw else 3,b8); dl=(sc(opt,6 if dw else 5,i32,1),sc(opt,5 if dw else 4,i32,1))
        w=w.transpose(3,0,1,2) if dw else w.transpose(0,3,1,2); k=w.shape[2:]; y=name[i[0]]; p=[0]*4
        if sc(opt,0,b8)==0:
            t=[max((osh[1+q]-1)*(sh,sw)[q]+(k[q]-1)*dl[q]+1-ish[1+q],0) for q in(0,1)]; p=[t[0]//2,t[1]//2,t[0]-t[0]//2,t[1]-t[1]//2]
        if p[:2]!=p[2:]: y=node('Pad',[y,const(np.array([0,0,p[0],p[1],0,0,p[2],p[3]],np.int64))],mode='constant'); p=[0]*4
        y=node('Conv',[y,const(w)]+([const(ts[i[2]]['data'])] if len(i)>2 and i[2]>=0 else []),kernel_shape=k,strides=[sh,sw],pads=p,dilations=dl,group=ish[3] if dw else 1); y=act(y,a)
        seen.add((op,k,p==[0]*4,a,(sh,sw),dl))
    elif op in('ADD','MUL'): y=act(node(op.capitalize(),[get(i[0]),get(i[1])]),sc(opt,0,b8))
    elif op=='RESHAPE': y=node('Transpose',[node('Reshape',[node('Transpose',[name[i[0]]],perm=[0,2,3,1]),const(np.array(osh,np.int64))])],perm=[0,3,1,2])
    elif op=='TRANSPOSE':
        p=ts[i[1]]['data'].tolist(); f=[0,2,3,1]; q=[f[k] for k in p]; y=node('Transpose',[name[i[0]]],perm=[q[0],q[3],q[1],q[2]])
    elif op=='SOFTMAX': assert sc(opt,0,N.Float32Flags)==1; y=node('Softmax',[name[i[0]]],axis=1)
    elif op=='SUM':
        ax=np.atleast_1d(ts[i[1]]['data']).tolist(); assert sc(opt,0,N.BoolFlags) and [q%4 for q in ax]==[2],ax
        y=node('ReduceSum',[name[i[0]],const(np.array([3],np.int64))],keepdims=1)
    elif op in('RESIZE_BILINEAR','97'):
        ne=op=='97'; al,hp=(sc(opt,0 if ne else 2,N.BoolFlags),sc(opt,1 if ne else 3,N.BoolFlags)); seen.add((op,al,hp))
        m='asymmetric' if ne else 'align_corners' if al else 'half_pixel' if hp else 'asymmetric'   # nearest x2: misma cuenta, y cv2 solo acierta asi
        kw=dict(mode='nearest',nearest_mode='floor') if ne else dict(mode='linear')
        y=node('Resize',[name[i[0]],'','',const(np.array(nchw(osh),np.int64))],coordinate_transformation_mode=m,**kw)
    elif op=='TRANSPOSE_CONV':
        w=ts[i[1]]['data'].transpose(3,0,1,2); st=[sc(opt,2,i32),sc(opt,1,i32)]; seen.add((op,w.shape,tuple(st),sc(opt,3,b8)))
        assert st==list(w.shape[2:])
        y=act(node('ConvTranspose',[name[i[2]],const(w),const(ts[i[3]]['data'])],kernel_shape=w.shape[2:],strides=st,pads=[0]*4),sc(opt,3,b8))
    else: raise Exception(op)
    name[o]=y
out=node('Identity',[name[go[0]]],out='output')
g=b''.join(nodes)+S(2,'seg')+b''.join(inits)+B(11,info('input',[1,3,256,256]))+B(12,info('output',[1,6,256,256]))
open(sys.argv[2],'wb').write(I(1,8)+B(7,g)+B(8,S(1,'')+I(2,13)))
print(*sorted(seen,key=str),sep='\n'); print(os.path.getsize(sys.argv[2]))

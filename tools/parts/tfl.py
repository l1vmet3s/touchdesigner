"""Lector mínimo de .tflite (solo flatbuffers + numpy)."""
import numpy as np, flatbuffers
from flatbuffers.table import Table
from flatbuffers import number_types as N, encode
T={0:np.float32,1:np.float16,2:np.int32,3:np.uint8,4:np.int64,6:np.bool_,9:np.int8}
OPN={0:'ADD',1:'AVERAGE_POOL_2D',2:'CONCATENATION',3:'CONV_2D',4:'DEPTHWISE_CONV_2D',6:'DEQUANTIZE',9:'FULLY_CONNECTED',14:'LOGISTIC',17:'MAX_POOL_2D',18:'MUL',19:'RELU',21:'RELU6',22:'RESHAPE',23:'RESIZE_BILINEAR',25:'SOFTMAX',34:'PAD',39:'TRANSPOSE',40:'MEAN',41:'SUB',42:'DIV',45:'STRIDED_SLICE',47:'EXP',49:'SPLIT',65:'SLICE',67:'TRANSPOSE_CONV',74:'SUM',75:'SQRT',76:'RSQRT',99:'SQUARED_DIFFERENCE',117:'HARD_SWISH',126:'BATCH_MATMUL',150:'GELU'}
def off(t,i): return t.Offset(4+2*i)
def scal(t,i,ty,d=0):
    o=off(t,i); return t.Get(ty,t.Pos+o) if o else d
def sub(t,i):
    o=off(t,i); return Table(t.Bytes,t.Indirect(t.Pos+o)) if o else None
def tabs(t,i):
    o=off(t,i)
    if not o: return []
    v=t.Vector(o); return [Table(t.Bytes,t.Indirect(v+4*k)) for k in range(t.VectorLen(o))]
def vec(t,i,ty=np.int32):
    o=off(t,i)
    if not o: return np.zeros(0,ty)
    return np.frombuffer(t.Bytes,ty,t.VectorLen(o),t.Vector(o))
def load(p):
    b=bytearray(open(p,'rb').read()); m=Table(b,encode.Get(N.UOffsetTFlags.packer_type,b,0))
    codes=[max(scal(c,0,N.Int8Flags),scal(c,3,N.Int32Flags)) for c in tabs(m,1)]
    custom=[(c.String(c.Pos+off(c,1)).decode() if off(c,1) else '') for c in tabs(m,1)]
    g=tabs(m,2)[0]; bufs=tabs(m,4); ts=[]
    for t in tabs(g,0):
        ty=T[scal(t,1,N.Int8Flags)]; sh=vec(t,0); d=vec(bufs[scal(t,2,N.Uint32Flags)],0,np.uint8); q=sub(t,4)
        ts.append(dict(name=t.String(t.Pos+off(t,3)).decode(),shape=list(map(int,sh)),type=ty,data=np.frombuffer(d.tobytes(),ty).reshape(sh) if len(d) else None,quant=bool(q and len(vec(q,2)))))
    ops=[dict(op=OPN.get(codes[scal(o,0,N.Uint32Flags)],str(codes[scal(o,0,N.Uint32Flags)])+custom[scal(o,0,N.Uint32Flags)]),i=vec(o,1).tolist(),o=vec(o,2).tolist(),opt=sub(o,4)) for o in tabs(g,3)]
    return ts,ops,vec(g,1).tolist(),vec(g,2).tolist()
if __name__=='__main__':
    import sys,collections
    ts,ops,i,o=load(sys.argv[1]); print(collections.Counter(x['op'] for x in ops)); print([ts[k]['shape'] for k in i+o])
    for x in ops: print(x['op'],[(ts[k]['shape'],ts[k]['type'].__name__,'C' if ts[k]['data'] is not None else '') for k in x['i'] if k>=0],'->',[ts[k]['shape'] for k in x['o']])

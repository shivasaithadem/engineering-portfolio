# Simulated 8x8 capacitive mat data + heatmap. Run: pip install numpy pandas matplotlib && python capacitive_mat_sim.py
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
rng = np.random.default_rng(7)
R=C=8; FS=50; DUR=1.6; N=int(FS*DUR)
t=np.arange(N)/FS
yy,xx=np.mgrid[0:R,0:C]  # row 0 = toe end, row 7 = heel end
def blob(r,c,sr,sc,a): return a*np.exp(-(((yy-r)/sr)**2+((xx-c)/sc)**2))
heel=lambda a: blob(6.0,3.5,1.0,1.1,a)
mid =lambda a: blob(4.0,4.3,1.0,0.8,a)
ball=lambda a: blob(2.0,3.6,1.1,1.8,a)
toes=lambda a: blob(0.4,3.4,0.7,1.8,a)
def smooth(x,a,b,w=0.08): return 1/(1+np.exp(-(x-a)/w))*(1-1/(1+np.exp(-(x-b)/w)))
frames=[];phase=[]
for ti in t:
    h = smooth(ti,0.10,1.00)*(0.5+0.5*smooth(ti,0.20,1.0)) # heel strike then settle
    h = np.where(ti<0.30, h*1.25, h)
    m = smooth(ti,0.30,1.05)*0.8
    b = smooth(ti,0.35,1.45)*(0.75+0.35*smooth(ti,0.95,1.45))
    to= smooth(ti,0.45,1.50)*0.7
    d = heel(h)+mid(m)+ball(b)+toes(to)
    d = d*400
    frames.append(1000+d)
    phase.append("Heel contact" if ti<0.30 else "Foot flat" if ti<0.70 else "Foot flat (alt view)" if ti<1.00 else "Heel raised")
F=np.array(frames)+rng.normal(0,4,(N,R,C))
F=np.round(F).astype(int)
cols=[f"r{r}c{c}" for r in range(R) for c in range(C)]
df=pd.DataFrame(F.reshape(N,-1),columns=cols)
df.insert(0,"phase",phase); df.insert(0,"timestamp_ms",(t*1000).astype(int)); df.insert(0,"frame",range(N))
df.to_csv("capacitive_mat_data.csv",index=False)
base=1000
dl=F-base
picks=[("Heel contact",0.20),("Foot flat",0.50),("Foot flat, alternate view",0.85),("Heel raised",1.30)]
fig,ax=plt.subplots(2,3,figsize=(15,8.5))
vmax=dl.max()
for a,(name,tt) in zip([ax[0,0],ax[0,1],ax[1,0],ax[1,1]],picks):
    i=int(tt*FS); im=a.imshow(dl[i],cmap="inferno",vmin=0,vmax=vmax,interpolation="bicubic")
    a.set_title(f"{name}  (t={int(tt*1000)} ms)"); a.set_xticks(range(C)); a.set_yticks(range(R))
    a.set_xlabel("column"); a.set_ylabel("row (0=toe, 7=heel)")
fig.colorbar(im,ax=[ax[0,0],ax[0,1],ax[1,0],ax[1,1]],label="ΔCapacitance (counts)",shrink=.8)
a=ax[0,2]; a.axis("off"); a.text(0,0.5,f"Simulated data\n8x8 mux-scanned grid\nSampling: {FS} Hz ({1000//FS} ms/frame)\nBaseline ≈ {base} counts\nNoise σ ≈ 4 counts",fontsize=12,va="center")
a=ax[1,2]; tot=dl.sum(axis=(1,2)); a.plot(t*1000,tot); a.set_title("Total ΔCapacitance vs time")
for x in (300,700,1000): a.axvline(x,color="gray",ls="--",lw=.8)
a.set_xlabel("ms"); a.set_ylabel("sum of counts")
plt.savefig("capacitive_mat_heatmap.png",dpi=130,bbox_inches="tight")
print(df.shape); print(df.iloc[[0,10,25,45,65],:8])

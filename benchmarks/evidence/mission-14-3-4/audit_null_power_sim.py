import json,random,math,statistics as st
d=json.load(open('benchmarks/evidence/mission-14-3-3/tier1.json'));S=d['sessions']
arm=[s['arm'] for s in S]; y=[round(s['reading']['five']*100) for s in S]
nA=0;nG=0;cum=[]
for x in arm:
    nA+=x=='A';nG+=x=='G';cum.append((nA,nG))
res=[]
N=400
for ia in range(N+1):
    a=0.45+0.2*ia/N
    for ig in range(N+1):
        g=0.30+0.2*ig/N
        lo=max(y[i]-(a*cum[i][0]+g*cum[i][1]) for i in range(51));hi=min(y[i]+1-(a*cum[i][0]+g*cum[i][1]) for i in range(51))
        if lo<hi:res.append((a,g))
print(len(res),min(a for a,g in res),max(a for a,g in res),min(g for a,g in res),max(g for a,g in res),min(1-g/a for a,g in res),max(1-g/a for a,g in res))
# Monte Carlo: per-session CV, quantization, block analysis
order=list("AGGAAGGAAG")
t975=2.776
def sim(ra,rg,cv,rng):
    c=rng.random()  # fractional start
    pos=[];tot=c;pre=c
    # session list: warmup A then blocks
    arms=['A']+[o for o in order for _ in range(5)]
    rd=[]
    for x in arms:
        r=(ra if x=='A' else rg)*max(0,rng.gauss(1,cv));tot+=r;rd.append(math.floor(tot))
    base=rd[0];pts={'A':[],'G':[]}
    for b,o in enumerate(order):
        e=rd[5*(b+1)];s=rd[5*b];pts[o].append((e-s)/5)
    return pts
def verdict(p):
    A,G=p['A'],p['G'];diff=[g-a for a,g in zip(A,G)] # pairing not used in analysis; Welch
    ma,mg=st.mean(A),st.mean(G);va,vg=st.variance(A),st.variance(G)
    se=math.sqrt(va/5+vg/5)
    if se==0: return 'neg' if mg<ma else 'none'
    # welch df
    df=(va/5+vg/5)**2/((va/5)**2/4+(vg/5)**2/4) if va+vg>0 else 4
    tt={1:12.7,2:4.30,3:3.18,4:2.78,5:2.57,6:2.45,7:2.36,8:2.31}.get(round(df),2.2)
    return 'save' if (mg-ma)+tt*se<0 else ('more' if (mg-ma)-tt*se>0 else 'inc')
rng=random.Random(1)
for name,ra,rg in(('null',.48,.48),('effect28',.56,.40),('effect15',.56,.476)):
  for cv in(0.0,0.35,0.6):
    c={}
    for _ in range(20000):
        v=verdict(sim(ra,rg,cv,rng));c[v]=c.get(v,0)+1
    print(name,cv,{k:round(n/20000,3) for k,n in c.items()})

import json,math,itertools
d=json.load(open('benchmarks/evidence/mission-14-3-3/tier1.json'));S=d['sessions']
arm=[s['arm'] for s in S]
def feas(key,amax,steps=121):
    y=[round(s['reading'][key]*100) for s in S]
    ok=[]
    # model: y_i = floor(u + a*nA_i + g*nG_i), u in [0,1) ; session1 (A) counted: reading after it
    nA=nG=0;cum=[]
    for x in arm:
        if x=='A':nA+=1
        else:nG+=1
        cum.append((nA,nG))
    # u absorbs initial level (y0 real offset): y_i = floor(c + a nA + g nG), c real
    res=[]
    for ia in range(steps):
        a=amax*ia/(steps-1)
        for ig in range(steps):
            g=amax*ig/(steps-1)
            # feasible c interval: y_i <= c+t_i < y_i+1
            lo=max(y[i]-(a*cum[i][0]+g*cum[i][1]) for i in range(51))
            hi=min(y[i]+1-(a*cum[i][0]+g*cum[i][1]) for i in range(51))
            if lo<hi: res.append((a,g))
    return res
for key,amax in(('five',1.0),('seven',0.15)):
    r=feas(key,amax)
    rat=[g/a for a,g in r if a>0]
    print(key,len(r),'a range',min(a for a,g in r),max(a for a,g in r),'g range',min(g for a,g in r),max(g for a,g in r))
    print(' g/a range',min(rat),max(rat))
    # diff statistics
    print(' (a-g)/a min/max', min((a-g)/a for a,g in r if a>0), max((a-g)/a for a,g in r if a>0))
    print(' g<a all?', all(g<a for a,g in r), 'count g>=a',sum(1 for a,g in r if g>=a))
# block bootstrap-free: worst-case bounds

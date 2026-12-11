import json,random,math,statistics as st,collections
d=json.load(open('benchmarks/evidence/mission-14-3-3/tier1.json'));S=d['sessions']
C=collections.Counter()
for s in S:
    C[(s['arm'],tuple(sorted((k,v) for k,v in s['validity'].items())),s['host_persisted_output'],tuple(s['plugins']))]+=1
for k,v in C.items():print(v,k)
for a in 'AG':
    X=[s for s in S if s['arm']==a]
    print(a,len(X),'cost',sum(s['cost_usd'] for s in X),st.mean(s['cost_usd'] for s in X),'wall',st.mean(s['wall_seconds'] for s in X),
     {k:st.mean(s['tokens_reported_not_used_for_quota'][k] for s in X) for k in X[0]['tokens_reported_not_used_for_quota']},'toolcalls',st.mean(s['tool_calls'] for s in X))
print('total cost',sum(s['cost_usd'] for s in S))
print(set(s['reading']['five_reset'] for s in S),set(s['reading']['seven_reset'] for s in S))
print('t span',S[0]['t_end'],S[-1]['t_end'],(S[-1]['t_end']-S[0]['t_end'])/60,'min; gaps max',max(S[i+1]['t_end']-S[i]['t_end'] for i in range(50)))
print('five reset - last',S[0]['reading']['five_reset']-S[-1]['t_end'],'seven reset - last',S[0]['reading']['seven_reset']-S[-1]['t_end'])
# model feasibility under CV
arm=[s['arm'] for s in S];
def feasible_frac(cv,n=300,seed=2):
    rng=random.Random(seed);ok=0
    for _ in range(n):
        tot=rng.random();y=[]
        for x in arm:
            tot+=(.56 if x=='A' else .40)*max(0,rng.gauss(1,cv));y.append(math.floor(tot))
        # feasible if exists a,g grid
        cum=[];nA=nG=0
        for x in arm: nA+=x=='A';nG+=x=='G';cum.append((nA,nG))
        f=False
        for ia in range(60):
            a=.45+.2*ia/59
            for ig in range(60):
                g=.3+.2*ig/59
                lo=max(y[i]-(a*cum[i][0]+g*cum[i][1]) for i in range(51));hi=min(y[i]+1-(a*cum[i][0]+g*cum[i][1]) for i in range(51))
                if lo<hi:f=True;break
            if f:break
        ok+=f
    return ok/n
for cv in(0.05,0.1,0.2,0.35):print('cv',cv,'P(constant-rate feasible)',feasible_frac(cv))
y7=[round(s['reading']['seven']*100) for s in S];print([ (i+1,y7[i]) for i in range(1,51) if y7[i]!=y7[i-1]])

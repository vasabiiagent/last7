import random,math,statistics as st
rng=random.Random(5)
def run(order,nper,a,g,cv):
    tot=rng.random();b=[math.floor(tot)];arms=[]
    pts={'A':0,'G':0}
    for o in order:
        for _ in range(nper):tot+=(a if o=='A' else g)*max(0,rng.gauss(1,cv))
        b.append(math.floor(tot))
    for i,o in enumerate(order):pts[o]+=b[i+1]-b[i]
    return pts
for order,name in((list("AGGA"),'ABBA'),(list("AGGAAGGAAG"),'10blk')):
  for cv in(0.0,0.2):
    for (a,g,nper) in((0.047,0.047,55),(0.047,0.047*0.75,55)):
        d=[];
        for _ in range(20000):
            p=run(order,nper,a,g,cv);d.append(p['A']-p['G'])
        print(name,cv,'g/a',round(g/a,2),'mean diff',round(st.mean(d),2),'sd',round(st.stdev(d),3))
# power ABBA, A=10.2pts: per-run n s.t. 2 runs*n*a=10.2 ->n=108/run? use n_A_total=217 -> runs A of 108.5; G runs 2*..: order A G G A: A runs each 108 sessions, G block of 217 total split 2x108
for delta in(.25,.286,.15):
  hit=0;N=4000
  for _ in range(N):
    p=run(list("AGGA"),108,0.047,0.047*(1-delta),0.2)
    d=p['A']-p['G']; hit+= d-1.96*0.913>0
  print('power delta',delta,hit/N)
print('--- power vs A weekly pts (ABBA, sd thr 1.02*1.96, session cv .2)')
for delta in(.30,.25,.15):
  for nper in(30,45,60,75,90,120,180,250):
    hit=0;N=3000
    for _ in range(N):
      p=run(list("AGGA"),nper,0.047,0.047*(1-delta),0.2);hit+= (p['A']-p['G'])>2.0
    print(delta,'A pts',round(2*nper*.047,1),'sess/arm',2*nper,'power',round(hit/N,2))

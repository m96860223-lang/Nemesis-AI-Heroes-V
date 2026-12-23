"""Heuristic combat effects. Durations use the target's activations."""
from catalog import mass
from collections import Counter
from summoning import deployment
import math
stats=Counter()
elements=dict(Chain_Lightning_Hit='AIR',Magic_Arrow='AIR',Ice_Bolt='WATER',Lightning_Bolt='AIR',Fireball='FIRE',Implosion='EARTH',Meteor_Shower='EARTH',DeepFreeze='WATER',Armageddon='FIRE',Frost_Ring='WATER',StoneSpikes='EARTH')
positive=set('Bless Haste Bloodlust StoneSkin Deflect_Arrows Regeneration AntiMagic Vampirism Celestial_Shield'.split())
negative=set('Curse Disrupting_Ray Forgetfulness Plague Slow Weakness Blind Hypnotize Berserk Sorrow'.split())
opposites=dict(Bless='Curse',Haste='Slow',Bloodlust='Weakness')
opposites.update({v:k for k,v in opposites.items()})
dead={'UNDEAD','ELEMENTAL','MECHANICAL'}
def buff(b,name):return b.fx.get(name,(0,0))[0]
def init(b):return max(.1,b.u['Initiative']*(1+buff(b,'Haste')-buff(b,'Slow')))
def tick(b):
    skip='Blind' in b.fx
    if 'REGENERATION' in b.flags and not b.hp%b.nhp==0:
        b.hp=min(b.num()*b.nhp,b.hp+30);stats['regeneration_passive']+=1
    if 'Regeneration' in b.fx:b.hp=min(b.num()*b.nhp,b.hp+int(buff(b,'Regeneration')))
    if 'Plague' in b.fx:b.hp=max(0,b.hp-int(buff(b,'Plague')))
    return skip or b.hp<=0
def expire(b):
    b.fx={k:(v,n-1) for k,(v,n) in b.fx.items() if n>1}
def allowed(n,b):
    if n=='Dispel':return True
    if 'AntiMagic' in b.fx:return False
    if n!='MagicFist' and ('IMMUNITY_TO_MAGIC' in b.flags or 'IMMUNITY_TO_'+elements.get(n,n.upper()) in b.flags):return False
    if n in ('Blind','Forgetfulness','Berserk','Hypnotize','Sorrow') and ('IMMUNITY_TO_MIND_CONTROL' in b.flags or b.flags&dead):return False
    if n in ('Plague','Vampirism','Regeneration','Resurrect','Unholy_Word') and b.flags&dead:return False
    if n=='Holy_Word' and not b.flags&{'UNDEAD','DEMONIC'}:return False
    if n=='Animate_Dead' and 'MECHANICAL' in b.flags:return False
    return True
def coeff(table,rank,power,default):
    if not table:return default
    a,b=table[rank];return a+b*power
def impact(n,b,side,value,duration,power,rank):
    if not allowed(n,b):return None
    own=b.side==side
    threat=max(1,b.threat())
    if n in positive|negative:
        if own!=(n in positive) or n in b.fx:return None
        if n=='Forgetfulness' and not b.ammo:return None
        if n=='Regeneration' and b.hp%b.nhp==0:return None
        if n in ('Hypnotize','Berserk') and any(key in b.fx for key in ('Blind','Hypnotize','Berserk')):return None
        if n in ('Hypnotize','Berserk'):value=1
        if n=='Disrupting_Ray':duration=999
        if n=='Blind':value=1
        score={'Haste':value,'Slow':value,'Blind':.65,'Hypnotize':.95,'Berserk':.72,'Plague':value*duration/b.hp,'Vampirism':value/100,'Regeneration':min(value,b.num()*b.nhp-b.hp)/b.hp}.get(n,.21)
        return threat*min(1,score),('status',value,duration)
    if n=='Dispel':
        remove=[s for s in b.fx if s in (negative if own else positive)]
        return (threat*.24*len(remove),('purge',remove)) if remove else None
    if n in ('Resurrect','Animate_Dead'):
        if not own:return None
        cap=max(1,int(b.full*(1-(.1 if n=='Resurrect' else .2))))
        hp=min(cap,b.hp+int(value))
        if hp<=b.hp:return None
        return threat*(hp-b.hp)/b.hp,('heal',hp,cap)
    resist=max([0]+[v for v in (25,50,75) if 'MAGIC_PROOF_'+str(v) in b.flags])
    if n=='MagicFist':resist=0
    if elements.get(n)=='FIRE' and 'FIRE_PROOF_50' in b.flags:resist=max(50,resist)
    if n=='DivineVengeance':value*=math.sqrt(b.kills)
    amount=max(0,int(value*(100-resist)/100))
    return (1 if not own else -1.2)*min(1,amount/b.hp)*threat,('hit',amount)
def apply(b,n,op,rank):
    if op[0]=='summon':op[1].append(b)
    if op[0]=='relocate':b.x,b.y=op[1]
    if op[0]=='hit':
        b.hp=0 if b.summon=='Phantom' and op[1]>0 else max(0,b.hp-op[1])
        if op[1]:b.fx.pop('Blind',None)
        if n=='Wasp_Swarm':b.next+=[0,.02,.04,.06][rank]
        if n=='DeepFreeze':b.fx['Frozen']=(.2,1)
    if op[0]=='purge':
        for s in op[1]:b.fx.pop(s,None)
    if op[0]=='heal':b.hp,b.full=op[1:]
    if op[0]=='status':
        b.fx.pop(opposites.get(n),None);b.fx[n]=op[1:]
def zones(team,side,n,multi):
    if n=='Chain_Lightning_Hit':
        chains=[]
        for first in team:
            if first.side==side:continue
            seq=[first]
            while len(seq)<min(4,len(team)):
                seq.append(min((b for b in team if b not in seq),key=lambda b:b.dist(seq[-1])))
            chains.append(seq)
        return chains
    if n in ('Armageddon','Unholy_Word','Holy_Word'):return [team]
    if multi:return [team]
    if n in ('Frost_Ring','Fireball','Meteor_Shower','StoneSpikes'):
        radius=2 if n=='Meteor_Shower' else 1
        centers={(b.x,b.y) for b in team if b.side!=side}
        if n=='Frost_Ring':centers={(x+dx,y+dy) for x,y in centers for dx,dy in [(0,1),(0,-1),(1,0),(-1,0)] if 0<=x+dx<14 and 0<=y+dy<10}
        return [[b for b in team if (n!='Frost_Ring' or (b.x,b.y)!=(x,y)) and max(abs(x-b.x),abs(y-b.y))<=radius] for x,y in sorted(centers)]
    return [[b] for b in team if n=='Dispel' or (b.side==side)==(n in positive or n in ('Animate_Dead','Resurrect'))]
def cast(team,side,mana,power,rank,book,spells,units,now):
    best=0;move=None
    for name in book:
        cost=spells[name][0]
        if cost>mana:continue
        n=mass.get(name,name)
        value=coeff(spells[n][1],rank,power,1)
        duration=max(1,round(coeff(spells[n][2],rank,power,1)))
        if n in ('Phantom','Summon_Elementals','ConjurePhoenix','Teleport'):
            result=deployment(team,side,n,value,power,rank,units,now)
            if result and result[0]/cost**.45>best:
                best=result[0]/cost**.45;move=(cost,[result[1]],n,name)
            continue
        for zone in zones(team,side,n,name in mass):
            actions=[];score=0
            for j,b in enumerate(zone):
                res=impact(n,b,side,value/(2**j) if n=='Chain_Lightning_Hit' else value,duration,power,rank)
                if res:
                    score+=res[0];actions.append((b,res[1]))
            score/=max(1,cost)**.45
            if score>best:best=score;move=(cost,actions,n,name)
    if move:
        cost,actions,n,name=move;stats[name]+=1
        for b,op in actions:apply(b,n,op,rank)
        mana-=cost
    return mana

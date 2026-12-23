"""Lightweight comparison model using local data."""
import math
from effects import buff,init,cast,expire,tick,stats as counts
units={}
spells={}
class Stack:
    def __init__(self,u,num,side,y):
        self.u=u;self.flags=set(u['flags']);self.nhp=u['Health'];self.hp=self.full=num*self.nhp
        self.x=1 if not side else 12;self.y=y;self.side=side
        self.ammo=u['Shots'];self.next=0;self.ret=False;self.fx={};self.travel=0;self.kills=0;self.summon=None
    def num(self):return max(0,math.ceil(self.hp/self.nhp))
    def threat(self):
        u=self.u
        return self.num()*(u['MinDamage']+u['MaxDamage'])*.05*u['Initiative']*(1+.035*u['AttackSkill'])
    def dist(self,b):return max(abs(self.x-b.x),abs(self.y-b.y))
    def hit(self,b,shot,roll):
        a=self.u
        defense=max(0,b.u['DefenceSkill']+buff(b,'StoneSkin')-buff(b,'Disrupting_Ray'))
        if shot and 'PRECISE_SHOT' in self.flags and self.dist(b)<=3:defense=0
        d=max(0,a['AttackSkill']+buff(self,'Bloodlust')-buff(self,'Weakness'))-defense
        roll=buff(self,'Bless')+(1-buff(self,'Bless'))*roll
        if 'Curse' in self.fx:roll*=buff(self,'Curse')
        value=self.num()*(a['MinDamage']+roll*(a['MaxDamage']-a['MinDamage']))*(1+.05*d if d>=0 else 1/(1-.05*d))
        if shot and self.dist(b)>6 and 'NO_RANGE_PENALTY' not in self.flags:value*=.5
        if not shot and a['Shots'] and 'NO_MELEE_PENALTY' not in self.flags:value*=.5
        if shot:
            value*=(1-buff(b,'Deflect_Arrows'))*(1-buff(self,'Forgetfulness'))
            if 'LARGE_SHIELD' in b.flags:value*=.5
        elif 'JOUSTING' in self.flags:value*=1+.05*self.travel
        return value*(1+buff(b,'Frozen'))*(1-buff(b,'Celestial_Shield'))*max(.5,1-.05*buff(self,'Sorrow'))
    def strike(self,b,shot,rng):
        if 'INCORPOREAL' in b.flags and rng.random()<.5:
            counts['evade']+=1;return
        if shot and buff(self,'Forgetfulness')>=1:return
        dmg=min(b.hp,max(1,int(self.hit(b,shot,rng.random()))))
        old=b.num()
        if b.summon=='Phantom':dmg=b.hp
        b.hp-=dmg
        self.kills+=old-b.num()
        b.fx.pop('Blind',None)
        if not shot and 'FIRE_SHIELD' in b.flags and 'IMMUNITY_TO_FIRE' not in self.flags:
            self.hp=max(0,self.hp-dmg//5);counts['shield']+=1
        if self.hp>0 and buff(self,'Vampirism') and not b.flags.intersection({'UNDEAD','ELEMENTAL','MECHANICAL'}):
            self.hp=min(self.full,self.hp+int(dmg*buff(self,'Vampirism')/100))
        if b.hp>0 and 'CURSING_ATTACK' in self.flags and 'IMMUNITY_TO_CURSE' not in b.flags:b.fx['Curse']=(.2,3)
        if b.hp>0 and 'BLINDING_ATTACK' in self.flags and 'IMMUNITY_TO_BLIND' not in b.flags and 'IMMUNITY_TO_MIND_CONTROL' not in b.flags and rng.random()<.2:b.fx['Blind']=(1,1)
        if self.hp>0 and 'LIFE_DRAIN' in self.flags and not b.flags.intersection({'UNDEAD','ELEMENTAL','MECHANICAL'}):
            self.hp=min(self.full,self.hp+dmg//2);counts['drain']+=1
    def attack(self,b,shot,rng):
        twice=('ELVES_DOUBLE_SHOT' if shot else 'DOUBLE_ATTACK') in self.flags
        for k in range(1+int(twice)):
            if self.hp<=0 or b.hp<=0 or (shot and self.ammo<=0):break
            if k:counts['double']+=1
            if shot:self.ammo-=1
            self.strike(b,shot,rng)
            if self.hp>0 and shot and b.hp>0 and 'RANGED_RETALIATE' in b.flags and b.ammo>0 and not b.ret and 'Blind' not in b.fx:
                b.ammo-=1;b.ret=True;b.strike(self,True,rng);counts['ranged_retaliation']+=1
            if self.hp>0 and not shot and b.hp>0 and 'Blind' not in b.fx and not buff(self,'Vampirism') and (not b.ret or 'UNLIMITED_RETALIATION' in b.flags) and 'NO_ENEMY_RETALIATION' not in self.flags:
                b.strike(self,False,rng);b.ret=True;counts['retaliation']+=1
def choose(a,options,foes,shot,hybrid):
    total=sum(b.threat() for b in foes)
    def score(b):
        share=b.threat()/total;d=a.dist(b)
        damage=a.hit(b,shot,.5)*(2 if ('ELVES_DOUBLE_SHOT' if shot else 'DOUBLE_ATTACK') in a.flags else 1)
        frac=min(1,damage/b.hp);kill=int(frac==1)
        counter=0 if shot or 'NO_ENEMY_RETALIATION' in a.flags or b.ret else min(1,b.hit(a,False,.5)*(1-frac)/a.hp)
        ranged=int(b.ammo>0)
        rule=share*frac+.12*kill-.12*counter+.04*ranged-.008*d
        return rule
    return max(options,key=score)
def move(a,b,team):
    # Uniform-cost eight-neighbour search, one occupied cell per stack.
    blocked={(v.x,v.y) for v in team if v!=a}
    q=[(a.x,a.y,0)];seen={(a.x,a.y)}
    def key(item):
        x,y,c=item
        return max(abs(x-b.x),abs(y-b.y)),c,abs(y-b.y)+abs(x-b.x)
    best=q[0]
    for x,y,c in q:
        if c>=a.u['Speed']:continue
        for dx in [-1,0,1]:
            for dy in [-1,0,1]:
                point=(x+dx,y+dy)
                if point in seen or not (0<=point[0]<14 and 0<=point[1]<10):continue
                seen.add(point)
                if point in blocked and not a.u['flying']:continue
                item=(*point,c+1);q.append(item)
                if point not in blocked and key(item)<key(best):best=item
        if key(best)[0]==1:break
    a.x,a.y,a.travel=best

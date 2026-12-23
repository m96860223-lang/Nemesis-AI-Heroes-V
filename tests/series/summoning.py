"""Special actions for open-field battles. Not a complete H5 rules engine."""
def deployment(team,side,kind,value,power,rank,units,now):
    allies=[b for b in team if b.side==side]
    enemies=[b for b in team if b.side!=side]
    if not allies or not enemies:return None
    own=allies[0]
    free={(x,y) for x in range(14) for y in range(10)}-{(b.x,b.y) for b in team}
    if not free:return None
    def closest(foes):
        return min(free,key=lambda p:(min(max(abs(p[0]-e.x),abs(p[1]-e.y)) for e in foes),p))
    if kind=='Teleport':
        valid=[b for b in allies if not b.ammo and min(b.dist(e) for e in enemies)>b.u['Speed']+1]
        if not valid:return None
        a=max(valid,key=lambda b:b.threat());xy=closest([e for e in enemies if e.ammo] or enemies)
        return a.threat()*.65,(a,('relocate',xy))
    if any(b.summon==kind for b in allies):return None
    if kind=='Phantom':
        possible=[b for b in allies if not b.summon and b.u['CreatureTier']<=value]
        if not possible:return None
        original=max(possible,key=lambda b:b.threat())
        u,num=original.u,original.num()
    elif kind=='ConjurePhoenix':
        u=units['CREATURE_PHOENIX'].copy();num=1
        u['Health']=300+30*power;u['MinDamage']=10+10*power;u['MaxDamage']=15+15*power
    else:
        u=units['CREATURE_'+('FIRE','WATER','EARTH','AIR')[(power+rank)%4]+'_ELEMENTAL']
        num=max(1,int(value))
    x,y=closest(allies)
    add=type(own)(u,num,side,y);add.x=x;add.summon=kind
    add.next=now+1/u['Initiative']
    return add.threat()*(.65 if kind=='Phantom' else 1.1),(add,('summon',team))

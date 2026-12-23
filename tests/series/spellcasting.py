"""Approximated spellbooks using school ranks, basic mana and effects.py."""
import simulate as sim
from catalog import schools
from functools import lru_cache

lookup={n.upper().replace('_',''):n for n in sim.spells if not n.startswith('Mass_')}
lookup['CHAINLIGHTNING']='Chain_Lightning_Hit'
school={name:'HERO_SKILL_'+kind.upper().replace('MAGIC','_MAGIC') for kind,names in schools.items() for name in names.split()}
for name in 'MagicFist StoneSpikes'.split():school[name]='HERO_SKILL_SUMMONING_MAGIC'
school['Resurrect']='HERO_SKILL_LIGHT_MAGIC'

def resolve(spellid):
    return lookup.get(spellid.removeprefix('SPELL_').replace('_',''))

@lru_cache(maxsize=32)
def spellbook(ids,skills):
    skills=dict(skills)
    names=[resolve(s) for s in ids if resolve(s)]
    spells={}
    for n in names:
        rank=skills.get(school[n],0)
        cost,values,durations=sim.spells[n]
        def adjusted(table):
            return [table[rank]]*4 if table else []
        spells[n]=(cost,adjusted(values),adjusted(durations))
    return names,spells,skills.get('HERO_SKILL_SUMMONING_MAGIC',0)

def cast_for(hero,team,side,mana,now):
    if mana<=0:return mana
    _,_,(atk,defence,power,_),ids,skills,_=hero
    names,spells,rank=spellbook(tuple(ids),tuple(skills.items()))
    if not names:return mana
    mana=sim.cast(team,side,mana,power,rank,names,spells,sim.units,now)
    for a in team:
        if not hasattr(a,'aug'):
            u=a.u
            a.aug=dict(u,AttackSkill=u['AttackSkill']+atk,DefenceSkill=u['DefenceSkill']+defence)
    return mana

"""Paired target-selection benchmark using the installed ToE duel rosters."""
import csv, json, os, sys, random, time, math, statistics, multiprocessing as mp
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as ET
import simulate as sim

import catalog
DATA=None
def setup(data):
    global DATA,cast_for
    DATA=data
    with ZipFile(DATA/'data.pak') as base, ZipFile(DATA/'a2p1-data.pak') as patch:
        index={n.lower():(a,n) for a in (base,patch) for n in a.namelist()}
        def xml(path):
            z,name=index[path.lower()]
            return ET.fromstring(z.read(name))
        sim.spells.update(catalog.book(xml))
        for i,item in enumerate(xml('GameMechanics/RefTables/Creatures.xdb').find('objects')):
            if not i:continue
            key=item.find('Obj').get('href').split('#')[0].lstrip('/')
            if not key or key.lower() not in index:continue
            r=xml(key)
            u={k:int(float((r.findtext(k) or '').strip() or 0)) for k in 'AttackSkill DefenceSkill Shots MinDamage MaxDamage Speed Initiative Health CreatureTier WeeklyGrowth Power CombatSize'.split()}
            if min(u['Health'],u['Initiative'],u['MaxDamage'])<=0:continue
            u.update(id=i,flying=r.findtext('Flying')=='true',flags=[x.text.removeprefix('ABILITY_') for x in r.findall('Abilities/Item')])
            sim.units[item.findtext('ID')]=u

    from spellcasting import cast_for
def load_presets():
    with ZipFile(DATA/'data.pak') as base, ZipFile(DATA/'a2p1-data.pak') as patch:
        files={n.lower():(a,n) for a in (base,patch) for n in a.namelist() if '/duelmode/heroes/' in n.lower()}
        lobby=ET.fromstring(patch.read('UI/MPDMLobby/presets.(DuelPresets).xdb'))
        presets=[]
        for p in lobby.iter("PresetHero"):
            path=p.get('href').split('#')[0].lstrip('/').lower()
            a,n=files[path]
            hero=ET.fromstring(a.read(n))
            name=Path(n).stem.replace('AdvMapHero','HavenPreset')
            army=[(sim.units[s.findtext('Creature')],int(s.findtext('Count'))) for s in hero.findall('armySlots/Item')]
            assert 0<len(army)<=7 and all(k>0 for _,k in army)
            stats=tuple(int(hero.findtext('Editable/'+field)) for field in ('Offence','Defence','Spellpower','Knowledge'))
            spellids=[s.text for s in hero.findall('Editable/spellIDs/Item')]
            mastery={s.findtext('SkillID'):['MASTERY_NONE','MASTERY_BASIC','MASTERY_ADVANCED','MASTERY_EXPERT'].index(s.findtext('Mastery')) for s in hero.findall('Editable/skills/Item')}
            presets.append((name,army,stats,spellids,mastery,a==patch))
        assert len(presets)==24 and len({p[0] for p in presets})==24
        return presets
class Troop(sim.Stack):
    # Both policies see base unit values (as in Lua). Only damage uses hero stats.
    def hit(self,b,shot,roll):
        u,v=self.u,b.u
        self.u=self.aug
        b.u=getattr(b,'aug',v)
        try:return super().hit(b,shot,roll)
        finally:self.u,b.u=u,v

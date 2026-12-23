import json
schools={
 'DestructiveMagic':'Magic_Arrow Ice_Bolt Lightning_Bolt Implosion Meteor_Shower Fireball Armageddon DeepFreeze Frost_Ring MagicFist StoneSpikes Chain_Lightning_Hit',
 'LightMagic':'Bless Bloodlust Haste StoneSkin Deflect_Arrows Regeneration Holy_Word DivineVengeance Celestial_Shield Teleport Dispel AntiMagic Mass_Bless Mass_Bloodlast Mass_Haste Mass_Stoneskin Mass_Deflect_Arrows Mass_Dispel',
 'DarkMagic':'Curse Disrupting_Ray Forgetfulness Plague Slow Weakness Blind Sorrow Hypnotize Berserk Unholy_Word Vampirism Mass_Curse Mass_Slow Mass_Weakness Mass_Disrupting_Ray Mass_Forgetfulness Mass_Plague',
 'SummoningMagic':'Wasp_Swarm Animate_Dead Resurrect Summon_Elementals ConjurePhoenix Phantom'}
mass={'Mass_'+k:k for k in 'Bless Haste Deflect_Arrows Dispel Curse Slow Weakness Disrupting_Ray Forgetfulness Plague'.split()}
mass.update(Mass_Bloodlast='Bloodlust',Mass_Stoneskin='StoneSkin')
def book(root):
    out={}
    for school,items in schools.items():
        for name in items.split():
            r=root('GameMechanics/Spell/Combat_Spells/'+school+'/'+(name+'/' if name in ('Vampirism','Sorrow') else '')+name+'.xdb')
            def coeff(field):
                return [[float(x.findtext('Base')),float(x.findtext('PerPower'))] for x in r.findall(field+'/Item')]
            out[name]=[int(r.findtext('TrainedCost')),coeff('damage'),coeff('duration')]
    return out

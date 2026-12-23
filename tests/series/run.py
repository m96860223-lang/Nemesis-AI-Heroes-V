"""Independent paired simplified duel simulation invoking the actual two Lua policies.
Uses base duel armies and hero stats, attacker and defender swaps, identical RNG.
Does not invoke the game. Creature mana excluded for both policies. Native fallback
simulated using the same rules, path search and spell engine. Not Quantomas.
"""
from pathlib import Path
import math,sys,os,json,ctypes as C,csv,re,zipfile,random,time,statistics,collections
HERE=Path(__file__).resolve().parent
import argparse
import benchmark as bench
import simulate as sim, effects
cli=argparse.ArgumentParser(description=__doc__)
cli.add_argument('game',type=Path)
cli.add_argument('dll',type=Path)
cli.add_argument('previous',type=Path,help="Extracted Nemesis 0.5.1 directory")
cli.add_argument('mode',choices=['mirror','duel','control'])
cli.add_argument('--quick',action='store_true',help="First 2 presets only, for diagnostics")
args=cli.parse_args()
bench.setup(args.game.resolve()/'data')
import spellcasting
assert spellcasting.resolve("SPELL_ICE_BOLT")=="Ice_Bolt"
dll=C.CDLL(str(args.dll.resolve()))
P=C.c_void_p
def fn(name,returns,*args):
 f=getattr(dll,name);f.restype=returns;f.argtypes=args;return f
state=fn('luaL_newstate',P)
libs=fn('luaL_openlibs',None,P)
load=fn('luaL_loadstring',C.c_int,P,C.c_char_p)
run=fn('lua_pcall',C.c_int,P,C.c_int,C.c_int,C.c_int)
msg=fn('lua_tolstring',C.c_char_p,P,C.c_int,P)
clear=fn('lua_settop',None,P,C.c_int)
close=fn('lua_close',None,P)
book={'Magic_Arrow': [1, 9], 'Lightning_Bolt': [3, 9], 'Ice_Bolt': [4, 9], 'Fireball': [5, 9], 'Meteor_Shower': [8, 9], 'Implosion': [9, 9], 'DeepFreeze': [279, 9], 'Curse': [11, 10], 'Slow': [12, 10], 'Disrupting_Ray': [13, 10], 'Plague': [14, 10], 'Weakness': [15, 10], 'Forgetfulness': [17, 10], 'Berserk': [18, 10], 'Hypnotize': [20, 10], 'Vampirism': [278, 10], 'Bless': [23, 11], 'Haste': [24, 11], 'StoneSkin': [25, 11], 'Bloodlust': [28, 11], 'Deflect_Arrows': [29, 11], 'Resurrect': [48, 11], 'MagicFist': [2, 12], 'Wasp_Swarm': [39, 12], 'Phantom': [40, 12], 'Animate_Dead': [42, 12]}
names={k:name for name,(k,school) in book.items()}
schools={9:'DESTRUCTIVE',10:'DARK',11:'LIGHT',12:'SUMMONING'}
def rd(p):return Path(p).read_text(encoding="utf-8-sig").strip()
class Policy:
 def __init__(self,src):
  self.L=state();libs(self.L)
  with zipfile.ZipFile(bench.DATA/'data.pak') as z:base=z.read('scripts/combat-startup.lua').decode('latin1')
  adv=rd(src/'adventure.lua')
  loader=adv[adv.index("function NBook("):adv.index('\nend',adv.index("function NBook("))+4]
  self.script='function print(...) end function doFile(_) end HUMAN=0 COMPUTER=1\n'+base+'\n'+rd(src/'combat.lua')+'\n'+rd(src/'boot.lua')+'\nfunction NETrue(v) return v and v~=0 end\n'+loader+'\n'+rd(HERE/'bridge.lua')
  self.call(self.script,0)
 def call(self,script,num=1):
  L=self.L
  if load(L,script.encode('latin1')) or run(L,0,num,0):raise RuntimeError(msg(L,-1,None).decode(errors='replace'))
  if num:
   text=msg(L,-1,None).decode()
   clear(L,0)
   return text
 def reset(self,s,hero):
  spells={spellcasting.resolve(k) for k in hero[3]}
  skills=','.join(f'[{i}]='+str(hero[4].get('HERO_SKILL_'+k+'_MAGIC',0)) for i,k in schools.items())
  ids=','.join(f'[{i}]=1' for n,(i,_) in book.items() if n in spells)
  self.call('begin(%d,%d,{%s},{%s})'%(s,hero[2][2],skills,ids),0)
 def turn(self,a,team,mana):
  actor='"Hero"' if a is None else str(a.label)
  rows=','.join('{%d,%d,%d,%d,%d,%d}'%(u.label,u.side,u.u['id'],u.num(),u.x,u.y) for u in team)
  return self.call('return act(%s,%d,{%s})'%(actor,mana,rows)).split()
def heroTurn(policy,side,hero,team,mana,now,log):
 if mana<4:return mana
 res=policy.turn(None,team,mana)
 if res[0]=='native':
  log['hero_fallback']+=1
  return bench.cast_for(hero,team,side,mana,now)
 sid=int(res[1]);name=names[sid];school=book[name][1]
 assert name in [spellcasting.resolve(k) for k in hero[3]]
 rank=hero[4].get('HERO_SKILL_'+schools[school]+'_MAGIC',0)
 cost,damage,durations=sim.spells[name]
 assert cost<=mana
 power=hero[2][2]
 val=effects.coeff(damage,rank,power,1)
 duration=max(1,round(effects.coeff(durations,rank,power,1)))
 if sid==40:
  target=next(u for u in team if u.label==int(res[2]))
  assert target.side==side and target.u['CreatureTier']<=val
  field={(u.x,u.y) for u in team}
  x,y=min(((x,y) for x in range(14) for y in range(10) if (x,y) not in field),key=lambda p:(max(abs(target.x-p[0]),abs(target.y-p[1])),p))
  summon=bench.Troop(target.u,target.num(),side,y)
  summon.aug=target.aug;summon.x=x;summon.summon=name;summon.next=now+1/target.u['Initiative']
  team.append(summon);log[name]+=1;return mana-cost
 if res[0]=='area':
  x,y=map(int,res[2:]);r=1 if sid==5 else 2
  enemies=[u for u in team if max(abs(x-u.x),abs(y-u.y))<=r]
  assert len(enemies)>=2 and all(u.side!=side for u in enemies)
 else:enemies=[u for u in team if u.label==int(res[2])]
 affected=0
 for target in enemies:
  impact=effects.impact(name,target,side,val,duration,power,rank)
  if impact:
   effects.apply(target,name,impact[1],rank);affected+=1
 if not affected:log['ineffective']+=1
 log[name]+=1
 return mana-cost
def fight(heroes,seed,candidate,policies,logs):
 rng=random.Random(seed)
 team=[]
 agents=[policies[int(i==candidate)] for i in [0,1]]
 logs=[logs[int(i==candidate)] for i in [0,1]]
 for s,h in enumerate(heroes):
  agents[s].reset(s,h)
  _,army,(atk,defence,_,_),*_=h
  ys=rng.sample(range(10),len(army))
  for (u,count),y in zip(army,ys):
   a=bench.Troop(u,count,s,y);a.label=len(team)+1
   a.aug=dict(u,AttackSkill=u['AttackSkill']+atk,DefenceSkill=u['DefenceSkill']+defence)
   a.next=(.75+.25*rng.random())/u['Initiative']
   team.append(a)
 counter=len(team)
 turns=[.1,.100001];mana=[h[2][3]*10 for h in heroes]
 for _ in range(400):
  team=[a for a in team if a.hp>0]
  if not team:return .5
  if all(u.side==team[0].side for u in team):return float(team[0].side==candidate)
  for a in team:
   if not hasattr(a,'label'):counter+=1;a.label=counter
  a=min(team,key=lambda v:v.next)
  side=0 if turns[0]<turns[1] else 1
  if turns[side]<=a.next:
   mana[side]=heroTurn(agents[side],side,heroes[side],team,mana[side],turns[side],logs[side])
   turns[side]+=.1
   continue
  a.ret=False;a.next+=1/sim.init(a);a.travel=0
  if sim.tick(a):sim.expire(a);continue
  foes=[b for b in team if b.side!=a.side]
  res=['native']
  if 'Hypnotize' in a.fx:
   foes=[b for b in team if b.side==a.side and b!=a]
   if not foes:sim.expire(a);continue
  elif 'Berserk' in a.fx:
   foes=[min((b for b in team if b!=a),key=lambda b:a.dist(b))]
  else:
   res=agents[a.side].turn(a,team,mana[a.side])
   # Update enemy clocks without allowing the other side to issue any commands.
   assert agents[1-a.side].turn(a,team,mana[1-a.side])==['native']
  adjacent=[b for b in foes if a.dist(b)==1]
  shot=a.ammo>0 and not adjacent and sim.buff(a,'Forgetfulness')<1
  options=foes if shot else adjacent
  target=None
  if res[0] in ('shot','hit'):
   target=next((v for v in options if v.label==int(res[1]) and shot==(res[0]=='shot')),None)
   logs[a.side][res[0] if target else 'illegal_fallback']+=1
  if not options:
   b=min(foes,key=lambda v:(a.dist(v),-v.threat()))
   prev=a.x,a.y
   sim.move(a,b,team)
   if a.dist(b)==1:
    a.attack(b,False,rng)
    if 'STRIKE_AND_RETURN' in a.flags:a.x,a.y=prev
  else:
   b=target or sim.choose(a,options,foes,shot,False)
   a.attack(b,shot,rng)
  sim.expire(a);a.travel=0
 return .5
if __name__=="__main__":
 label="nemesis_"+args.mode+("_quick" if args.quick else "")
 seed,repeats={'duel':(79000000,3),'mirror':(88000000,32),'control':(61000000,2)}[args.mode]
 base=args.previous.resolve()/'scripts'
 candidate=base if args.mode=="control" else HERE.parents[1]/'scripts'
 if args.quick:repeats=1
 if any(Path(label+ext).exists() for ext in ('.csv','.json')):sys.exit("Output already present. Choose an empty working directory.")
 policies=[Policy(base),Policy(candidate)]
 rosters=bench.load_presets()
 logs=[collections.Counter(),collections.Counter()]
 results=[];begin=time.monotonic()
 with Path(label+'.csv').open('x',newline='') as f:
  w=csv.writer(f)
  w.writerow(['i','j','seed','candidate_as_left','candidate_as_right'])
  for r in range(repeats):
   for i in range(2 if args.quick else 24):
    for j in range(24):
     if (args.mode!='duel')!=(i==j):continue
     value=seed+576*r+24*i+j
     scores=[fight([rosters[i],rosters[j]],value,side,policies,logs) for side in [0,1]]
     results.append(scores)
     w.writerow([i,j,value,*scores])
    f.flush()
    if i%6==0 and (args.mode=='duel' or i==0):print(len(results),round(time.monotonic()-begin,1),flush=True)
 points=[x for pair in results for x in pair]
 avg=[statistics.mean(pair) for pair in results]
 err=1.96*statistics.stdev(avg)/math.sqrt(len(avg))
 report=dict(scope="Lua policies, approximated damage, magic and native decisions. Creature mana disabled for both. Not game results.",pairs=len(results),wins=points.count(1),draws=points.count(.5),losses=points.count(0),mean=statistics.mean(avg),paired_half95=err,better=sum(x>.5 for x in avg),worse=sum(x<.5 for x in avg),old_actions=logs[0],new_actions=logs[1])
 Path(label+'.json').write_text(json.dumps(report,indent=2))
 print(report)
 for a in policies:close(a.L)

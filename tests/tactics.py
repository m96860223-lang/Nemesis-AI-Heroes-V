"""Paired Lua 5.1 test. Supply the game root and a trusted Lua 5.1 library.
For each shot, replay the identical position without the network contribution.
No real battle is launched and no damage or winner is simulated.
"""
from pathlib import Path
import argparse
import ctypes as C
import json
import zipfile
import xml.etree.ElementTree as ET

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('game', type=Path)
parser.add_argument('dll', type=Path)
args = parser.parse_args()
data = args.game / 'data'
package = args.game / 'UserMODs/Nemesis_AI_0_5.h5u'
with zipfile.ZipFile(package) as z:
    combat = z.read("scripts/combat-startup.lua").decode('latin1')

def run_lua(dll, code):
    lib = C.CDLL(str(dll.resolve()))
    ptr, integer, string = C.c_void_p, C.c_int, C.c_char_p

    def bind(name, result, *args):
        fn = getattr(lib, name)
        fn.argtypes, fn.restype = args, result
        return fn

    new = bind("luaL_newstate", ptr)
    open_libs = bind("luaL_openlibs", None, ptr)
    load = bind("luaL_loadstring", integer, ptr, string)
    call = bind("lua_pcall", integer, ptr, integer, integer, integer)
    get = bind("lua_tolstring", string, ptr, integer, ptr)
    close = bind("lua_close", None, ptr)
    state = new()
    if not state:
        raise MemoryError("Cannot create Lua state")
    try:
        open_libs(state)
        if load(state, code.encode("latin1")) or call(state, 0, 2, 0):
            raise RuntimeError(get(state, -1, None).decode(errors="replace"))
        raw = get(state, -2, None).decode()
        errors = get(state, -1, None).decode()
    finally:
        close(state)
    return json.loads(raw), errors


presets=[]
with zipfile.ZipFile(data/'data.pak') as f,zipfile.ZipFile(data/'a2p1-data.pak') as b:
 tag="GameMechanics/RefTables/Creatures.xdb"
 table=(b if tag in b.namelist() else f).read(tag)
 units={v.findtext("ID"):k for k,v in enumerate(ET.fromstring(table).find("objects"))}
 index={n.lower():(z,n) for z in [f,b] for n in z.namelist() if n.startswith('Maps/DuelMode/Heroes')}
 for item in ET.fromstring(b.read('UI/MPDMLobby/presets.(DuelPresets).xdb')).iter("PresetHero"):
  ref=item.get("href").lstrip("/").split("#")[0].lower()
  src,n=index[ref]
  team=[[units[s.findtext('Creature')],int(s.findtext('Count'))] for s in ET.fromstring(src.read(n)).find('armySlots')]
  assert 0<len(team)<=7
  presets.append(team)
assert len(presets)==24 and sum(map(len,presets))==161
cases=json.dumps(presets).replace('[','{').replace(']','}')
pre='function print(...) end function doFile(_) end HUMAN=0 COMPUTER=1\npresets='+cases+'\n'
body="""
local bot=1
local current=nil
local mode=0
local calls=0
local last=nil
local changed=0
local opportunities=0
local example=""
local full=NNetwork
local function zero(features) return 0 end
local tests=0
local shoot=0
local hit=0
local magic=0
local native=0
local safety=0
local groups={}
local states={}
local enabled="1"
function GetHost(side) if side==bot then return COMPUTER end return HUMAN end
function GetHero(side) return "Hero" end
function GetHeroName(h) return "Hero" end
function GetGameVar(key) if key=="N5Enabled" or key=="N5Bot_Hero" then return enabled end return "" end
function GetUnitSide(a) return states[a][3] end
function GetUnitType(a) return CREATURE end
function GetUnits(s,k) return groups[s] end
function GetCreatureType(a) return states[a][1] end
function GetCreatureNumber(a) return states[a][2] end
function GetUnitManaPoints(a) if mode==2 then return 7 end return 0 end
function GetUnitPosition(a)
 if mode==1 and states[a][3]~=bot and states[a][4]==1 then return 1,states[current][4] end
 if states[a][3]==bot then return 0,states[a][4] end
 return 11,states[a][4]
end
function order(a,b)
 assert(current==a and calls==0 and GetUnitSide(a)==bot and states[b]~=nil)
 last=b calls=calls+1
end
function commandShot(a,b) order(a,b) assert(mode~=1 and GetUnitSide(b)~=bot) shoot=shoot+1 end
function commandMoveAttack(a,b,x,y,chk) order(a,b) assert(mode==1 and GetUnitSide(b)~=bot and chk) hit=hit+1 end
function UnitCastAimedSpell(a,s,b)
 order(a,b)
 assert(mode==2)
 local ally=(s>=23 and s<=29)
 assert(ally==(GetUnitSide(b)==bot))
 magic=magic+1
end
function put(s,t)
 groups[s]={}
 for i,rec in ipairs(t) do
  local h="s"..s.."u"..i
  groups[s][i-1]=h
  states[h]={rec[1],rec[2],s,i}
 end
end
for i,one in ipairs(presets) do
 for j,two in ipairs(presets) do
  put(0,one) put(1,two)
  for side=0,1 do
   bot=side N5Live=-1 enabled="1"
   DoStart()
   assert(N5Live==side)
   for situation=0,2 do
    mode=situation NShotsUsed={} N6Uncertain={} NCastHistory={} N6Clock={} N6Duration={}
    for _,a in pairs(groups[side]) do
     current=a calls=0
     local result=UnitMove(current)
     if result then assert(calls==1) else assert(calls==0) native=native+1 end
     if result and NShotsUsed[a] then
      local tick=N6Clock[a]
      local first=last
      assert(NShotsUsed[a]==1+NU[GetCreatureType(a)][15])
      -- Rewind the shooter's ammo. A control replay must select the same stack.
      -- The next replay changes only the contribution of the network.
      for trial=1,2 do
       if trial==2 then NNetwork=zero end
       calls=0 NShotsUsed[a]=nil last=nil N6Clock[a]=tick-1
       local before=shoot
       assert(UnitMove(current) and calls==1 and shoot==before+1)
       assert(NShotsUsed[a]==1+NU[GetCreatureType(a)][15])
       shoot=before
       if trial==1 then assert(first==last) end
      end
      opportunities=opportunities+1
      if first~=last then
       changed=changed+1
       if example=="" then
        example="presets="..i..","..j.." unit="..a.." net="..first.." rules="..last
       end
      end
      NNetwork=full
     end
     tests=tests+1
    end
    for _,a in pairs(groups[1-side]) do
     current=a calls=0
     assert(not UnitMove(a) and calls==0)
     safety=safety+1
    end
   end
  end
 end
end
assert(tests==shoot+hit+native+magic and shoot*hit*magic>0 and tests==safety)
assert(changed>0 and opportunities==shoot and changed<opportunities)
return "["..tests..","..shoot..","..hit..","..magic..","..native..","..safety..","..changed.."]",example
"""
counts, example = run_lua(args.dll, pre+combat+'\n'+body)
print('Lua 5.1 mock only. No engine outcome or win rate.')
print(json.dumps(dict(zip('ai_turns shots melee spells native player_turns_unaffected shots_changed_by_network'.split(), counts)), indent=2))
print(example)

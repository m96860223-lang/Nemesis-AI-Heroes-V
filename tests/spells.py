"""Check installed hero spell targeting against Lua API doubles."""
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


pre="function print(...) end function doFile(_) end HUMAN=0 COMPUTER=1\n"
body="""
local spells=0
local checks=0
local bot=1
local rank=3
local allowed={}
local target=nil
local result=nil
local mana=100
local level=10
local team={}
local state={}
local function verify(ok,msg)
 assert(ok,msg)
 checks=checks+1
end
function GetHost(side) if side==bot then return COMPUTER end return HUMAN end
function GetHero(side) if side==bot then return "Hero" end return "Human" end
function GetHeroName(h) return h end
function GetUnitType(a) if a=="Hero" or a=="Human" then return HERO end return CREATURE end
function GetUnitSide(a)
 if a=="Hero" then return bot end
 if a=="Human" then return 1-bot end
 return state[a][1]
end
function GetGameVar(key)
 if key=="N5Enabled" or key=="N5Bot_Hero" then return "1" end
 if key=="N5Book_Hero_power" then return tostring(level) end
 if string.find(key,"rank") then return tostring(rank) end
 for id,v in pairs(allowed) do if key=="N5Book_Hero_"..id then return v end end
 return "0"
end
function GetUnitManaPoints(a) return mana end
function GetUnits(s,k) return team[s] end
function GetUnitPosition(a) return state[a][4],state[a][5] end
function GetCreatureType(a) return state[a][2] end
function GetCreatureNumber(a) return state[a][3] end
function UnitCastAimedSpell(a,s,b)
 assert(a=="Hero" and not result and allowed[s] and state[b])
 result=s target=b
end
function UnitCastAreaSpell(a,s,x,y)
 assert(a=="Hero" and not result and allowed[s] and x>=8 and y>=2)
 result=s target="area"
end
local ally={[23]=1,[24]=1,[25]=1,[28]=1,[29]=1,[40]=1,[42]=1,[48]=1,[278]=1}
local function setup(id)
 rank=3 level=10 mana=100
 team={[bot]={[0]="A"},[1-bot]={[0]="B","C"}}
 state={A={bot,1,100,1,3},B={1-bot,3,100,10,3},C={1-bot,3,60,10,4}}
 if id==42 then state.A[2]=30 end
 if id==15 then state.B[2]=4 end
 if id==13 then state.B[2]=4 end
 if id==23 then state.A[2]=5 end
 allowed={[id]="1"} result=nil target=nil
 N5Live=-1
 DoStart()
 if id==42 or id==48 then state.A[3]=30 end
end
local function play()
 result=nil target=nil
 local v=UnitMove("Hero")
 assert((v and result) or (not v and not result))
 return result
end
for side=0,1 do
 bot=side
 for _,r in ipairs(NSpells) do
  local id=r[1]
  setup(id)
  verify(not UnitMove("Human") and not result,"human hijack")
  verify(play()==id,"not cast "..id)
  if id==5 or id==8 then verify(target=="area","not area")
  else verify((ally[id] and target=="A") or (not ally[id] and target~="A"),"wrong side "..id) end
  spells=spells+1
  setup(id) mana=r[2]-1 verify(not play(),"mana "..id)
  setup(id) allowed={} verify(not play(),"book "..id)
 end
 for _,id in ipairs({5,8}) do
  setup(id)
  state.A[4]=10
  verify(not play(),"friendly fire")
  setup(id)
  team[1-bot]={[0]="B"}
  verify(not play(),"single target area")
  setup(id)
  local save=UnitCastAreaSpell
  UnitCastAreaSpell=nil
  verify(not play(),"area API absent")
  UnitCastAreaSpell=save
 end
 for _,id in ipairs({17,18,20}) do
  setup(id)
  state.B[2]=30 state.C[2]=30
  verify(not play(),"undead mind control")
 end
 setup(24)
 verify(play()==24 and not play(),"repeat haste")
 setup(40)
 verify(play()==40 and not play(),"repeat phantom")
 setup(40)
 state.A[2]=70 rank=0
 verify(not play(),"phantom tier")
 setup(48)
 state.A[3]=100
 verify(not play(),"full health")
 setup(18)
 state.A[4]=10
 verify(not play(),"unsafe frenzy")
 setup(3)
 state.B[2]=3 state.C[2]=3
 local old=NU[3][23]
 NU[3][23]=1
 verify(not play(),"element immune")
 NU[3][23]=old
 setup(9)
 local save=UnitCastAimedSpell
 UnitCastAimedSpell=nil
 verify(not play(),"no API")
 UnitCastAimedSpell=save
 setup(4)
 local sm=GetUnitManaPoints
 GetUnitManaPoints=nil
 verify(not play(),"mana API absent")
 GetUnitManaPoints=sm
end
assert(spells==52)
return "["..checks..","..spells.."]","Mock engine checks only."
\n"""
counts, info = run_lua(args.dll, pre+combat+'\n'+body)
print(info, counts[0], 'checks,', counts[1], 'supported spell/side combinations.')

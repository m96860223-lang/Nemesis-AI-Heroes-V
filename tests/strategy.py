"""Verify the installed Nemesis strategy using a trusted Lua 5.1 library.
Run python tests/strategy.py GAME_PATH LUA51_DLL. The game is never started.
All host callbacks and map encounters are simulated. No files are modified.
"""
import argparse
import ctypes as C
from pathlib import Path
import zipfile


PRELUDE = """
function startThread(f) assert(type(f)=="function") end
function print(...) end
io=nil os=nil package=nil require=nil loadfile=nil dofile=nil debug=nil
"""
SUITE = """
local cases={}
assert(#NStrategicWeights==238 and #NCBase==8,"unexpected forecast or faction table")
assert(#NSpells==26,"expected the 0.6.0 spell list")
local spells={}
for _,s in ipairs(NSpells) do
 assert(not spells[s[1]],"duplicate spell")
 spells[s[1]]=true
end
local known,skills=0,0
STAT_SPELL_POWER=3
function KnowHeroSpell(h,id)
 assert(GetObjectOwner(h)==2 and spells[id],"spell query for another party or unknown spell")
 known=known+1
 return id%2
end
function GetHeroStat(h,k)
 assert(GetObjectOwner(h)==2 and k==STAT_SPELL_POWER,"invalid power query")
 return 7
end
local function mastery(h,school)
 assert(GetObjectOwner(h)==2 and school>=9 and school<=12,"invalid mastery query")
 skills=skills+1
 if school==9 then return -1 end
 if school==10 then return 1 end
 if school==11 then return 2 end
 return 4
end

local errors={}
local pos,owner,units,visible,active,hold,write,flags,missing,army,allies,enemies
local function start(id)
 GetHeroSkillMastery=mastery
 known=0 skills=0
 NOrders={} NStand={} NSeen={} NCommand={} NLeader={} NRoster={} NEnemies={} NReserved={} NRole={}
 NEOrders={} NEClaims={}
 active={} hold={} flags={} write=0 missing=0
 allies={[0]="main"} enemies={[0]="foe"}
 pos={main={11,0,0},scout={10,0,0},support={10,1,0},foe={7,0,0},bait={12,0,0},
 N2town2={0,0,0},N2town1={25,0,0}}
 owner={main=2,scout=2,support=2,N2town2=2,N2town1=1,foe=1,bait=1}
 visible={foe=1,N2town2=1}
 units={main=100,scout=16,support=83,foe=35,bait=3}
 army=id
end
DAY_OF_WEEK=3 PLAYER_ACTIVE=1
function GetPlayerState(p) return 1 end
function GetPlayerHeroes(p) if p==2 then return allies else return enemies end end
function GetObjectOwner(t) return owner[t] end
function GetDate() return 5 end
function GetObjectPosition(t)
 if owner[t]==1 and visible[t]~=1 then missing=missing+1 end
 return unpack(pos[t])
end
function GetHeroCreaturesTypes(t)
 if owner[t]==1 and visible[t]~=1 then missing=missing+1 end
 return army,0,0,0,0,0,0
end
function GetHeroCreatures(t,id) return units[t] end
function IsObjectVisible(p,t) return visible[t] or 0 end
function IsObjectExists(t) return owner[t] and 1 or 0 end
function SetGameVar(k,v) flags[k]=v end
function GetPlayerResource(p,k) return 10000 end
function SetAIHeroAttractor(t,h,v)
 assert(owner[h]==2 and (v==0 or visible[t]==1),"invalid priority")
 write=write+1
 if v>0 then active[h]=t else active[h]=nil end
end
function DenyAIHeroFlee(h,v,t)
 assert(owner[h]==2 and owner[t]==1,"untargeted restriction")
 if v==1 then hold[h]=t else hold[h]=nil end
end
local function test(label,id,fn)
 start(id)
 local ok,err=pcall(fn)
 local row=cases[label] or {0,0}
 row[1]=row[1]+1
 if ok and missing==0 then row[2]=row[2]+1
 elseif #errors<6 then errors[#errors+1]=label.." "..id.." "..tostring(err) end
 cases[label]=row
end
-- All seven base tiers of every faction. Use real unit stats and the full trained model.
for _,base in ipairs(NCBase) do
 for tier=0,6 do
  local id=base+2*tier
  assert(NU[id] and NU[id][11]>0)
  test("clear_intercept",id,function()
   NTick(2) assert(active.main=="foe")
   assert(known==#NSpells and skills==4)
   for _,s in ipairs(NSpells) do
    assert(flags["N5Book_main_"..s[1]]==tostring(s[1]%2),"spell availability mismatch")
   end
   for school=9,12 do
    assert(flags["N5Book_main_rank"..school]==tostring(school-9),"mastery mismatch")
   end
   assert(flags.N5Book_main_power=="7")
  end)
  test("defend_over_bait",id,function()
   pos.main={15,0,0} pos.foe={1,0,0} pos.bait={16,0,0}
   visible.bait=1 enemies={[0]="bait","foe"}
   NTick(2) assert(active.main=="foe")
  end)
  test("rally_if_outmatched",id,function()
   units.foe=400 visible.N2town1=1
   NTick(2) assert(active.main=="N2town2" and not hold.main)
  end)
  test("scout_avoids_siege",id,function()
   visible.foe=0 visible.N2town1=1 allies={[0]="scout","main"}
   NTick(2) assert(not active.scout and active.main=="N2town1")
  end)
  test("distinct_assignments",id,function()
   allies={[0]="support","main"} visible.bait=1 enemies={[0]="bait","foe"}
   NTick(2) assert(active.main=="foe" and active.support=="bait")
  end)
  test("no_duplicate_chase",id,function()
   allies={[0]="support","main"} NTick(2)
   assert(active.main=="foe" and not active.support)
  end)
  test("stable_order",id,function()
   GetHeroSkillMastery=nil
   NTick(2) NTick(2) NTick(2) assert(write==1 and active.main=="foe")
   assert(skills==0 and flags.N5Book_main_rank12=="0")
  end)
  test("release_lost_contact",id,function()
   NTick(2) visible.foe=0 NTick(2)
   assert(not active.main and not hold.main)
  end)
  test("flee_only_good_odds",id,function()
   units.foe=15 NTick(2) assert(hold.main=="foe")
   units.foe=400 NTick(2) assert(not hold.main)
  end)
  test("distant_scout_not_decoy",id,function()
   pos.foe={27,0,0} units.foe=5
   NTick(2) assert(not active.main)
  end)
  test("visible_town_pressure",id,function()
   visible.foe=0 visible.N2town1=1 pos.N2town1={31,0,0}
   NTick(2) assert(active.main=="N2town1")
  end)
  test("guarded_town",id,function()
   pos.foe={24,0,0} units.foe=350 visible.N2town1=1
   NTick(2) assert(not active.main)
  end)
  test("other_floor",id,function()
   pos.foe[3]=1 NTick(2) assert(not active.main)
  end)
  test("human_safety",id,function()
   IsAIPlayer=function(p) return 0 end
   NTick(2) IsAIPlayer=nil
   assert(not active.main and not hold.main and not flags.N5Bot_main and known==0 and skills==0)
  end)
  IsAIPlayer=nil
  test("retire_lost_hero",id,function()
   NTick(2) allies={} owner.main=1 NTick(2)
   assert(flags.N5Bot_main=="0" and not NOrders.main)
  end)
  test("stable_commander",id,function()
   allies={[0]="support","main"} NTick(2)
   units.support=104 NTick(3)
   assert(active.main=="foe" and not active.support)
  end)
 end
end
local out={}
for name,row in pairs(cases) do out[#out+1]=name.." "..row[1].." "..row[2] end
return table.concat(out,"|"),table.concat(errors,"|")
"""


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
        if load(state, code.encode("ascii")) or call(state, 0, 2, 0):
            raise RuntimeError(get(state, -1, None).decode(errors="replace"))
        raw = get(state, -2, None).decode()
        errors = get(state, -1, None).decode()
    finally:
        close(state)
    checks = {}
    for item in sorted(raw.split("|")):
        category, total, passed = item.split()
        checks[category] = {"cases": int(total), "passed": int(passed)}
    return checks, errors.split("|") if errors else []


def summarize(rows):
    cases = sum(item["cases"] for item in rows)
    passed = sum(item["passed"] for item in rows)
    return {"cases": cases, "passed": passed, "failed": cases - passed}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path)
    parser.add_argument("dll", type=Path, help="Lua 5.1 library matching Python architecture")
    args = parser.parse_args()
    package = args.game / "UserMODs" / "Nemesis_AI_0_5.h5u"
    with zipfile.ZipFile(package) as z:
        script = z.read("Nemesis05/adventure.lua").decode("ascii")
    checks, errors = run_lua(args.dll, "\n".join((PRELUDE, script, SUITE)))
    report = summarize(checks.values())
    print("Lua 5.1, installed strategy, simulated game API, 26 spells and 4 schools")
    for test, stats in checks.items():
        print(test, stats["passed"], "/", stats["cases"])
    for error in errors:
        print(error)
    print("Total", report["passed"], "/", report["cases"])
    return int(report["failed"] != 0 or report["cases"] != 896)


if __name__ == "__main__":
    raise SystemExit(main())


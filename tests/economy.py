"""Exercise the Lua from an installed Nemesis package against both packaged maps.

The engine callbacks are mocked, including visibility and resource balances.
No game, user profile, combat scripts, or Lua map threads are started.
"""
import argparse
import ctypes as C
import hashlib
import io
import json
from pathlib import Path
import xml.etree.ElementTree as ET
import zipfile


TYPES = {
    "AdvMapMine": ("Sawmill", "Ore_Pit", "Alchemist_Lab", "Crystal_Cavern",
                   "Sulfur_Dune", "Gem_Pond", "Gold_Mine"),
    "AdvMapTreasure": ("Wood", "Ore", "Mercury", "Crystal", "Sulfur", "Gems", "Gold")
}
SPECIAL = {"Chest": 6, "Random-Any": 7, "Campfire": 7}


def fixtures(xml, number):
    root = ET.fromstring(xml)
    if root.tag != "AdvMapDesc":
        raise ValueError("Invalid map")
    positions = {}
    for tag, codes in TYPES.items():
        for obj in root.findall(f"./objects/Item/{tag}"):
            key = obj.findtext("Name")
            if not key or key in positions:
                raise ValueError("Missing or repeated economic target")
            kind = obj.find("Shared").get("href").split("#")[0].split("/")[-1].split(".")[0]
            resource = SPECIAL[kind] if kind in SPECIAL else codes.index(kind)
            x = int(obj.findtext("Pos/x"))
            y = int(obj.findtext("Pos/y"))
            floor = int(obj.findtext("Floor"))
            positions[key] = [x, y, floor, resource, int(tag == "AdvMapMine")]
    mines = sum(item[-1] for item in positions.values())
    if (len(positions), mines) != {4: (100, 14), 13: (243, 13)}[number]:
        raise ValueError("Unexpected economic inventory")
    lua = ["mapNumber=" + str(number), "objects={}"]
    for key, values in positions.items():
        lua.append(f'objects[{json.dumps(key)}]={{' + ",".join(map(str, values)) + "}")
    return "\n".join(lua), {"targets": len(positions), "mines": mines,
                             "pickups": len(positions) - mines}


PRELUDE = """
-- Keep the packaged declarations intact. Ignore both startThread requests.
function startThread(f) assert(type(f)=="function") end
function print(...) end
io=nil os=nil package=nil require=nil loadfile=nil dofile=nil debug=nil
"""

SUITE = """
local catalogue=assert(NEGoods[mapNumber])
local seen={}
for _,row in ipairs(catalogue) do
 local t=assert(objects[row[1]],"unknown Lua target")
 assert(not seen[row[1]] and t[4]==row[2] and t[5]==row[3],"map/catalogue mismatch")
 seen[row[1]]=true
end
for name in pairs(objects) do assert(seen[name],"unnamed Lua target") end
assert(NComputer(2) and not NComputer(1),"unexpected host configuration")
local limits={12,12,4,4,4,4,5000}
local counts,errors={},{}
local hero,visible,removed,owner,stock,active,resets,orders,missingStock
local function reset(t)
 NEOrders={} NEClaims={}
 visible={} removed={} owner={} active={} stock={}
 resets=0 orders=0 missingStock=false
 hero={t[1]+(t[1]<48 and 1 or -1),t[2],t[3]}
 for k=0,6 do stock[k]=limits[k+1] end
 stock[t[4]==7 and 6 or t[4]]=0
end
function GetPlayerResource(p,k)
 assert(p==2 and k>=0 and k<=6,"invalid funds query")
 if not missingStock then return stock[k] end
end
function IsObjectExists(n)
 if objects[n] and not removed[n] then return 1 end
 return 0
end
function IsObjectVisible(p,n)
 assert(p==2 and IsObjectExists(n)==1,"invalid visibility request")
 return visible[n] or 0
end
function GetObjectPosition(n)
 if n=="A" or n=="B" then return unpack(hero) end
 assert(IsObjectVisible(2,n)==1,"hidden location inspected")
 local v=objects[n]
 return v[1],v[2],v[3]
end
function GetObjectOwner(n)
 if n=="A" or n=="B" then return owner[n] or 2 end
 assert(IsObjectVisible(2,n)==1,"hidden owner inspected")
 return owner[n] or 0
end
function SetAIHeroAttractor(n,h,value)
 assert(IsObjectExists(n)==1,"order on missing object")
 assert(h=="A" or h=="B","wrong hero")
 if value==0 then
  assert(active[h]==n,"wrong order removed")
  active[h]=nil
  resets=resets+1
 else
  assert(value==1 and not active[h],"invalid priority or previous order retained")
  assert(IsObjectVisible(2,n)==1,"hidden target")
  assert(owner[n]~=2 and owner[h]~=1,"wrong owner")
  active[h]=n
  orders=orders+1
 end
end
local function verify(label, name, test)
 local t=objects[name]
 reset(t)
 visible[name]=1
 local ok,reason=pcall(test,name,t)
 if not counts[label] then counts[label]={0,0} end
 local row=counts[label]
 row[1]=row[1]+1
 if ok then row[2]=row[2]+1
 elseif #errors<5 then errors[#errors+1]=label.." "..name.." "..tostring(reason) end
end
local function expect(target,day,threat,which)
 local h=which or "A"
 NEconomy(h,2,day or 1,threat)
 assert(active[h]==target and NEOrders[h]==target,"unexpected target")
end
local function distance(t,d)
 hero[1]=t[1]+(t[1]<48 and d or -d)
end
for _,row in ipairs(catalogue) do
 local n=row[1]
 verify("visible_deficit",n,function(k) expect(k,1,0) end)
 verify("reserves_met",n,function()
  for j=0,6 do stock[j]=limits[j+1] end
  expect(nil)
 end)
 verify("hidden",n,function(k) visible[k]=0 expect(nil) end)
 verify("wrong_floor",n,function() hero[3]=1-hero[3] expect(nil) end)
 verify("distance_boundary",n,function(k,t)
  local d=t[5]==1 and 14 or 9
  distance(t,d) expect(k)
  distance(t,d+1) expect(nil,2) assert(resets==1)
 end)
 verify("threat_cancels",n,function(k)
  expect(k) expect(nil,1,1) expect(nil,2,"enemy")
  assert(resets==1 and not NEClaims[k]) expect(k,3)
 end)
 verify("lost_visibility",n,function(k)
  expect(k) visible[k]=0 expect(nil,2) assert(resets==1 and not NEClaims[k])
 end)
 verify("replenished",n,function(k)
  expect(k) for j=0,6 do stock[j]=limits[j+1] end
  expect(nil,2) assert(resets==1 and not NEClaims[k])
 end)
 verify("same_day_claim",n,function(k)
  expect(k) expect(k) expect(nil,1,nil,"B")
  assert(orders==1 and resets==0)
  expect(nil,1,1) expect(k,1,nil,"B")
 end)
 verify("human_excluded",n,function()
  owner.A=1 NEconomy("A",1,1,nil) expect(nil)
  assert(orders==0)
 end)
 verify("unknown_balance",n,function() missingStock=true expect(nil) end)
 if row[2]~=7 then
  verify("different_deficit",n,function(k,t)
   stock[t[4]]=limits[t[4]+1] stock[(t[4]+1)%7]=0 expect(nil)
  end)
 end
 if row[3]==1 then
  verify("mine_captured",n,function(k)
   owner[k]=1 expect(k) owner[k]=2 expect(nil,2)
   assert(resets==1 and not NEClaims[k])
  end)
 else
  verify("pickup_consumed",n,function(k)
   expect(k) removed[k]=true active.A=nil expect(nil,2)
   assert(resets==0 and not NEClaims[k])
  end)
 end
 -- Competing real targets on the same floor. Allow a newly visible closer
 -- target to replace the first, then hide it and verify an orderly fallback.
 local a=objects[n]
 if a[5]==0 and a[4]<7 then
  for _,other in ipairs(catalogue) do
   local m=other[1]
   local b=objects[m]
   local d=(a[1]-b[1])^2+(a[2]-b[2])^2
   if b[5]==0 and b[4]==a[4] and b[3]==a[3] and d>=4 and d<=81 then
    verify("closer_replaces",n,function(k,t)
     hero={t[1],t[2],t[3]} visible[k]=0 visible[m]=1 expect(m)
     visible[k]=1 expect(k,2) visible[k]=0 expect(m,3)
     assert(resets==2 and orders==3)
    end)
    break
   end
  end
 end
end
for _,api in ipairs({"IsObjectVisible","GetObjectPosition","GetObjectOwner","GetPlayerResource","NComputer"}) do
 local original=_G[api]
 verify("missing_api",catalogue[1][1],function(k)
  expect(k) _G[api]=nil expect(nil,2) assert(resets==1)
 end)
 _G[api]=original
end
local report={}
for name,row in pairs(counts) do report[#report+1]=name.." "..row[1].." "..row[2] end
return table.concat(report,"|"),table.concat(errors,"|")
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
    parser.add_argument("dll", type=Path, help="Lua 5.1 runtime library matching Python architecture")
    args = parser.parse_args()
    dll = args.dll
    package = args.game / "UserMODs/Nemesis_AI_0_5.h5u"
    payload = package.read_bytes()
    maps = {}
    with zipfile.ZipFile(io.BytesIO(payload)) as z:
        adventure = z.read("Nemesis05/adventure.lua").decode("ascii")
        for number in (4, 13):
            key = f"A2M{number}"
            data, meta = fixtures(z.read(f"Maps/Multiplayer/{key}/map.xdb"), number)
            checks, errors = run_lua(dll, "\n".join((PRELUDE, adventure, data, SUITE)))
            maps[key] = dict(meta, **summarize(checks.values()), checks=checks)
            if errors:
                maps[key]["errors"] = errors
    result = {"package": package.name, "sha256": hashlib.sha256(payload).hexdigest(),
              "scope": "Lua 5.1, packaged adventure code and XML, simulated game API, no engine",
              **summarize(maps.values()), "maps": maps}
    print(result["scope"])
    for name, row in maps.items():
        print(name, row["passed"], "/", row["cases"], row.get("errors", ""))
    print("Total", result["passed"], "/", result["cases"])
    return int(result["failed"] != 0)


if __name__ == "__main__":
    raise SystemExit(main())

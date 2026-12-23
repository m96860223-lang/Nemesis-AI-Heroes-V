local bot=1
local pack={}
local status={}
local mana=0
local power=0
local ranks={}
local modes={}
local result=nil
local active=nil
local book={}
function GetGameVar(key) return status[key] or "" end
function SetGameVar(k,v) status[k]=v end
function GetHeroStat(h,k) return power end
function GetHeroSkillMastery(h,k) return ranks[k] or 0 end
function KnowHeroSpell(h,id) return book[id] end
function GetHost(side) if side==bot then return COMPUTER end return HUMAN end
function GetHero(side) return "Hero" end
function GetHeroName(h) return "Hero" end
function GetUnitSide(a) if a=="Hero" then return bot end return pack[a][2] end
function GetUnitType(a) if a=="Hero" then return HERO end return CREATURE end
function GetUnits(s,k) return modes[s] end
function GetCreatureType(a) return pack[a][3] end
function GetCreatureNumber(a) return pack[a][4] end
function GetUnitManaPoints(a) if a=="Hero" then return mana end return 0 end
function GetUnitPosition(a) return pack[a][5],pack[a][6] end
function accept(a,res)
 assert(result==nil and active==a and GetUnitSide(a)==bot)
 result=res
end
function commandShot(a,b) accept(a,"shot "..b) end
function commandMoveAttack(a,b,x,y,chk) accept(a,"hit "..b) end
function UnitCastAimedSpell(a,s,b) accept(a,"cast "..s.." "..b) end
function UnitCastAreaSpell(a,s,x,y) accept(a,"area "..s.." "..x.." "..y) end
function begin(s,p,skills,spells)
 bot=s power=p ranks=skills book=spells
 status={N5Enabled="1",N5Bot_Hero="1"}
 N5Live=-1 NShotsUsed={} NCastHistory={} N6Clock={} N6Duration={}
 pack={} modes={[0]={},[1]={}}
 NBook("Hero")

end
function act(actor,points,team)
 active=actor mana=points
 modes={[0]={},[1]={}} pack={} result=nil
 for _,v in ipairs(team) do
  local h=v[1]
  pack[h]=v
  table.insert(modes[v[2]],h)
 end
 if N5Live==-1 then DoStart() assert(N5Live==bot) end
 local r=UnitMove(actor)
 assert((r and result) or (not r and not result))
 return result or "native"
end

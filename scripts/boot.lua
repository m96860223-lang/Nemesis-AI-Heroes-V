-- Single-player opt-in. Let the original handler run in all unrelated battles.
N5Live=-1
function N5Boot()
 if N5Live~=-1 or not GetGameVar or GetGameVar("N5Enabled")~="1" then return end
 local s=ATTACKER
 if GetHost(DEFENDER)==COMPUTER then s=DEFENDER end
 if GetHost(s)~=COMPUTER or GetHost(1-s)~=HUMAN then return end
 local h=GetHero(s)
 if not h then return end
 local name=GetHeroName(h)
 if not name or GetGameVar("N5Bot_"..name)~="1" then return end
 N5Live=s
 N6Start(s)
 print("N5_BOT ",name," ",s)
end
function Start() N5Boot() end
N5Standard=UnitMove
function UnitMove(n)
 if N5Live==-1 then N5Boot() end
 if N5Live~=-1 then N6Begin(n) end
 if N5Live~=-1 and GetUnitSide(n)==N5Live then
  print("N5_TURN ",n)
  if IsCreature(n) then
   local r=NAct(n,N5Live)
   if not r then N6Reserve(n) end
   return r
  end
  if IsHero(n) then
   local r=NHeroCast(n,N5Live)
   return r
  end
 end
 local other=N5Standard(n)
 return other
end

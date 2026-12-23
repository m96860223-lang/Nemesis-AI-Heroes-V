using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Xml.Linq;

// Uses only .NET Framework. No redistribution of the game's combat loader or maps.
static class Package
{
    const string FileName = "Nemesis_AI_0_5.h5u";
    const string Prefix = "Nemesis05/";
    const string Owner = Prefix + "installer.txt";
    const string Startup = "scripts/combat-startup.lua";
    const string Version = "scripts/advmap-startup.lua";
    const string Map4 = "Maps/Multiplayer/A2M4/map.xdb";
    const string Map13 = "Maps/Multiplayer/A2M13/map.xdb";
    static readonly UTF8Encoding Utf8 = new UTF8Encoding(false, true);
    static readonly Dictionary<string,string> Expected = new Dictionary<string,string> {
        {Map4, "a68b3e9bbd7a9eea53d7808e5f31f2be87d558246d63462daee7a000053f8f0c"},
        {Map13,"07010e5be04d9e4c61b8637c0ffeb39e45a666ad0eed1478fb9e21b8069be4a2"},
        {Startup,"7d9e99b4ce3c8f241a663962add8eab452089606aefac8fdd90cc7dbd9f60bbc"},
        {Version,"9f842855414b2a96acdb3170c000bd8eabeed1485210ffcc9cfa1f6b954a5416"}
    };
    static void Check(bool ok, string error)
    {
        if (!ok) throw new InvalidDataException(error);
    }
    static string Hash(byte[] bytes)
    {
        using (var h = SHA256.Create())
            return BitConverter.ToString(h.ComputeHash(bytes)).Replace("-", "").ToLowerInvariant();
    }
    static byte[] Read(Stream stream, long count)
    {
        Check(count > 0 && count <= 2097152, "Недопустимый размер файла.");
        var bytes = new byte[(int)count];
        for (int n=0; n<bytes.Length;) {
            int got = stream.Read(bytes,n,bytes.Length-n);
            if (got==0) throw new EndOfStreamException();
            n+=got;
        }
        return bytes;
    }

    // The original data.pak contains 84312 entries, but its 16-bit ZIP entry count wraps.
    // Read the central directory by its byte length. Never extract paths from a PAK.
    static void LoadPak(string path, Dictionary<string,byte[]> result)
    {
        using (var f = File.OpenRead(path))
        using (var r = new BinaryReader(f)) {
            const string bad = "Не удалось прочитать оригинальный PAK версии 3.1.";
            int length=(int)Math.Min(65557L,f.Length);
            f.Position=f.Length-length;
            byte[] tail=r.ReadBytes(length);
            int i=length-22;
            while (i>=0 && (BitConverter.ToUInt32(tail,i)!=0x06054b50 ||
                   i+22+BitConverter.ToUInt16(tail,i+20)!=length)) i--;
            Check(i>=0,bad);
            long start=BitConverter.ToUInt32(tail,i+16);
            long end=start+BitConverter.ToUInt32(tail,i+12);
            Check(end==f.Length-length+i && end-start<=33554432,bad);
            f.Position=start;
            var found=new HashSet<string>();
            while (f.Position<end) {
                Check(r.ReadUInt32()==0x02014b50,bad);
                f.Position+=6;
                int method=r.ReadUInt16();
                f.Position+=8;
                uint size=r.ReadUInt32(), unpacked=r.ReadUInt32();
                int nameLength=r.ReadUInt16(), extra=r.ReadUInt16(), comment=r.ReadUInt16();
                f.Position+=8;
                long offset=r.ReadUInt32();
                string name=Encoding.ASCII.GetString(r.ReadBytes(nameLength));
                long next=f.Position+extra+comment;
                Check(next<=end,bad);
                if (Expected.ContainsKey(name)) {
                    Check(found.Add(name) && offset+30<start && (method==0 || method==8),bad);
                    f.Position=offset;
                    Check(r.ReadUInt32()==0x04034b50,bad);
                    f.Position+=22;
                    int skip=r.ReadUInt16()+r.ReadUInt16();
                    f.Position+=skip;
                    Check(f.Position+size<=start,bad);
                    byte[] blob=Read(f,size);
                    if (method==8)
                        using (var d=new DeflateStream(new MemoryStream(blob),CompressionMode.Decompress)) {
                            blob=Read(d,unpacked);
                            Check(d.ReadByte()==-1,bad);
                        }
                    result[name]=blob;
                }
                f.Position=next;
            }
        }
    }

    static Dictionary<string,byte[]> Originals(string game)
    {
        var originals=new Dictionary<string,byte[]>();
        foreach(string pak in new[]{"data.pak","a2p1-data.pak"}) {
            string path=Path.Combine(game,"data",pak);
            Check(File.Exists(path), "Выберите папку Heroes V «Повелители Орды» 3.1 с файлом data\\"+pak);
            LoadPak(path,originals);
        }
        foreach(var kv in Expected)
            Check(originals.ContainsKey(kv.Key) && Hash(originals[kv.Key])==kv.Value,
                  "Нужны совместимые данные версии 3.1. Не совпадает "+kv.Key);
        return originals;
    }

    static byte[] Map(byte[] xml, int number)
    {
        var root=XElement.Parse(Utf8.GetString(xml),LoadOptions.PreserveWhitespace);
        const string bad="Неожиданная структура карты.";
        var script=root.Element("MapScript");
        Check(root.Name=="AdvMapDesc" && script!=null && !script.HasAttributes && !script.HasElements,bad);
        script.SetAttributeValue("href","/Nemesis05/adventure.xdb#xpointer(/Script)");
        var players=root.Element("players").Elements("Item").ToArray();
        Check(players.Count(x=>(string)x.Element("ActivePlayer")=="true")==2,bad);
        int targets=0, mines=0;
        var towns = new HashSet<string>();
        foreach (var obj in root.Element("objects").Elements("Item").Elements()) {
            string tag=obj.Name.LocalName, id;
            if (tag=="AdvMapTown") {
                string player=(string)obj.Element("PlayerID");
                Check((player=="PLAYER_1" || player=="PLAYER_2") && towns.Add(player),bad);
                id="N2town"+player.Substring(7);
            } else if (tag=="AdvMapTreasure" || tag=="AdvMapMine") {
                if (tag=="AdvMapMine") mines++;
                id="NE"+number+"_"+(++targets);
            } else continue;
            Check((string)obj.Element("Name")=="",bad);
            obj.Element("Name").Value=id;
        }
        Check(towns.Count==2 && targets==(number==4?100:243) && mines==(number==4?14:13),bad);
        for(int p=0;p<2;p++) {
            Check((string)players[p].Element("ActivePlayer")=="true",bad);
            players[p].Element("CanBeHumanPlayer").Value=p==0?"true":"false";
            players[p].Element("CanBeComputerPlayer").Value=p==1?"true":"false";
        }
        return Utf8.GetBytes("<?xml version=\"1.0\" encoding=\"utf-8\"?>\n"+root.ToString(SaveOptions.DisableFormatting));
    }

    static string Script(string file, string signature)
    {
        string path=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"scripts",file+".lua");
        string text=File.ReadAllText(path,Utf8).Replace("\r\n","\n").Trim();
        Check(text.Contains(signature) && !text.Contains("\0"),"Проверьте содержимое scripts\\"+file+".lua");
        return text+"\n";
    }

    static string Identity(Dictionary<string,byte[]> entries)
    {
        var lines=entries.Where(kv=>kv.Key!=Owner).OrderBy(kv=>kv.Key,StringComparer.Ordinal)
                         .Select(kv=>kv.Key+" "+Hash(kv.Value));
        return "Nemesis AI local installer v1\n"+String.Join("\n",lines)+"\n";
    }
    static Dictionary<string,byte[]> Build(Dictionary<string,byte[]> src)
    {
        string a=Script("adventure","function NEconomy(");
        if (!a.StartsWith("N3FixedHosts=1\n",StringComparison.Ordinal)) a="N3FixedHosts=1\n"+a;
        string c=Script("combat","function NAct(");
        string boot=Script("boot","function UnitMove(");
        var entries=new Dictionary<string,byte[]> {
            {Map4,Map(src[Map4],4)}, {Map13,Map(src[Map13],13)},
            {Prefix+"combat.lua",Utf8.GetBytes(c)}, {Prefix+"adventure.lua",Utf8.GetBytes(a)},
            {Startup,src[Startup].Concat(Utf8.GetBytes("\n"+c+boot)).ToArray()}
        };
        foreach(string name in new[]{"combat","adventure"})
            entries.Add(Prefix+name+".xdb",Utf8.GetBytes("<?xml version=\"1.0\" encoding=\"UTF-8\"?><Script><FileName href=\"/Nemesis05/"+name+".lua\"/><ScriptText/></Script>"));
        entries.Add(Owner,Utf8.GetBytes(Identity(entries)));
        return entries;
    }
    static string Existing(string path)
    {
        const string foreign="Файл мода изменён или создан другим установщиком. Замена и удаление отменены.";
        var contents=new Dictionary<string,byte[]>();
        using(var z=ZipFile.OpenRead(path)) {
            Check(z.Entries.Count==8,foreign);
            foreach(var entry in z.Entries)
                using(var stream=entry.Open()) contents.Add(entry.FullName,Read(stream,entry.Length));
        }
        string manifest=Identity(contents);
        Check(contents.ContainsKey(Owner) && contents.ContainsKey(Startup) && contents.ContainsKey(Map4) &&
              contents.ContainsKey(Map13) && Utf8.GetString(contents[Owner])==manifest,foreign);
        return manifest;
    }
    static void Safe(string path)
    {
        try {
            Check((File.GetAttributes(path)&FileAttributes.ReparsePoint)==0,"Нельзя изменять файлы через ссылку или точку подключения.");
        } catch (FileNotFoundException) {} catch (DirectoryNotFoundException) {}
    }
    static string Backup(string game)
    {
        string dir=Path.Combine(game,"NemesisBackups");
        Safe(dir);
        Directory.CreateDirectory(dir);
        return Path.Combine(dir,FileName+"."+DateTime.UtcNow.ToString("yyyyMMdd-HHmmss",CultureInfo.InvariantCulture)+"."+Guid.NewGuid().ToString("N")+".bak");
    }
    // The local animation fix lives beside the data packages. It cannot replace
    // any map or script, so allow it only when every entry is an animation.
    static bool OnlyAnimations(string path)
    {
        const string prefix="bin/animations/";
        using(var z=ZipFile.OpenRead(path)) {
            if(z.Entries.Count==0) return false;
            foreach(var e in z.Entries) {
                Guid id;
                string n=e.FullName.Replace('\\','/');
                if(!n.StartsWith(prefix,StringComparison.OrdinalIgnoreCase) ||
                   !Guid.TryParseExact(n.Substring(prefix.Length),"D",out id)) return false;
            }
        }
        return true;
    }
    static void CheckConflicts(string game, string mods, string dest)
    {
        var eq=StringComparer.OrdinalIgnoreCase;
        string data=Path.Combine(game,"data");
        foreach (var dir in new[]{mods,data}) {
            if(!Directory.Exists(dir)) continue;
            foreach(string path in Directory.GetFiles(dir)) {
                if(eq.Equals(path,dest)) continue; // Independently checked by Existing.
                string name=Path.GetFileName(path);
                string ext=Path.GetExtension(name);
                if(!eq.Equals(ext,".h5u") && !eq.Equals(ext,".pak")) continue;
                if(eq.Equals(dir,data) && eq.Equals(name,"Nemesis_AnimationFix.pak") && OnlyAnimations(path)) continue;
                if(name.StartsWith("Nemesis",StringComparison.OrdinalIgnoreCase) ||
                   eq.Equals(name,"N5trial.pak") || eq.Equals(name,"N3test.pak") || eq.Equals(name,"Cup.h5u"))
                    throw new InvalidDataException("Конфликт модов. Уберите этот файл из папки игры перед установкой.\n"+path);
            }
        }
    }
    public static string Run(string action,string folder)
    {
        Check(!String.IsNullOrWhiteSpace(folder) && Directory.Exists(folder),"Укажите папку установленной игры.");
        string game=Path.GetFullPath(folder);
        string mods=Path.Combine(game,"UserMODs"), dest=Path.Combine(mods,FileName);
        Safe(game); Safe(mods); Safe(dest);
        if(action=="inspect") { Originals(game); return "Совместимые данные Heroes V 3.1."; }
        string old=File.Exists(dest)?Existing(dest):null;
        if(action=="uninstall") {
            if(old==null) return "Мод уже отсутствует.";
            string saved=Backup(game);
            File.Move(dest,saved);
            return "Мод отключён. Резервная копия\n"+saved;
        }
        Check(action=="install" || action=="verify","Команды: install, verify, uninstall, inspect.");
        CheckConflicts(game,mods,dest);
        var entries=Build(Originals(game));
        string id=Identity(entries);
        if(old==id) return "Установленная версия проверена. Все файлы совпадают.";
        Check(action=="install","Эта версия мода не установлена.");
        Directory.CreateDirectory(mods);
        string temp=Path.Combine(mods,".nemesis-"+Guid.NewGuid().ToString("N")+".tmp");
        bool created=false;
        try {
            using(var output=new FileStream(temp,FileMode.CreateNew,FileAccess.Write,FileShare.None)) {
                created=true;
                using(var zip=new ZipArchive(output,ZipArchiveMode.Create))
                    foreach(var kv in entries)
                        using(var dst=zip.CreateEntry(kv.Key,CompressionLevel.Optimal).Open())
                            dst.Write(kv.Value,0,kv.Value.Length);
            }
            Check(Existing(temp)==id,"Ошибка проверки собранного мода.");
            CheckConflicts(game,mods,dest);
            if(old==null) {
                File.Move(temp,dest);
                return "Nemesis установлен.\n"+dest;
            }
            string backup=Backup(game);
            Safe(dest);
            Check(Existing(dest)==old,"Файл мода изменился во время установки.");
            File.Replace(temp,dest,backup);
            return "Nemesis обновлён. Предыдущая версия сохранена.\n"+backup;
        } finally {
            if(created && File.Exists(temp)) File.Delete(temp);
        }
    }
}

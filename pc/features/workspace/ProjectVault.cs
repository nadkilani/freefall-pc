using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Threading;

// No watcher. Only an explicit snapshot reads bytes. All metadata including
// paths lives inside the protected payload. Recovery never writes in place.
sealed class ProjectVault {
    public sealed class Version {
        public string Root;
        public Dictionary<string,byte[]> Files=new Dictionary<string,byte[]>(StringComparer.OrdinalIgnoreCase);
    }
    readonly string folder;
    const int Limit=32*1024*1024;
    static readonly string[] Types={".txt",".md",".csv",".docx",".pptx",".xlsx"};
    public ProjectVault(string root){folder=Path.Combine(root,"project-history");}
    public string[] List(){
        return !Directory.Exists(folder)?new string[0]:Directory.GetFiles(folder,"*.jmhistory")
            .OrderByDescending(f=>f,StringComparer.OrdinalIgnoreCase).ToArray();
    }
    static void Regular(string path){
        var info=new DirectoryInfo(path);
        if(info.FullName.StartsWith(@"\\") || new DriveInfo(info.Root.FullName).DriveType!=DriveType.Fixed)
            throw new IOException("Choose a folder on a local disk.");
        for(;info!=null;info=info.Parent)
            if((info.Attributes&FileAttributes.ReparsePoint)!=0)throw new IOException("Choose a folder without links.");
    }
    static void CheckName(string name){
        if(String.IsNullOrWhiteSpace(name) || name.Length>230 || Path.IsPathRooted(name) ||
           name.Split('\\','/').Any(s=>s.Length==0 || s.EndsWith(".") || s.EndsWith(" ") ||
             s.IndexOfAny(Path.GetInvalidFileNameChars())>=0) ||
           !Types.Contains(Path.GetExtension(name),StringComparer.OrdinalIgnoreCase))throw new InvalidDataException();
    }
    public static Version ReadFolder(string root,CancellationToken stop){
        return Scan(root,stop,null);
    }
    public static IEnumerable<string> CompareFolder(Version before,CancellationToken stop){
        return Compare(before,Scan(before.Root,stop,before));
    }
    public static Version Remaining(string root,CancellationToken stop,string[] excluded){
        return Scan(root,stop,null,new HashSet<string>(excluded,StringComparer.OrdinalIgnoreCase));
    }
    static Version Scan(string root,CancellationToken stop,Version before,HashSet<string> excluded=null){
        Regular(root);
        var path=Path.GetFullPath(root).TrimEnd('\\')+"\\";
        if(path==Path.GetPathRoot(path))throw new IOException("Choose a project folder, not a drive.");
        var v=new Version{Root=path};
        int total=0,visited=0;
        var dirs=new Stack<string>();dirs.Push(path);
        while(dirs.Count!=0){
            string dir=dirs.Pop();Regular(dir);
            foreach(string f in Directory.EnumerateFileSystemEntries(dir)){
                stop.ThrowIfCancellationRequested();
                if(++visited>5000)throw new IOException("Choose a smaller project folder.");
                var attr=File.GetAttributes(f);
                if((attr&(FileAttributes.Hidden|FileAttributes.System|FileAttributes.ReparsePoint|FileAttributes.Offline))!=0)continue;
                if((attr&FileAttributes.Directory)!=0){dirs.Push(f);continue;}
                if(!Types.Contains(Path.GetExtension(f),StringComparer.OrdinalIgnoreCase) || Path.GetFileName(f).StartsWith("~$"))continue;
                var key=f.Substring(path.Length);CheckName(key);
                if(excluded!=null && excluded.Contains(key))continue;
                // Only equal-length snapshot entries need a byte comparison.
                byte[] saved;
                if(before!=null && (!before.Files.TryGetValue(key,out saved) || new FileInfo(f).Length!=saved.Length)){
                    v.Files.Add(key,null);continue;
                }
                using(var stream=new FileStream(f,FileMode.Open,FileAccess.Read,FileShare.Read)){
                    if(stream.Length>Limit-total || (before==null && v.Files.Count>=150))throw new IOException("Choose up to 150 supported files totaling 32 MB.");
                    var bytes=new BinaryReader(stream).ReadBytes((int)stream.Length);
                    if(bytes.Length!=stream.Length)throw new IOException("A file changed. Retry when editing is finished.");
                    total+=bytes.Length;v.Files.Add(key,bytes);
                }
            }
        }
        return v;
    }
    public string Save(Version v){
        if(v.Files.Count==0)throw new IOException("No supported files found.");
        if(List().Length>=12)throw new IOException("Delete an older version before saving a thirteenth.");
        byte[] data;
        using(var stream=new MemoryStream())
        using(var w=new BinaryWriter(stream,Encoding.UTF8)){
            w.Write(1);w.Write(v.Root);w.Write(v.Files.Count);
            foreach(var item in v.Files){CheckName(item.Key);w.Write(item.Key);w.Write(item.Value.Length);w.Write(item.Value);}
            w.Flush();data=ProtectedData.Protect(stream.ToArray(),null,DataProtectionScope.CurrentUser);
        }
        Directory.CreateDirectory(folder);Regular(folder);
        string path=Path.Combine(folder,DateTime.UtcNow.ToString("yyyy-MM-dd"+" HH-mm-ss-fff")+" UTC.jmhistory");
        string temp=path+"."+Guid.NewGuid().ToString("N");
        try{
            using(var file=new FileStream(temp,FileMode.CreateNew,FileAccess.Write,FileShare.None)){
                file.Write(data,0,data.Length);file.Flush(true);
            }
            File.Move(temp,path);return path;
        }finally{if(File.Exists(temp))File.Delete(temp);}
    }
    public Version Load(string path){
        Regular(folder);
        if(!List().Contains(path) || new FileInfo(path).Length>Limit+512000 ||
            (File.GetAttributes(path)&FileAttributes.ReparsePoint)!=0)throw new InvalidDataException();
        byte[] data=ProtectedData.Unprotect(File.ReadAllBytes(path),null,DataProtectionScope.CurrentUser);
        using(var r=new BinaryReader(new MemoryStream(data),Encoding.UTF8)){
            if(r.ReadInt32()!=1)throw new InvalidDataException();
            var v=new Version{Root=r.ReadString()};
            int count=r.ReadInt32(),left=Limit;
            if(count<1 || count>150)throw new InvalidDataException();
            for(int i=0;i<count;i++){
                string name=r.ReadString();CheckName(name);
                int n=r.ReadInt32();
                if(n<0 || n>left)throw new InvalidDataException();
                var bytes=r.ReadBytes(n);
                if(bytes.Length!=n)throw new EndOfStreamException();
                v.Files.Add(name,bytes);left-=n;
            }
            return v;
        }
    }
    public static IEnumerable<string> Compare(Version before,Version after){
        var names=after.Files.Keys.ToDictionary(name=>name,StringComparer.OrdinalIgnoreCase);
        foreach(var f in before.Files.Keys.Union(after.Files.Keys,StringComparer.OrdinalIgnoreCase).OrderBy(x=>x)){
            if(!before.Files.ContainsKey(f))yield return "+   Added     "+f;
            else if(!after.Files.ContainsKey(f))yield return "−   Missing     "+f;
            else{
                if(names[f]!=f)yield return "~   Renamed     "+f+" → "+names[f];
                if(after.Files[f]==null || !before.Files[f].SequenceEqual(after.Files[f]))yield return "~   Changed     "+names[f];
            }
        }
    }
    public static string Restore(Version v,string destination,CancellationToken stop){
        Regular(destination);
        var path=Path.Combine(destination,"Recovered "+Guid.NewGuid().ToString("N").Substring(0,10));
        if(Directory.Exists(path))throw new IOException();
        foreach(var item in v.Files){
            stop.ThrowIfCancellationRequested();CheckName(item.Key);
            var output=Path.Combine(path,item.Key);
            var parent=Path.GetDirectoryName(output);
            Directory.CreateDirectory(parent);Regular(parent);
            using(var f=new FileStream(output,FileMode.CreateNew,FileAccess.Write,FileShare.None))
                f.Write(item.Value,0,item.Value.Length);
        }
        return path;
    }
}

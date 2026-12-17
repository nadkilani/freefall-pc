using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Web.Script.Serialization;

// One writer per open workspace. The exclusive lock also protects against a
// second portable copy. Publish the new in-memory state only after replacement.
sealed partial class Notebook : IDisposable {
    public sealed partial class Note {
        public string Id, Title, Body, Updated;
        public int Number=1;
        public string Source="Editor";
        public List<Revision> History=new List<Revision>();
    }
    public sealed class Revision {
        public string Title, Body, Updated, Source;
        public int Number;
    }
    public sealed partial class Data {
        public int Version=4;
        public List<Note> Notes=new List<Note>();
    }
    readonly JavaScriptSerializer serializer=new JavaScriptSerializer{MaxJsonLength=8000000};
    readonly string path;
    readonly FileStream lease;
    Data current;
    public Notebook(string folder){
        Directory.CreateDirectory(folder);
        path=Path.Combine(folder,"workspace.dat");
        lease=new FileStream(path+".lock",FileMode.OpenOrCreate,FileAccess.ReadWrite,FileShare.None);
        try{
            current=new Data();
            if(File.Exists(path)){
                var bytes=ProtectedData.Unprotect(File.ReadAllBytes(path),null,DataProtectionScope.CurrentUser);
                current=serializer.Deserialize<Data>(Encoding.UTF8.GetString(bytes));
                if(current==null || current.Version<1 || current.Version>4 || current.Notes==null ||
                   current.Notes.Any(n=>n==null || n.Title==null || n.Body==null || n.Id==null))
                    throw new InvalidDataException();
            }
        }catch{lease.Dispose();throw;}
    }
    public void Dispose(){lease.Dispose();}
    void Change(Action<Data> change,bool keepNotes=false){
        var next=serializer.Deserialize<Data>(serializer.Serialize(current));
        next.Version=4;
        change(next);
        if(keepNotes)next.Notes=current.Notes;
        var bytes=ProtectedData.Protect(Encoding.UTF8.GetBytes(serializer.Serialize(next)),null,DataProtectionScope.CurrentUser);
        string temp=path+"."+Guid.NewGuid().ToString("N");
        try{
            using(var f=new FileStream(temp,FileMode.CreateNew,FileAccess.Write,FileShare.None)){
                f.Write(bytes,0,bytes.Length);
                f.Flush(true);
            }
            if(File.Exists(path))File.Replace(temp,path,null);
            else File.Move(temp,path);
            current=next;
        }finally{if(File.Exists(temp))File.Delete(temp);}
    }
    public IEnumerable<Note> Find(string query){
        var words=query.Split((char[])null,StringSplitOptions.RemoveEmptyEntries);
        return current.Notes.Where(n=>words.All(w=>n.Title.IndexOf(w,StringComparison.OrdinalIgnoreCase)>=0 ||
            n.Body.IndexOf(w,StringComparison.OrdinalIgnoreCase)>=0));
    }
    public Note Save(Note original,string title,string body,string source="Editor"){
        title=title.Trim();
        if(title.Length==0 || title.Length>100 || body.Length>32000)throw new ArgumentException();
        var note=new Note{Id=original==null?Guid.NewGuid().ToString("N"):original.Id,
            Title=title,Body=body,Updated=DateTime.UtcNow.ToString("o"),Source=source};
        if(original!=null && !current.Notes.Contains(original))throw new InvalidOperationException();
        if(original!=null){
            note.Number=checked(original.Number+1);
            note.History.Add(new Revision{Number=original.Number,Title=original.Title,Body=original.Body,
                Updated=original.Updated,Source=original.Source});
            note.History.AddRange(original.History.Take(19));
        }
        Change(data=>{
            data.Notes.RemoveAll(n=>n.Id==note.Id);
            data.Notes.Insert(0,note);
        });
        return note;
    }
    public void Remove(Note note){
        Change(data=>data.Notes.RemoveAll(n=>note==null || n.Id==note.Id));
    }
}

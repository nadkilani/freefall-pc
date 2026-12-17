using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using Microsoft.Win32.SafeHandles;

// The checkpoint is durable before a write. Validate and write through the
// SAME exclusive handle. A process crash can interrupt an in-place write.
// A partial file is never silently treated as either side of an edit.
sealed partial class Notebook {
    public sealed partial class Data {
        public List<FileEdit> Files=new List<FileEdit>();
    }
    public sealed class FileEdit {
        public string Path,When;
        public byte[] Before,After;
    }
    public FileEdit[] FileHistory(){return current.Files.ToArray();}
    public void ClearFiles(){Change(d=>d.Files.Clear(),true);}
    public FileEdit WriteChecked(string path,byte[] expected,byte[] content){
        if(expected.SequenceEqual(content))throw new InvalidOperationException("The file already has this text.");
        if(current.Files.Count>=20)throw new InvalidOperationException("Review and clear file history before another write.");
        LocalText.Decode(content);
        using(var file=LocalText.Open(path,true)){
            var original=LocalText.Bytes(file);
            if(!original.SequenceEqual(expected))throw new InvalidOperationException("The file changed. Read it again before writing.");
            var edit=new FileEdit{Path=path,When=DateTime.UtcNow.ToString("o"),Before=original,After=content};
            Change(d=>d.Files.Insert(0,edit),true);
            try{Put(file,content);}
            catch(IOException){
                Put(file,original);
                throw;
            }
            return edit;
        }
    }
    static void Put(FileStream file,byte[] content){
        file.Position=0;file.Write(content,0,content.Length);
        file.SetLength(content.Length);file.Flush(true);
        if(!LocalText.Bytes(file).SequenceEqual(content))throw new IOException();
    }
}

static class LocalText {
    const int MaxBytes=128003;
    static readonly UTF8Encoding Utf8=new UTF8Encoding(false,true);
    static readonly byte[] Bom={239,187,191};
    [StructLayout(LayoutKind.Sequential)]
    struct Info {
        public uint Attributes,CreatedLow,CreatedHigh,ReadLow,ReadHigh,WriteLow,WriteHigh,
            Volume,SizeHigh,SizeLow,Links,IndexHigh,IndexLow;
    }
    [DllImport("kernel32.dll",SetLastError=true)]
    static extern bool GetFileInformationByHandle(SafeFileHandle file,out Info info);
    public static FileStream Open(string path,bool write){
        if(String.IsNullOrEmpty(path) || path.Length<4 || path[1]!=':' || path[2]!='\\' ||
            path.IndexOf(':',2)>=0 || !String.Equals(Path.GetFullPath(path),path,StringComparison.Ordinal) ||
            !new[]{".txt",".md"}.Contains(Path.GetExtension(path),StringComparer.OrdinalIgnoreCase) ||
            new DriveInfo(Path.GetPathRoot(path)).DriveType!=DriveType.Fixed)throw new IOException();
        for(string p=path;p!=null;p=Path.GetDirectoryName(p))
            if((File.GetAttributes(p)&FileAttributes.ReparsePoint)!=0)throw new IOException();
        var stream=new FileStream(path,FileMode.Open,write?FileAccess.ReadWrite:FileAccess.Read,
            write?FileShare.None:FileShare.Read);
        try{
            Info info;
            if(!GetFileInformationByHandle(stream.SafeFileHandle,out info) || info.Links!=1 ||
               stream.Length>MaxBytes || !stream.CanSeek)throw new IOException();
            return stream;
        }catch{stream.Dispose();throw;}
    }
    public static byte[] Bytes(FileStream file){
        file.Position=0;
        if(file.Length>MaxBytes)throw new IOException();
        var data=new byte[(int)file.Length];
        int offset=0;
        while(offset<data.Length){
            int size=file.Read(data,offset,data.Length-offset);
            if(size==0)throw new EndOfStreamException();
            offset+=size;
        }
        return data;
    }
    public static byte[] Read(string path){
        using(var f=Open(path,false)){var b=Bytes(f);Decode(b);return b;}
    }
    public static string Decode(byte[] data){
        if(data.Length>MaxBytes)throw new IOException();
        int start=data.Take(3).SequenceEqual(Bom)?3:0;
        string text=Utf8.GetString(data,start,data.Length-start);
        if(text.Length>32000 || text.Contains("\0"))throw new IOException();
        return text;
    }
    public static byte[] Encode(string text,byte[] original){
        string old=Decode(original);
        // Keep LF-only files LF even when edited in a Windows text box.
        if(old.Contains("\n") && !old.Contains("\r"))text=text.Replace("\r\n","\n");
        var b=Utf8.GetBytes(text);
        return original.Take(3).SequenceEqual(Bom)?Bom.Concat(b).ToArray():b;
    }
}

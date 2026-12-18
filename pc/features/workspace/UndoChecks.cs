using System;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading.Tasks;

partial class Desktop {
    Task Check_FileUndo(){
        string folder=Path.Combine(Path.GetTempPath(),"undo-check-"+Guid.NewGuid().ToString("N"));
        string file=Path.Combine(folder,"sample.txt");
        Func<string,byte[]> bytes=Encoding.UTF8.GetBytes;
        try{
            using(var book=new Notebook(folder)){
                File.WriteAllBytes(file,bytes("one"));
                string id;
                var original=LocalText.Read(file,out id);
                book.WriteChecked(file,id,original,bytes("two"));
                book.WriteChecked(file,id,bytes("two"),bytes("three"));
                book.WriteChecked(file,id,bytes("three"),bytes("four"));
                var steps=book.UndoSteps(book.FileHistory()[2]);
                if(steps.Length!=3)throw new Exception("Missing file changes");
                File.WriteAllBytes(file,bytes("outside edit"));
                try{
                    book.WriteChecked(file,id,steps[0].After,steps[2].Before);
                    throw new Exception("Replaced a newer edit");
                }catch(InvalidOperationException){}
                if(!LocalText.Read(file).SequenceEqual(bytes("outside edit")))throw new Exception("File changed");
                File.WriteAllBytes(file,bytes("four"));
                book.WriteChecked(file,id,steps[0].After,steps[2].Before);
                if(!LocalText.Read(file).SequenceEqual(original) ||
                   !book.FileHistory()[0].Before.SequenceEqual(bytes("four")))throw new Exception("Failed undo");
                if(book.UndoSteps(steps[2]).Length!=0)throw new Exception("Used a stale checkpoint");
                book.ForgetCheckpoint(book.FileHistory()[2],false);
                var oldest=book.FileHistory().Last();
                var fallback=book.UndoSteps(oldest);
                if(fallback.Length!=1 || fallback[0]!=oldest)throw new Exception("Skipped a missing change");
                File.WriteAllBytes(file,bytes("two"));
                book.WriteChecked(file,id,fallback[0].After,fallback[0].Before);
                if(!LocalText.Read(file).SequenceEqual(original))throw new Exception("Exact restore failed after a gap");
            }
        }finally{
            foreach(var name in new[]{"sample.txt","workspace.dat","workspace.dat.lock"})
                File.Delete(Path.Combine(folder,name));
            if(Directory.Exists(folder))Directory.Delete(folder);
        }
        return Task.FromResult(true);
    }
}

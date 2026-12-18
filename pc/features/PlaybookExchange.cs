using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using Microsoft.Win32;

partial class Desktop {
    static class SharedSteps {
        const string Header="Jump Master playbook 1";
        public const int Limit=16384;
        static readonly Encoding Utf8=new UTF8Encoding(false,true);
        static bool Clean(string value,int max){
            return !String.IsNullOrWhiteSpace(value) && value.Length<=max && value==value.Trim() &&
                !Regex.IsMatch(value,@"[\p{Cc}\p{Cf}\p{Zl}\p{Zp}]");
        }
        public static byte[] Pack(Playbook book){
            var lines=new List<string>{Header,book.Name};
            foreach(var s in book.Steps)lines.Add(String.Join("\t",s.App,s.Slot.ToString(),s.Role,s.Label,s.Input??""));
            var bytes=Utf8.GetBytes(String.Join("\n",lines));
            Parse(bytes);return bytes;
        }
        public static Playbook Parse(byte[] bytes){
            if(bytes.Length>Limit)throw new FormatException();
            string[] rows=Utf8.GetString(bytes).Replace("\r\n","\n").Split('\n');
            if(rows.Length<3 || rows.Length>StepLimit+2 || rows[0]!=Header || !Clean(rows[1],60))throw new FormatException();
            var book=new Playbook{Name=rows[1]};
            foreach(var line in rows.Skip(2)){
                var a=line.Split('\t');
                if(a.Length!=5 || !Clean(a[0],200) || a[0].IndexOfAny(Path.GetInvalidFileNameChars())>=0 ||
                    a[0].Contains("   ·   ") || !Regex.IsMatch(a[1],@"\A(?:[0-9]|1[01])\z") ||
                    !Regex.IsMatch(a[2],@"\A(?:button|link|tab|menuitem|checkbox|radio|combobox|slider|field)\z") ||
                    !ValidInput(a[4]) || a[4]!=a[4].Trim() ||
                    (a[4]==""?(!Clean(a[3],96) || Regex.IsMatch(a[3],@"[^\S ]|[.!?]\z")):a[3]!=""))throw new FormatException();
                book.Steps.Add(new TaughtStep{App=a[0],Slot=Int32.Parse(a[1]),Role=a[2],Label=a[3],Input=a[4]});
            }
            return book;
        }
        public static string Describe(Playbook book,byte[] bytes){
            string hash;
            using(var sha=SHA256.Create())hash=BitConverter.ToString(sha.ComputeHash(bytes)).Replace("-","");
            return book.Name+"\r\n\r\n"+String.Join("\r\n\r\n",book.Steps.Select((s,i)=>(i+1)+".   "+BindingName(s)+
                "\r\nPress "+s.Role+"   /   "+(s.Input=="" || s.Input==null?s.Label:"Ask for "+s.Input)))+
                "\r\n\r\nFile fingerprint\r\n"+hash;
        }
    }
    bool ReviewShared(Window parent,Playbook book,byte[] bytes,bool saving){
        var page=new Window{Title="Review playbook",Owner=parent,Width=Theme.PageWidth,Height=parent.ActualHeight,
            WindowStartupLocation=WindowStartupLocation.CenterOwner,ShowInTaskbar=false};
        Ui.Paint(page,Window.BackgroundProperty,Token.Ground);Ui.Paint(page,Window.ForegroundProperty,Token.Ink);
        page.SetResourceReference(Window.FontFamilyProperty,"FontSans");page.FontSize=Theme.SizeBody;
        page.SourceInitialized+=delegate{Chrome(page);};
        var pane=new DockPanel{Margin=Theme.WindowPad};page.Content=pane;
        var heading=Ui.Text(saving?"Export a playbook":"Review before importing",Theme.SayLarge,Token.Ink);
        DockPanel.SetDock(heading,Dock.Top);pane.Children.Add(heading);
        var notice=Ui.Note(saving?"Anyone with the file can read these names. Check each label for private information.":
            "Check the source and every control. Running this later can change real apps. Import only saves the steps.");
        notice.Margin=Theme.RowPad;DockPanel.SetDock(notice,Dock.Top);pane.Children.Add(notice);
        var confirm=Ui.Primary(saving?"Choose destination":"Import without running","Confirm review",delegate{page.DialogResult=true;});
        var bar=new WrapPanel{Margin=Theme.Above};DockPanel.SetDock(bar,Dock.Bottom);pane.Children.Add(bar);
        confirm.Margin=Theme.After;bar.Children.Add(confirm);
        var cancel=Ui.Plain("Cancel","Cancel review",delegate{page.DialogResult=false;});cancel.IsCancel=true;
        bar.Children.Add(cancel);page.Loaded+=delegate{cancel.Focus();};
        var detail=Ui.TextArea("Playbook details",20000);detail.Text=SharedSteps.Describe(book,bytes);
        detail.Height=Double.NaN;detail.VerticalScrollBarVisibility=ScrollBarVisibility.Auto;detail.IsReadOnly=true;
        pane.Children.Add(detail);
        return page.ShowDialog()==true;
    }
    void ImportPlaybook(Window parent,TextBlock tip,List<Playbook> all){
        var d=new OpenFileDialog{Filter="Playbook|*.txt",DereferenceLinks=false};
        if(d.ShowDialog(parent)!=true)return;
        try{
            byte[] bytes;
            using(var f=LocalText.Open(d.FileName,false,SharedSteps.Limit))bytes=LocalText.Bytes(f,SharedSteps.Limit);
            var item=SharedSteps.Parse(bytes);
            if(all.Count>=20 || all.Any(b=>String.Equals(b.Name,item.Name,StringComparison.OrdinalIgnoreCase))){
                tip.Text="This name already exists or all 20 spaces are full.";return;
            }
            if(!ReviewShared(parent,item,bytes,false))return;
            all.Add(item);
            if(!SaveProfile()){all.Remove(item);tip.Text="Could not save. Check storage and try importing again.";return;}
            parent.Close();
        }catch(Exception){tip.Text="Cannot import. Check the file and the playbook format.";}
    }
    void ExportPlaybook(Window parent,TextBlock tip,Playbook item){
        try{
            var bytes=SharedSteps.Pack(item);
            if(!ReviewShared(parent,item,bytes,true))return;
            var d=new SaveFileDialog{Filter="Playbook|*.txt",DefaultExt=".txt",FileName="playbook.txt",AddExtension=true};
            if(d.ShowDialog(parent)!=true)return;
            LocalText.ValidatePath(d.FileName,true);
            using(var f=new FileStream(d.FileName,FileMode.CreateNew,FileAccess.Write,FileShare.None)){
                LocalText.Identity(f,d.FileName);f.Write(bytes,0,bytes.Length);f.Flush(true);
            }
            tip.Text="Saved a plain text copy.";
        }catch(Exception){tip.Text="Choose a new local file. Check the names in this playbook.";}
    }
    Task Check_PlaybookExchange(){
        var item=new Playbook{Name="example"};
        item.Steps.Add(new TaughtStep{App="sample",Role="button",Slot=1,Label="",Input="customer"});
        var bytes=SharedSteps.Pack(item);
        if(!bytes.SequenceEqual(SharedSteps.Pack(SharedSteps.Parse(bytes))))throw new Exception("Playbook exchange");
        foreach(string invalid in new[]{"script","button\tmore","button\n","button\u202E"}){
            try{SharedSteps.Parse(Encoding.UTF8.GetBytes(Encoding.UTF8.GetString(bytes).Replace("button",invalid)));}
            catch(FormatException){continue;}
            throw new Exception("Invalid playbook");
        }
        return Task.FromResult(0);
    }
}

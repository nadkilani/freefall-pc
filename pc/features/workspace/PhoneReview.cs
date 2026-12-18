using System;
using System.IO;
using System.Linq;
using System.Net;
using System.Security.Cryptography;
using System.Text;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using Microsoft.Win32;

sealed class PhonePage {
    public string Html,Key,Summary;
    static string Excerpt(Notebook.Tile tile){
        string text=tile.Stable??tile.Text;
        return text.Length>500?text.Substring(0,Char.IsHighSurrogate(text[499])?499:500)+"…":text;
    }
    public static PhonePage Build(string topic,Notebook.Tile[] tiles){
        if(tiles.Length<1 || tiles.Length>24)throw new ArgumentException();
        var rows=tiles.Select((t,i)=>(i+1)+". "+t.Heading+" / "+t.Note.Title+"\n"+Excerpt(t)).ToArray();
        var summary=topic+"\n\n"+String.Join("\n\n",rows);
        string key;
        using(var sha=SHA256.Create())key=BitConverter.ToString(sha.ComputeHash(Encoding.UTF8.GetBytes(summary))).Replace("-","");
        var html=new StringBuilder(@"<!doctype html><html lang='en'><meta charset='utf-8'>
<meta name='viewport' content='width=device-width, initial-scale=1'>
<meta http-equiv='Content-Security-Policy' content=""default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; form-action 'none'; base-uri 'none'"">
<title>Review board</title>
<style>body{font:17px/1.5 system-ui;color:#18342e;background:#f4f6f3;max-width:38rem;margin:auto;padding:1rem;overflow-wrap:anywhere}
section{padding:1rem;background:white;border-radius:1rem;margin:1rem 0}p{white-space:pre-wrap}
textarea,button,select{box-sizing:border-box;font:inherit;padding:.6rem;border-radius:.5rem;border:1px solid #87988f;width:100%;margin:.4rem 0}
button{color:white;background:#156657;cursor:pointer}small{font-weight:600}</style>
<main><small>Jump Master / Board review</small><h1>");
        html.Append(WebUtility.HtmlEncode(topic)).Append("</h1><p>Offline copy. Mark items for follow-up and save your feedback. No changes are applied to the PC.</p>");
        for(int i=0;i<rows.Length;i++)
            html.Append("<section><p>").Append(WebUtility.HtmlEncode(rows[i])).Append("</p><label>Review <select><option>Skip</option><option>Looks good</option><option>Needs work</option></select></label><label>Comment<textarea maxlength='300'></textarea></label></section>");
        html.Append("<button id='save'>Save feedback</button><p id='status' role='status'></p></main><script>const key='").Append(key).Append(@"';
document.querySelector('#save').onclick=()=>{
const out=['JM1',key];
document.querySelectorAll('section').forEach(s=>out.push(s.querySelector('select').selectedIndex+' '+s.querySelector('textarea').value.replace(/[\r\n\t\u2028\u2029]/g,' ')));
const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([out.join('\n')],{type:'text/plain;charset=utf-8'}));
a.download='feedback.txt';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),30000);
document.querySelector('#status').textContent='Return feedback.txt to the PC. Open the same board to read it.';
};</script></html>");
        return new PhonePage{Html=html.ToString(),Key=key,Summary=summary};
    }
    public string Review(string input,Notebook.Tile[] tiles){
        var lines=input.Replace("\r\n","\n").Split('\n');
        if(lines.Length!=tiles.Length+2 || lines[0]!="JM1" || lines[1]!=Key)throw new FormatException();
        var result=new StringBuilder("Imported feedback. Confirm the source before acting.\r\n");
        for(int i=0;i<tiles.Length;i++){
            var line=lines[i+2];
            if(line.Length<2 || line.Length>302 || line[1]!=' ' || line[0]<'0' || line[0]>'2' ||
                System.Text.RegularExpressions.Regex.IsMatch(line.Replace("\u200D","").Replace("\u200C",""),@"[\p{Cc}\p{Cf}\p{Zl}\p{Zp}]"))throw new FormatException();
            if(line=="0 ")continue;
            result.Append("\r\n").Append(i+1).Append(". ").Append(tiles[i].Note.Title).Append("   /   ")
                .Append(new[]{"Skipped","Looks good","Needs work"}[line[0]-'0']).Append("\r\n");
            result.Append("> ").AppendLine(Excerpt(tiles[i]).Replace("\r"," ").Replace("\n"," "));
            result.Append("> ").AppendLine(line.Substring(2));
        }
        return result.ToString();
    }
}
partial class Desktop {
    Task Check_PhonePage(){
        var rows=new[]{new Notebook.Tile{Heading="Tasks",Note=new Notebook.Note{Title="sample"},Text="</script><b>test"}};
        var page=PhonePage.Build("example",rows);
        if(page.Html.Contains("</script><b>") || !page.Review("JM1\n"+page.Key+"\n2 revise",rows).Contains("revise"))
            throw new Exception("Phone review");
        rows[0].Stable="[ ] call";
        var original=PhonePage.Build("example",rows);rows[0].Text="Overdue";
        var feedback=original.Review("JM1\n"+original.Key+"\n2 👩‍💻",rows);
        if(original.Key!=PhonePage.Build("example",rows).Key ||
            Agenda.From(new Notebook.Note{Body=feedback}).Any())throw new Exception("Review rollover");
        try{page.Review("JM1\nwrong\n1 yes",rows);}catch(FormatException){return Task.FromResult(0);}
        throw new Exception("Stale feedback accepted");
    }
    sealed partial class Workspace {
        void ReviewOnPhone(Window parent,Notebook.Board board,TextBlock info){
            var rows=book.Tiles(board).Take(25).ToArray();
            if(rows.Length==0 || rows.Length>24){info.Text="Narrow the board to between 1 and 24 items.";return;}
            var packet=PhonePage.Build(board.Topic,rows);
            var page=Sheet("Phone review");page.Owner=parent;
            var root=new DockPanel{Margin=Theme.WindowPad};page.Content=root;
            DockTop(root,Ui.Note("Anyone with the page can read these excerpts. Transfer it privately and open it in a browser. Bring the feedback file back to this unchanged board. Feedback is unverified and only creates a draft."));
            var bar=new WrapPanel();DockTop(root,bar);
            var status=Ui.Note("");DockTop(root,status);
            root.Children.Add(ReadBox("Page contents",packet.Summary));
            bar.Children.Add(Ui.Secondary("Save page","Save an unencrypted copy",delegate{
                var d=new SaveFileDialog{Filter="Web page|*.html",DefaultExt=".html",FileName="review.html"};
                if(d.ShowDialog(page)!=true)return;
                try{
                    LocalText.ValidatePage(d.FileName);var bytes=Encoding.UTF8.GetBytes(packet.Html);
                    using(var f=new FileStream(d.FileName,FileMode.CreateNew,FileAccess.Write,FileShare.None)){
                        LocalText.Identity(f,d.FileName);f.Write(bytes,0,bytes.Length);f.Flush(true);
                    }
                    status.Text="Saved a local copy.";
                }catch(Exception){status.Text="Choose a new file on a local drive.";}
            }));
            bar.Children.Add(Ui.Secondary("Read feedback","Open review in a new draft",delegate{
                var d=new OpenFileDialog{Filter="Feedback|*.txt",DereferenceLinks=false};
                if(d.ShowDialog(page)!=true)return;
                try{
                    string body;
                    using(var file=LocalText.Open(d.FileName,false,32768))
                        body=packet.Review(new UTF8Encoding(false,true).GetString(LocalText.Bytes(file,32768)),rows);
                    page.Close();parent.Close();Draft("Feedback",body);
                }catch(Exception){status.Text="Check the feedback file. If this board changed, export it again.";}
            }));
            page.ShowDialog();
        }
    }
}

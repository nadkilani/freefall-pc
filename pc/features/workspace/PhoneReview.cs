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
<style>
:root{color-scheme:light dark;--ink:#142e2a;--sub:#49635b;--paper:#f8f8f3;--line:#cbd6cf;--field:white;--accent:#156657}
@media(prefers-color-scheme:dark){:root{--ink:#f2f5ef;--sub:#bad0c8;--paper:#102522;--line:#49635b;--field:#193531;--accent:#85d2b6}}
*{box-sizing:border-box}
body{font:16px/1.5 system-ui;color:var(--ink);background:var(--paper);max-width:40rem;margin:auto;padding:1.2rem;overflow-wrap:anywhere}
h1{font-size:2rem;line-height:1.1;margin:.5rem 0}p{margin:.5rem 0 1rem;white-space:pre-wrap}
small,label{font-weight:600;color:var(--sub)}section{border-top:1px solid var(--line);padding:1.2rem 0}
textarea,button,select{display:block;font:inherit;color:var(--ink);font-weight:400;background:var(--field);padding:.7rem;border-radius:.55rem;border:1px solid var(--line);width:100%;margin:.4rem 0 .8rem}
textarea{resize:vertical}button{background:var(--accent);color:var(--paper);cursor:pointer;font-weight:600}
footer{position:sticky;bottom:0;background:var(--paper);padding:.6rem 0 max(.4rem,env(safe-area-inset-bottom));border-top:1px solid var(--line)}
footer p{margin:0;font-size:.9rem}button:disabled{opacity:.55;cursor:default}progress{width:100%;accent-color:var(--accent)}
section:focus-within{border-color:var(--accent)}:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
html{scroll-padding-bottom:10rem}
</style>
<main><small>Jump Master / Offline review</small><h1>");
        html.Append(WebUtility.HtmlEncode(topic)).Append("</h1><p>Choose a response or leave a comment. Save your feedback before closing this page. Your PC stays unchanged.</p>");
        for(int i=0;i<rows.Length;i++){
            var t=tiles[i];
            html.Append("<section><small>").Append(i+1).Append(" / ").Append(WebUtility.HtmlEncode(t.Heading))
                .Append(" · ").Append(WebUtility.HtmlEncode(t.Note.Title)).Append("</small><p>")
                .Append(WebUtility.HtmlEncode(Excerpt(t))).Append("</p><label>Response<select><option>Skip</option><option>Looks good</option><option>Needs work</option></select></label><label>Comment (optional)<textarea rows='2' maxlength='300'></textarea></label></section>");
        }
        html.Append("<footer><small id='count'></small><progress aria-label='Items with feedback'></progress><button id='save' disabled>Save feedback</button><p id='status' role='status'></p></footer></main><script>const key='").Append(key).Append(@"';
const sections=Array.from(document.querySelectorAll('section')),save=document.querySelector('#save'),statusLine=document.querySelector('#status');
const meter=document.querySelector('progress');meter.max=sections.length;
function update(){
 const n=sections.filter(s=>s.querySelector('select').selectedIndex>0||s.querySelector('textarea').value.trim()).length;
 document.querySelector('#count').textContent=n+' of '+sections.length+' with feedback';
 meter.value=n;save.disabled=n===0;statusLine.textContent='';
}
document.addEventListener('input',update);document.addEventListener('change',update);update();
save.onclick=()=>{
if(save.disabled)return;
const out=['JM1',key];
document.querySelectorAll('section').forEach(s=>out.push(s.querySelector('select').selectedIndex+' '+s.querySelector('textarea').value.replace(/[\r\n\t\u2028\u2029]/g,' ')));
const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([out.join('\n')],{type:'text/plain;charset=utf-8'}));
a.download='feedback.txt';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),30000);
statusLine.textContent='Return feedback.txt to your PC. Open the same board and choose Phone review, then Read feedback.';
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
            DockTop(root,Ui.Text("Review on a phone",Theme.SayLarge,Token.Ink));
            DockTop(root,Ui.FactLine(board.Topic,rows.Length+(rows.Length==1?" item":" items")));
            DockTop(root,Ui.Note("Anyone with the page can read these excerpts. Transfer it privately and open it in a browser. Bring the feedback file back to this unchanged board. Feedback is unverified and only creates a draft."));
            var bar=new WrapPanel();DockTop(root,bar);
            var status=Ui.Note("");DockTop(root,status);
            root.Children.Add(ReadBox("Page contents",packet.Summary));
            bar.Children.Add(Ui.Primary("Save page","Save an unencrypted copy",delegate{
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

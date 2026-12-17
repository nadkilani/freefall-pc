using System;
using System.Diagnostics;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Automation;

partial class Desktop {
    // Results are hints for the user only. The worker gets no cached element,
    // coordinates, permission or text from a speculative lookup.
    int revision, lookups;
    string hypothesis="";
    readonly Stopwatch speechClock=new Stopwatch();
    long stableAt=-1,previewAt=-1,dispatchAt=-1;
    void CancelPreview(){
        revision++;hypothesis="";
        if(live && caption!=null)Caption(LiveCaption);
    }
    void StartPhrase(){
        CancelPreview();
        stableAt=previewAt=dispatchAt=-1;
        speechClock.Restart();
    }
    static bool LocateName(string identity,string label){
        int pid=Int32.Parse(identity.Split('-')[0]);
        using(var process=Process.GetProcessById(pid)){
            if(process.Id+"-"+process.StartTime.ToFileTimeUtc()!=identity || process.MainWindowHandle==IntPtr.Zero)return false;
            var window=AutomationElement.FromHandle(process.MainWindowHandle);
            if(window.Current.ProcessId!=pid || window.Current.IsOffscreen)return false;
            var match=window.FindFirst(TreeScope.Descendants,new AndCondition(
                new PropertyCondition(AutomationElement.ProcessIdProperty,pid),
                new PropertyCondition(AutomationElement.IsPasswordProperty,false),
                new PropertyCondition(AutomationElement.IsOffscreenProperty,false),
                new PropertyCondition(AutomationElement.NameProperty,label,PropertyConditionFlags.IgnoreCase)));
            return match!=null && !process.HasExited;
        }
    }
    bool CanPreview(int version){
        return version==revision && live && !muted && !Busy && !reviewing && !overlap &&
            DateTime.UtcNow>=quietAfter && Prompt.Text.Length==0 && ScopeAlive();
    }
    async Task Prepare(string words,Func<string,Task<bool>> fake=null){
        if(hypothesis==words)return;
        CancelPreview();
        int version=revision;
        if(!CanPreview(version))return;
        var match=Regex.Match(words.Trim(),@"^jump\s?master[\s,]+(?:find|show me|where is|click|select|open)\s+(?:the\s+)?(.{2,60})$",RegexOptions.IgnoreCase);
        if(!match.Success)return;
        hypothesis=words;
        string name=match.Groups[1].Value.Trim();
        await Task.Delay(275);
        if(!CanPreview(version) || lookups>=2)return;
        if(stableAt<0)stableAt=speechClock.ElapsedMilliseconds;
        string identity=bound;
        lookups++;
        try{
            bool found=testing ? (fake!=null && await fake(name)) : await Task.Run(()=>LocateName(identity,name));
            if(found && CanPreview(version)){
                previewAt=speechClock.ElapsedMilliseconds;
                Caption("Found "+name);
            }
        }catch(Exception){ /* An inaccessible control simply has no preview. */ }
        finally{lookups--;}
    }
    async Task CheckPreview(){
        StartPhrase();
        var late=new TaskCompletionSource<bool>();
        var old=Prepare("Jump Master find Export",name=>late.Task);
        await Task.Delay(360);
        if(lookups!=1)throw new Exception("No early lookup.");
        await Prepare("Jump Master find PDF",name=>Task.FromResult(name=="PDF"));
        late.SetResult(true);await old;
        if(caption.Text!="Found PDF" || Busy || Prompt.Text!="" || previewAt<stableAt)throw new Exception("Stale preview.");
        await Hear("Jump Master find PDF",1);
        if(!finished || currentTask!="find PDF" || dispatchAt<previewAt)throw new Exception("Final request mismatch.");
        System.IO.File.AppendAllText("live-check.txt",String.Format("\nSpeech onset 0 ms, stable {0} ms, preview {1} ms, dispatch {2} ms",stableAt,previewAt,dispatchAt));
        StartPhrase();
        var cancelledPreview=Prepare("Jump Master find Export",name=>Task.FromResult(true));
        CancelPreview();await cancelledPreview;
        if(previewAt>=0 || Busy || dispatchAt>=0)throw new Exception("Cancelled preview survived.");
    }
}

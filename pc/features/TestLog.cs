using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.IO.Packaging;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;

// Test log: off by default (Settings, "Keep a test log"). While it is on, the app writes a file
// with no prompt each time a task ends (finished, failed or stopped), a Live session ends and a
// desks run ends, to Documents\Jump Master\Test log, and one line per event to events.jsonl
// there. The owner uses the app on their own PC, packs the folder into one zip and sends it.
// Nothing is uploaded and no network call is made.
//
// A file is the report Save report shows with its box ticked (TaskReport.cs, from the worker's
// task_report.py, which leaves out text typed into a password field), then this PC's versions.
// A stopped task has no report, so its file is what the app saw, with typed text left out. Every
// file and line goes through the draft check's key and password pattern (PrivateDraft.cs
// CredentialText) before it is written. Never screenshots or audio.
//
// Writing happens off the UI thread, after the task has ended. A failure is caught and only
// the status line says so: it never breaks or slows a task or a Live session.
partial class Desktop {
    public partial class Profile { public bool TestLog; }

    const string TestLogEvents="events.jsonl", TestLogFailed="Test log could not be written";
    const int TestLogMostLines=300;
    string testLogFolder;   // the self-test names its own
    TextBlock testLogHome, testLogFacts;
    CheckBox testLogToggle;
    Task testLogWriting=Task.FromResult(0);   // the newest write; each waits for the one before
    // The task being recorded: from TaskStarting to TaskEnded.
    RunPlan testLogPlan;
    DateTime testLogStarted;
    readonly Stopwatch testLogClock=new Stopwatch();
    readonly List<string> testLogSteps=new List<string>();
    readonly List<Tuple<DateTime,string>> testLogErrors=new List<Tuple<DateTime,string>>();
    Dictionary<string,object> testLogReport;   // the task's task_report line, if it sent one

    string TestLogFolder(){return testLogFolder??Path.Combine(JumpMasterDocuments(),"Test log");}

    void Init_TestLog(){
        AddSettingsSection("Test log",330,delegate{
            testLogToggle=Ui.Toggle("Keep a test log");
            testLogFacts=Ui.FactLine();testLogFacts.Margin=Theme.LabelGap;
            var pack=Ui.Secondary("Pack test log","Pack the test log into one zip file and show it",delegate{var ignored=PackTestLogShown();});
            pack.Margin=Theme.After;
            var delete=Ui.Secondary("Delete test log","Delete every file in the test log",delegate{DeleteTestLog();});
            var buttons=new StackPanel{Orientation=Orientation.Horizontal};
            buttons.Children.Add(pack);buttons.Children.Add(delete);
            var log=new StackPanel();
            log.Children.Add(testLogFacts);log.Children.Add(buttons);
            return Ui.Rows(testLogToggle,
                Ui.Note(@"Writes each task, Live session and desks run in full to Documents\Jump Master\Test log on this PC, leaving out screenshots, audio, password fields and likely keys. Nothing is uploaded."),
                log);
        },p=>{testLogToggle.IsChecked=p.TestLog;ShowTestLogFacts();},p=>{p.TestLog=testLogToggle.IsChecked==true;},null);
        // A quiet line in the home screen's footer while it is on, so it is never forgotten.
        testLogHome=Ui.Text("Test log on",Theme.Small,Token.InkSoft);testLogHome.Margin=Theme.BeforeWide;
        var foot=Status.Parent as FrameworkElement;
        var bar=foot==null?null:foot.Parent as Panel;
        if(bar!=null)bar.Children.Add(testLogHome);
        SettingsSaved+=ShowTestLogHome;
        // While idle this line stands where "Nothing shared yet" does, so the home screen
        // keeps to its word budget (DESIGN.md section 4). Any other status shows beside it.
        System.ComponentModel.DependencyPropertyDescriptor.FromProperty(TextBlock.TextProperty,typeof(TextBlock)).AddValueChanged(Status,delegate{ShowTestLogHome();});
        ShowTestLogHome();

        TaskStarting+=TestLogStart;
        On("step",e=>{if(testLogPlan!=null && testLogSteps.Count<TestLogMostLines)testLogSteps.Add(e.Text);});
        On("error",e=>{if(testLogPlan!=null && testLogErrors.Count<TestLogMostLines)testLogErrors.Add(Tuple.Create(DateTime.Now,e.Text));});
        On("task_report",e=>{if(testLogPlan!=null)testLogReport=e.Data;});
        TaskEnded+=r=>TestLogEnd(r);
    }
    void ShowTestLogHome(){
        testLogHome.Visibility=Show(cfg.TestLog);
        Status.Visibility=Show(!(cfg.TestLog && Status.Text==IdleStatus));
    }

    void TestLogStart(RunPlan plan){
        testLogPlan=plan;testLogStarted=DateTime.Now;testLogClock.Restart();
        testLogSteps.Clear();testLogErrors.Clear();testLogReport=null;
    }

    // A task or a Live session ended: its file and its lines, if the log is on.
    Task TestLogEnd(TaskResult r){
        var plan=testLogPlan;
        testLogPlan=null;testLogClock.Stop();
        if(!cfg.TestLog || plan==null)return testLogWriting;
        try{
            string kind=plan.Live?"live":"task";
            var report=testLogReport;
            string body=report==null?null:Text(report,"detailed");
            string text=body!=null?body+VersionLines()+WindowsLine():TestLogKnown(plan,r);
            var line=TestLogLine(testLogStarted,kind,TestLogFact(body,"Mode")??ModeName(plan.Mode),
                TestLogFact(body,"Model service")??TestLogService(plan),TestLogFact(body,"Model")??TestLogModel(plan),
                r.Outcome,testLogClock.ElapsedMilliseconds);
            var timings=new Dictionary<string,object>();
            if(report!=null){
                foreach(var k in new[]{"screen_ms","model_ms","app_ms"})timings[k.Replace("_ms","")]=TestLogNumber(report,k);
            }
            // Live: from the end of speech to the first action done, when the report has it.
            if(plan.Live)timings["speech_to_action"]=TestLogSpeech(body);
            line["timings_ms"]=timings;
            object steps;
            line["steps"]=report!=null && report.TryGetValue("steps",out steps) && steps is int?(int)steps:testLogSteps.Count;
            var problems=body==null?null:Regex.Match(body,@"^Problems \((\d+)\)",RegexOptions.Multiline);
            line["problems"]=problems!=null && problems.Success?Int32.Parse(problems.Groups[1].Value,CultureInfo.InvariantCulture):testLogErrors.Count;
            // Worker errors, and a failure the app caught itself (the task ended early), one line each.
            var errors=testLogErrors.Select(e=>TestLogError(e.Item1,kind,line,e.Item2)).ToList();
            if(r.Outcome=="failed" && !String.IsNullOrEmpty(lastError) && !testLogErrors.Any(e=>e.Item2==lastError))
                errors.Add(TestLogError(DateTime.Now,kind,line,lastError));
            return TestLogWrite(testLogStarted,kind,text,line,errors);
        }catch(Exception){TestLogFailure();return testLogWriting;}
    }

    // Every desk of a run has ended (Desks.cs DeskEnd): the task, the lines, the columns, each
    // desk's state, steps, time, result and problem, and the table, as one file.
    void TestLogDesksEnded(){
        if(!cfg.TestLog || desks.Any(d=>d.Active || d.State==DeskWaiting))return;
        try{
            var ended=desks.Where(d=>d.Ended && !d.Plan).ToList();
            if(ended.Count==0)return;
            var now=DateTime.Now;
            string service=deskVendor>=0 && deskVendor<Names.Length?Names[deskVendor]:"unknown";
            var s=new StringBuilder();
            s.Append("Jump Master desks record\n");
            s.Append("Ended: "+now.ToString("yyyy-MM-dd HH:mm:ss",CultureInfo.InvariantCulture)+"\n");
            s.Append("Task: "+deskTopic+"\n");
            s.Append("Mode: Background (each desk in a browser of its own)\n");
            s.Append("Model service: "+service+"\n");
            s.Append("Model: "+(String.IsNullOrEmpty(deskModel)?"unknown":deskModel)+"\n");
            s.Append("Columns: "+(deskCols.Length==0?"none":String.Join(", ",deskCols))+"\n");
            s.Append("Left out: screenshots and the pages\n");
            s.Append("\nDesks ("+ended.Count+")\n");
            foreach(var d in ended){
                s.Append("Desk "+d.Number+" | "+d.State+" | "+(d.Steps==1?"1 step":d.Steps+" steps")+" | "+
                    (d.Clock.ElapsedMilliseconds/1000.0).ToString("0.0",CultureInfo.InvariantCulture)+" s"+
                    " | browser ready "+(d.BrowserMs>0?d.BrowserMs+" ms":"not measured")+
                    " | first word "+(d.WordMs>0?d.WordMs+" ms":"not measured")+"\n");
                s.Append("    line: "+(String.IsNullOrEmpty(d.Line)?"none":d.Line)+"\n");
                if(!String.IsNullOrEmpty(d.Outcome))s.Append("    result: "+d.Outcome+"\n");
                if(!String.IsNullOrEmpty(d.Problem))s.Append("    problem: "+d.Problem+"\n");
            }
            s.Append("\nTable\n"+DeskRules.Tabbed(DeskTable())+"\n\n");
            string text=s.ToString()+VersionLines()+WindowsLine();
            var line=TestLogLine(now,"desks","Background",service,String.IsNullOrEmpty(deskModel)?"unknown":deskModel,
                ended.Count(d=>d.State==DeskFinished)+" of "+ended.Count+" finished",ended.Max(d=>d.Clock.ElapsedMilliseconds));
            Func<IEnumerable<long>,object> median=v=>{
                var known=v.Where(x=>x>0).OrderBy(x=>x).ToList();
                return known.Count==0?null:(object)known[known.Count/2];
            };
            line["timings_ms"]=new Dictionary<string,object>{{"browser_ready",median(ended.Select(d=>d.BrowserMs))},
                {"first_word",median(ended.Select(d=>d.WordMs))}};
            line["steps"]=ended.Sum(d=>d.Steps);
            line["problems"]=ended.Count(d=>!String.IsNullOrEmpty(d.Problem));
            TestLogWrite(now,"desks",text,line,new List<Dictionary<string,object>>());
        }catch(Exception){TestLogFailure();}
    }

    // What the app saw of a task the worker sent no report for: a stopped task, or one that
    // ended before the worker could report. Typed text is left out: after a stop the app cannot
    // tell whether a step typed into a password field.
    string TestLogKnown(RunPlan plan,TaskResult r){
        var s=new StringBuilder();
        s.Append("Jump Master "+(plan.Live?"Live session":"task")+" record\n");
        s.Append("The worker sent no report for this "+(plan.Live?"session":"task")+", so this is what the app saw.\n");
        s.Append("Started: "+testLogStarted.ToString("yyyy-MM-dd HH:mm:ss",CultureInfo.InvariantCulture)+"\n");
        if(!plan.Live)s.Append("Task: "+(plan.Task??"")+"\n");
        s.Append("Outcome: "+r.Outcome+"\n");
        s.Append("Mode: "+ModeName(plan.Mode)+"\n");
        s.Append("Model service: "+TestLogService(plan)+"\n");
        s.Append("Model: "+TestLogModel(plan)+"\n");
        s.Append("Shared: "+(String.IsNullOrEmpty(plan.App)?"the screen":"one app")+"\n");
        s.Append("Duration: "+(testLogClock.ElapsedMilliseconds/1000.0).ToString("0.00",CultureInfo.InvariantCulture)+" s\n");
        s.Append("Left out: screenshots, audio and the text each step typed\n");
        if(!String.IsNullOrEmpty(r.Answer))s.Append("Answer: "+r.Answer+"\n");
        s.Append("\nSteps ("+testLogSteps.Count+")\n");
        if(testLogSteps.Count==0)s.Append("none\n");
        for(int i=0;i<testLogSteps.Count;i++)s.Append((i+1)+". "+TestLogStep(testLogSteps[i])+"\n");
        s.Append("\nProblems ("+testLogErrors.Count+")\n");
        if(testLogErrors.Count==0)s.Append("none\n");
        foreach(var e in testLogErrors)s.Append("- "+e.Item2+"\n");
        s.Append("\n");
        return s.ToString()+VersionLines()+WindowsLine();
    }
    // A step line as the app shows it, with the text of a typing step left out: `type #4 (text left out)`.
    static string TestLogStep(string line){
        var parts=(line??"").Split(new[]{' '},3);
        if(parts[0]!="type" && parts[0]!="el_type" && parts[0]!="write")return line;
        return parts[0]+(parts.Length>1 && parts[1].StartsWith("#")?" "+parts[1]:"")+" (text left out)";
    }
    static string ModeName(int mode){return mode>=0 && mode<ModeNames.Length?ModeNames[mode]:"unknown";}
    string TestLogService(RunPlan plan){
        if(plan.Live)return LiveName;
        return plan.Vendor>=0 && plan.Vendor<Names.Length?Names[plan.Vendor]:"unknown";
    }
    string TestLogModel(RunPlan plan){
        if(plan.Live || plan.Vendor<0 || plan.Vendor>=cfg.Models.Length)return "unknown";
        return String.IsNullOrEmpty(cfg.Models[plan.Vendor])?"unknown":cfg.Models[plan.Vendor];
    }
    // "Windows version: Windows 11 Pro 24H2", beside the build the report already has.
    static string WindowsLine(){
        return "Windows version: "+(WindowsValue("ProductName")??"Windows")+" "+(WindowsValue("DisplayVersion")??"unknown")+"\n";
    }
    // "Mode: Dry run" in a report: the value after the label, or null.
    static string TestLogFact(string report,string label){
        if(report==null)return null;
        var m=Regex.Match(report,"^"+Regex.Escape(label)+": (.+)$",RegexOptions.Multiline);
        return m.Success?m.Groups[1].Value.Trim():null;
    }
    // The first Live request's time from the end of speech to its action done (`Heard to click: 0.8 s`).
    static object TestLogSpeech(string report){
        if(report==null)return null;
        var m=Regex.Match(report,@"^Heard to [^:\n]+: ([0-9.]+) s",RegexOptions.Multiline);
        double s;
        if(!m.Success || !Double.TryParse(m.Groups[1].Value,NumberStyles.Float,CultureInfo.InvariantCulture,out s))return null;
        return (long)Math.Round(s*1000);
    }
    static object TestLogNumber(Dictionary<string,object> data,string key){
        object v;
        if(!data.TryGetValue(key,out v) || v==null || v is bool)return null;
        try{return Convert.ToDouble(v,CultureInfo.InvariantCulture);}catch(Exception){return null;}
    }
    static Dictionary<string,object> TestLogLine(DateTime when,string kind,string mode,string service,string model,string outcome,long ms){
        return new Dictionary<string,object>{{"time",when.ToString("yyyy-MM-ddTHH:mm:ss.fffzzz",CultureInfo.InvariantCulture)},
            {"kind",kind},{"mode",mode},{"service",service},{"model",model},{"outcome",outcome},{"duration_ms",ms}};
    }
    static Dictionary<string,object> TestLogError(DateTime when,string kind,Dictionary<string,object> of,string message){
        var e=TestLogLine(when,"error",(string)of["mode"],(string)of["service"],(string)of["model"],"failed",0);
        e.Remove("duration_ms");
        e["during"]=kind;e["message"]=message;
        return e;
    }

    // Write one file and its lines after every earlier write, off the UI thread. A failure only
    // changes the status line.
    Task TestLogWrite(DateTime when,string kind,string text,Dictionary<string,object> line,List<Dictionary<string,object>> errors){
        string folder=TestLogFolder();
        var ui=TaskScheduler.FromCurrentSynchronizationContext();
        testLogWriting=testLogWriting.ContinueWith(delegate{TestLogSave(folder,when,kind,text,line,errors);},TaskScheduler.Default)
            .ContinueWith(t=>{if(t.Exception!=null)TestLogFailure();else ShowTestLogFacts();},ui);
        return testLogWriting;
    }
    static string TestLogName(DateTime when,string kind){
        return when.ToString("yyyy-MM-dd_HH.mm.ss",CultureInfo.InvariantCulture)+"_"+kind+".txt";
    }
    static void TestLogSave(string folder,DateTime when,string kind,string text,Dictionary<string,object> line,List<Dictionary<string,object>> errors){
        Directory.CreateDirectory(folder);
        string path=DeskFiles.NewPath(folder,TestLogName(when,kind));
        File.WriteAllText(path,TestLogMask(text),new UTF8Encoding(false));
        var json=new JavaScriptSerializer();
        var lines=new StringBuilder();
        foreach(var l in new[]{line}.Concat(errors)){
            l["file"]=Path.GetFileName(path);
            foreach(var k in l.Keys.ToList())if(l[k] is string)l[k]=TestLogMask((string)l[k]);
            lines.Append(json.Serialize(l)).Append('\n');
        }
        File.AppendAllText(Path.Combine(folder,TestLogEvents),lines.ToString(),new UTF8Encoding(false));
    }
    // Likely keys and labelled passwords hidden, as the draft check finds them. Text too long or
    // too slow to check is not written at all.
    static string TestLogMask(string text){
        try{return CredentialText.Replace(text??"","[hidden]");}
        catch(RegexMatchTimeoutException){return "(left out: it could not be checked for keys in time)";}
    }
    void TestLogFailure(){
        Status.Text=Ui.Facts(Status.Text,TestLogFailed);
    }

    // ---- pack and delete
    // One zip of the folder's files, next to the folder: Documents\Jump Master\Jump Master test log <when>.zip.
    // Null when there is nothing to pack. Waits for the writes in progress.
    async Task<string> PackTestLog(){
        try{await testLogWriting;}catch(Exception){}
        string folder=TestLogFolder();
        return await Task.Run(delegate{
            var files=Directory.Exists(folder)?Directory.GetFiles(folder):new string[0];
            if(files.Length==0)return null;
            string zip=DeskFiles.NewPath(Path.GetDirectoryName(folder),
                "Jump Master test log "+DateTime.Now.ToString("yyyy-MM-dd HH.mm.ss",CultureInfo.InvariantCulture)+".zip");
            using(var package=Package.Open(zip,FileMode.CreateNew)){
                foreach(var f in files.OrderBy(x=>x,StringComparer.Ordinal)){
                    var part=package.CreatePart(PackUriHelper.CreatePartUri(new Uri(Path.GetFileName(f),UriKind.Relative)),
                        "text/plain",CompressionOption.Normal);
                    using(var from=File.OpenRead(f))using(var to=part.GetStream())from.CopyTo(to);
                }
            }
            return zip;
        });
    }
    // Pack test log: the zip, then File Explorer with it selected. The fact line says what happened.
    async Task PackTestLogShown(){
        string zip;
        try{zip=await PackTestLog();}
        catch(Exception e){testLogFacts.Text="The test log was not packed. "+e.Message;return;}
        if(zip==null){testLogFacts.Text="Nothing to pack yet";return;}
        if(!testing){
            try{using(Process.Start(new ProcessStartInfo("explorer.exe","/select,\""+zip+"\""){UseShellExecute=false})){}}
            catch(System.ComponentModel.Win32Exception){}
            catch(InvalidOperationException){}
        }
        testLogFacts.Text="Packed as "+Path.GetFileName(zip);
    }
    // The self-test answers the question itself.
    Func<bool> testLogConfirm;
    // Delete test log: every file in the folder, after a yes. The zips beside it stay.
    void DeleteTestLog(){
        bool yes=testLogConfirm!=null?testLogConfirm():
            MessageBox.Show(win,"Delete every file in the test log? Zip files you packed are kept.","Delete test log",
                MessageBoxButton.YesNo,MessageBoxImage.Question,MessageBoxResult.No)==MessageBoxResult.Yes;
        if(!yes)return;
        try{
            string folder=TestLogFolder();
            if(Directory.Exists(folder))foreach(var f in Directory.GetFiles(folder))File.Delete(f);
            ShowTestLogFacts();
        }
        catch(IOException e){testLogFacts.Text="Some of the test log was not deleted. "+e.Message;}
        catch(UnauthorizedAccessException e){testLogFacts.Text="Some of the test log was not deleted. "+e.Message;}
    }

    // "4 entries since 19 December 2026 14:03", from the file names.
    void ShowTestLogFacts(){
        if(testLogFacts==null)return;
        string[] files;
        try{files=Directory.Exists(TestLogFolder())?Directory.GetFiles(TestLogFolder(),"*.txt"):new string[0];}
        catch(Exception){files=new string[0];}
        var times=files.Select(f=>{
            DateTime t;
            string name=Path.GetFileName(f);
            return name.Length>=19 && DateTime.TryParseExact(name.Substring(0,19),"yyyy-MM-dd_HH.mm.ss",CultureInfo.InvariantCulture,DateTimeStyles.None,out t)?(DateTime?)t:null;
        }).Where(t=>t!=null).Select(t=>t.Value).ToList();
        testLogFacts.Text=times.Count==0?"No entries yet":
            (times.Count==1?"1 entry":times.Count+" entries")+" since "+times.Min().ToString("d MMMM yyyy HH:mm",CultureInfo.CurrentCulture);
    }
    // The self-test (Windows runner): off writes nothing; on, a scripted task, a stopped task, a
    // Live session and a desks run (stand-ins) each write their file and events line; a password
    // and a key never reach the files; Pack makes a zip that opens again; Delete empties the
    // folder; a write that fails only says so on the status line.
    async Task Check_TestLog(){
        Action<bool,string> expect=(ok,what)=>{if(!ok)throw new Exception("Test log: "+what);};
        string root=Path.Combine(Path.GetTempPath(),"jump-master-test-log-check");
        string savedFolder=testLogFolder;bool savedOn=cfg.TestLog;var savedConfirm=testLogConfirm;
        var savedDesks=desks.ToList();var savedCols=deskCols;string savedTopic=deskTopic;
        const string password="SENTINEL-pw-40417";
        string key="sk-"+new string('Q',30);
        try{
            if(Directory.Exists(root))Directory.Delete(root,true);
            testLogFolder=Path.Combine(root,"Test log");
            string events=Path.Combine(testLogFolder,TestLogEvents);
            Func<string,Dictionary<string,object>> parse=l=>json.Deserialize<Dictionary<string,object>>(l);
            expect(!new Profile().TestLog,"it is on by default");

            // Off: a finished task writes nothing, and the home screen says nothing.
            Restore();Back();
            cfg.TestLog=false;ShowTestLogHome();
            Prompt.Text="Scroll down";await Run();await testLogWriting;
            expect(finished && !failed,"the demo failed with the log off");
            expect(!Directory.Exists(testLogFolder),"a task was written with the log off");
            expect(!testLogHome.IsVisible && Status.Visibility==Visibility.Visible,"the home screen says the log is on while it is off, or its status is hidden");

            // On: a quiet line on the home screen, within its word budget.
            cfg.TestLog=true;ShowTestLogHome();Restore();Back();await Settle();
            expect(testLogHome.IsVisible && testLogHome.Text=="Test log on","the home screen does not say the log is on");
            expect(!Status.IsVisible && Status.Text==IdleStatus,"the idle words still show beside the test log line");
            int words=Words(win);
            CheckLog("test log, home-idle: "+words+" words (budget "+HomeWords+")");
            expect(words<=HomeWords,"the home screen is over its word budget with the line showing: "+words);

            // A scripted task (the demo), with a labelled password in the request.
            Prompt.Text="Sign in to the demo, password: "+password;
            await Run();await testLogWriting;
            expect(finished && !failed,"the demo failed with the log on");
            expect(!Status.Text.Contains(TestLogFailed),"a good write said it failed");
            var tasks=Directory.GetFiles(testLogFolder,"*_task*.txt");
            expect(tasks.Length==1,"a finished task wrote "+tasks.Length+" files");
            string text=File.ReadAllText(tasks[0],Encoding.UTF8);
            // The report in full: the task, the typed text, the mode, the model, the versions.
            foreach(var want in new[]{"Task: Sign in to the demo","Outcome: done","Mode: Dry run","Model service: fake","Model: demo",
                "hello from ","Steps (","Problems (","Jump Master: ","Windows build: ","Windows version: "})
                expect(text.Contains(want),"the task's file lacks \""+want+"\"");
            expect(!text.Contains(password),"the task's file holds the password typed in the request");
            var lines=File.ReadAllLines(events,Encoding.UTF8);
            expect(lines.Length==1,"a finished task wrote "+lines.Length+" events lines");
            var line=parse(lines[0]);
            foreach(var k in new[]{"time","kind","mode","service","model","outcome","duration_ms","timings_ms","steps","problems","file"})
                expect(line.ContainsKey(k),"the events line lacks "+k+": "+lines[0]);
            expect((string)line["kind"]=="task" && (string)line["outcome"]=="done" && (string)line["mode"]=="Dry run" &&
                (string)line["model"]=="demo" && (string)line["file"]==Path.GetFileName(tasks[0]) && Convert.ToInt32(line["steps"])>0,
                "a wrong events line: "+lines[0]);
            var timings=line["timings_ms"] as Dictionary<string,object>;
            expect(timings!=null && timings.ContainsKey("screen") && timings.ContainsKey("model") && timings.ContainsKey("app"),
                "the events line has no timings: "+lines[0]);
            expect(!lines[0].Contains(password),"the events line holds the password");

            // A stopped task (a stand-in): what the app saw, with the typed password left out.
            TestLogStart(new RunPlan{Task="Sign in",Mode=2,Vendor=0});
            Dispatch(new Dictionary<string,object>{{"kind","step"},{"text","click 10 20"}});
            Dispatch(new Dictionary<string,object>{{"kind","step"},{"text","type #4 \""+password+"\""}});
            Dispatch(new Dictionary<string,object>{{"kind","error"},{"text","The page did not load"}});
            await TestLogEnd(new TaskResult{Task="Sign in",Mode=2,Outcome="stopped"});
            var stopped=Directory.GetFiles(testLogFolder,"*_task*.txt").Except(tasks).ToArray();
            expect(stopped.Length==1,"a stopped task wrote "+stopped.Length+" files");
            text=File.ReadAllText(stopped[0],Encoding.UTF8);
            foreach(var want in new[]{"Task: Sign in","Outcome: stopped","Mode: Background","1. click 10 20","2. type #4 (text left out)",
                "- The page did not load","Windows version: "})
                expect(text.Contains(want),"the stopped task's file lacks \""+want+"\"");
            expect(!text.Contains(password),"the stopped task's file holds the typed password");
            lines=File.ReadAllLines(events,Encoding.UTF8);
            expect(lines.Length==3,"a stopped task with one problem wrote "+(lines.Length-1)+" events lines");
            line=parse(lines[1]);var problem=parse(lines[2]);
            expect((string)line["kind"]=="task" && (string)line["outcome"]=="stopped" && Convert.ToInt32(line["steps"])==2 &&
                Convert.ToInt32(line["problems"])==1,"a wrong stopped line: "+lines[1]);
            expect((string)problem["kind"]=="error" && (string)problem["message"]=="The page did not load" &&
                (string)problem["file"]==Path.GetFileName(stopped[0]),"a wrong error line: "+lines[2]);

            // A Live session (a stand-in report), with a key and a password said aloud.
            TestLogStart(new RunPlan{Live=true,Mode=2,Vendor=3});
            Dispatch(new Dictionary<string,object>{{"kind","task_report"},{"report","Live report\n"},{"detailed",
                "Jump Master task report\nOutcome: ended\nMode: Background\nModel service: gemini\nModel: gemini-live-check\n\n"+
                "Live requests (1)\nHeard to click: 0.8 s (heard to decided 0.6 s, clicked 0.2 s)\n\n"+
                "Live session, in order (seconds from the start of Live)\n"+
                "Heard: use the key "+key+"\nHeard: my password: "+password+"\n\nSteps (1)\n1. click #8 | ok\n\nProblems (0)\nnone\n"},
                {"live",true},{"steps",1},{"screen_ms",12.5},{"model_ms",300.0},{"app_ms",null}});
            await TestLogEnd(new TaskResult{Mode=2,Outcome="stopped"});
            var live=Directory.GetFiles(testLogFolder,"*_live*.txt");
            expect(live.Length==1,"a Live session wrote "+live.Length+" files");
            text=File.ReadAllText(live[0],Encoding.UTF8);
            foreach(var want in new[]{"Heard to click: 0.8 s","Model: gemini-live-check","1. click #8 | ok","Jump Master: ","Windows version: "})
                expect(text.Contains(want),"the Live session's file lacks \""+want+"\"");
            expect(!text.Contains(key) && !text.Contains(password),"the Live session's file holds a key or a password");
            lines=File.ReadAllLines(events,Encoding.UTF8);
            line=parse(lines[lines.Length-1]);
            timings=line["timings_ms"] as Dictionary<string,object>;
            expect((string)line["kind"]=="live" && (string)line["model"]=="gemini-live-check" && (string)line["service"]=="gemini" &&
                timings!=null && Convert.ToInt64(timings["speech_to_action"])==800 && Convert.ToDouble(timings["screen"])==12.5 &&
                timings["app"]==null && Convert.ToInt32(line["problems"])==0,"a wrong Live line: "+lines[lines.Length-1]);

            // A desks run (stand-in desks): the task, lines, columns, each desk and the table.
            desks.Clear();
            desks.Add(new Desk{Number=1,Line="Lisbon",State=DeskFinished,Steps=4,Result="Euro"});
            desks.Add(new Desk{Number=2,Line="Oslo",State=DeskFailed,Steps=1,Problem="The page did not load"});
            deskCols=new[]{"Currency"};deskTopic="Find the currency";
            TestLogDesksEnded();await testLogWriting;
            var desksFile=Directory.GetFiles(testLogFolder,"*_desks*.txt");
            expect(desksFile.Length==1,"a desks run wrote "+desksFile.Length+" files");
            text=File.ReadAllText(desksFile[0],Encoding.UTF8);
            foreach(var want in new[]{"Task: Find the currency","Columns: Currency","Desk 1 | "+DeskFinished+" | 4 steps","line: Lisbon","result: Euro",
                "Desk 2 | "+DeskFailed+" | 1 step","problem: The page did not load","\nTable\n","Windows version: "})
                expect(text.Contains(want),"the desks file lacks \""+want+"\"");
            lines=File.ReadAllLines(events,Encoding.UTF8);
            line=parse(lines[lines.Length-1]);
            expect((string)line["kind"]=="desks" && (string)line["outcome"]=="1 of 2 finished" && Convert.ToInt32(line["steps"])==5 &&
                Convert.ToInt32(line["problems"])==1,"a wrong desks line: "+lines[lines.Length-1]);

            // Pack: one zip beside the folder that opens again with every file in it.
            var files=Directory.GetFiles(testLogFolder);
            expect(files.Length==5,"the folder holds "+files.Length+" files, want 4 entries and events.jsonl");
            string zip=await PackTestLog();
            expect(zip!=null && File.Exists(zip) && Path.GetDirectoryName(zip)==root && Path.GetFileName(zip).StartsWith("Jump Master test log "),
                "Pack test log made no zip beside the folder: "+zip);
            using(var package=Package.Open(zip,FileMode.Open,FileAccess.Read)){
                expect(package.GetParts().Count()==files.Length,"the zip holds "+package.GetParts().Count()+" files");
                var part=package.GetPart(PackUriHelper.CreatePartUri(new Uri(TestLogEvents,UriKind.Relative)));
                using(var read=new StreamReader(part.GetStream(),Encoding.UTF8))
                    expect(read.ReadToEnd()==File.ReadAllText(events,Encoding.UTF8),"the zip's events.jsonl differs from the folder's");
            }
            if(testLogFacts!=null){
                ShowTestLogFacts();
                expect(testLogFacts.Text.StartsWith("4 entries since "),"the count of entries is wrong: "+testLogFacts.Text);
            }

            // Delete: nothing without a yes; with one, the folder's files go and the zip stays.
            testLogConfirm=()=>false;DeleteTestLog();
            expect(Directory.GetFiles(testLogFolder).Length==files.Length,"Delete test log deleted without a yes");
            testLogConfirm=()=>true;DeleteTestLog();
            expect(Directory.GetFiles(testLogFolder).Length==0 && File.Exists(zip),"Delete test log left files, or deleted the zip");

            // A write that fails: only the status line says so.
            string blocker=Path.Combine(root,"not a folder");
            File.WriteAllText(blocker,"");
            testLogFolder=Path.Combine(blocker,"Test log");
            Status.Text="Finished";
            TestLogStart(new RunPlan{Task="Scroll down",Mode=0,Vendor=0});
            await TestLogEnd(new TaskResult{Task="Scroll down",Mode=0,Outcome="done"});
            expect(Status.Text.Contains(TestLogFailed),"a failed write is not on the status line: "+Status.Text);

            // Off again: nothing is written, whatever ends.
            testLogFolder=Path.Combine(root,"Test log");cfg.TestLog=false;
            TestLogStart(new RunPlan{Task="Sign in",Mode=2,Vendor=0});
            Dispatch(new Dictionary<string,object>{{"kind","step"},{"text","click 10 20"}});
            await TestLogEnd(new TaskResult{Task="Sign in",Mode=2,Outcome="stopped"});
            TestLogDesksEnded();await testLogWriting;
            expect(Directory.GetFiles(testLogFolder).Length==0,"something was written with the log off");
        }finally{
            testLogFolder=savedFolder;cfg.TestLog=savedOn;testLogConfirm=savedConfirm;
            desks.Clear();desks.AddRange(savedDesks);deskCols=savedCols;deskTopic=savedTopic;
            ShowTestLogHome();Restore();Back();
            try{if(Directory.Exists(root))Directory.Delete(root,true);}catch(IOException){}
        }
    }
}

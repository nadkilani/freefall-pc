using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using System.Threading.Tasks;

// Scripted cases for the Full access rules (pc/features/FullAccessRules.cs). C# 5, like the app.
// Prints one line per failure and "full access rules: N checks passed" when all pass.
static class Program {
    static int checks, failures;
    static void Expect(bool ok,string what){
        checks++;
        if(!ok){failures++;Console.WriteLine("FAIL "+what);}
    }
    static void Same(string got,string want,string what){Expect(got==want,what+": got <"+got+"> want <"+want+">");}

    // How a Windows program reads its command line back (the C runtime and CommandLineToArgvW rules).
    static List<string> Split(string line){
        var args=new List<string>();
        int i=0;
        while(i<line.Length){
            while(i<line.Length && (line[i]==' ' || line[i]=='\t'))i++;
            if(i>=line.Length)break;
            var b=new StringBuilder();bool quoted=false;
            while(i<line.Length && (quoted || (line[i]!=' ' && line[i]!='\t'))){
                int slashes=0;
                while(i<line.Length && line[i]=='\\'){slashes++;i++;}
                if(i<line.Length && line[i]=='"'){
                    b.Append('\\',slashes/2);
                    if(slashes%2==1){b.Append('"');i++;}
                    else if(quoted && i+1<line.Length && line[i+1]=='"'){b.Append('"');i+=2;}
                    else{quoted=!quoted;i++;}
                }else{
                    b.Append('\\',slashes);
                    if(i<line.Length && (quoted || (line[i]!=' ' && line[i]!='\t'))){b.Append(line[i]);i++;}
                }
            }
            args.Add(b.ToString());
        }
        return args;
    }

    static void Quoting(){
        Same(FullAccessRules.Quote("plain"),"plain","no quotes when none are needed");
        Same(FullAccessRules.Quote(@"C:\Program Files\Jump Master\JumpMaster.exe"),"\"C:\\Program Files\\Jump Master\\JumpMaster.exe\"","a path with spaces");
        Same(FullAccessRules.Quote(@"C:\A B\"),"\"C:\\A B\\\\\"","a trailing backslash is doubled before the closing quote");
        Same(FullAccessRules.Quote(""),"\"\"","an empty argument");
        Same(FullAccessRules.Quote("say \"hi\""),"\"say \\\"hi\\\"\"","inner quotes");
        foreach(var s in new[]{"plain",@"C:\Program Files\x.exe",@"C:\A B\",@"\\server\share\a b\",@"a\\""b",""," ","tab\there",@"C:\Users\Zoë Ann\AppData\Local\Temp\jump-master-task-1.xml","S-1-5-21-1-2-3-1001",@"Jump Master\Start S-1"}){
            var back=Split("x "+FullAccessRules.Quote(s));
            Expect(back.Count==2 && back[1]==s,"round trip of <"+s+">: "+String.Join("|",back));
        }
    }

    static void CommandLines(){
        string sid="S-1-5-21-111-222-333-1001";
        Same(FullAccessRules.TaskName(sid,false),@"Jump Master\Start S-1-5-21-111-222-333-1001","task name");
        Same(FullAccessRules.TaskName(sid,true),@"Jump Master\Start in tray S-1-5-21-111-222-333-1001","tray task name");
        string name=FullAccessRules.TaskName(sid,false);
        string xml=@"C:\Users\Ann Lee\AppData\Local\Temp\jump-master-task-ab.xml";
        Same(FullAccessRules.CreateArgs(name,xml),"/Create /TN \"Jump Master\\Start S-1-5-21-111-222-333-1001\" /XML \"C:\\Users\\Ann Lee\\AppData\\Local\\Temp\\jump-master-task-ab.xml\" /F","install");
        Same(FullAccessRules.DeleteArgs(name),"/Delete /TN \"Jump Master\\Start S-1-5-21-111-222-333-1001\" /F","remove");
        Same(FullAccessRules.RunArgs(name),"/Run /TN \"Jump Master\\Start S-1-5-21-111-222-333-1001\"","run");
        Same(FullAccessRules.QueryArgs(FullAccessRules.TaskName(sid,true)),"/Query /TN \"Jump Master\\Start in tray S-1-5-21-111-222-333-1001\" /XML","query");
        var parts=Split(FullAccessRules.CreateArgs(name,xml));
        Expect(parts.SequenceEqual(new[]{"/Create","/TN",name,"/XML",xml,"/F"}),"install reads back as six arguments: "+String.Join("|",parts));
        // The helper's command line: actions and values, paths with spaces intact.
        var actions=new List<KeyValuePair<string,string>>{
            new KeyValuePair<string,string>("register",sid),
            new KeyValuePair<string,string>("secure-on",@"C:\Users\Ann Lee\AppData\Local\FreefallPC\secure-desktop-before.txt")};
        var back=FullAccessRules.ParseHelper(Split(FullAccessRules.HelperArgs(actions)).ToArray());
        Expect(back!=null && back.Count==2 && back[0].Key=="register" && back[0].Value==sid && back[1].Key=="secure-on" && back[1].Value==actions[1].Value,"helper round trip");
        Expect(FullAccessRules.ParseHelper(new[]{"--full-access"})==null,"helper without actions");
        Expect(FullAccessRules.ParseHelper(new[]{"--full-access","register"})==null,"helper action without value");
        Expect(FullAccessRules.ParseHelper(new[]{"--full-access","format","C:"})==null,"helper unknown action");
        Expect(FullAccessRules.ParseHelper(new[]{"--tray"})==null,"a normal start is not the helper");
        Expect(FullAccessRules.ParseHelper(new string[0])==null,"no arguments");
    }

    static void Definition(){
        string sid="S-1-5-21-1-2-3-1001";
        string exe=@"C:\Users\Ann & Lee\AppData\Local\Jump Master\JumpMaster.exe";
        string open=FullAccessRules.TaskXml(exe,sid,false), tray=FullAccessRules.TaskXml(exe,sid,true);
        foreach(var want in new[]{"<UserId>"+sid+"</UserId>","<RunLevel>HighestAvailable</RunLevel>","<LogonType>InteractiveToken</LogonType>",
                "<MultipleInstancesPolicy>Parallel</MultipleInstancesPolicy>","<ExecutionTimeLimit>PT0S</ExecutionTimeLimit>","<Priority>4</Priority>",
                "<DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>","<StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>",
                "Ann &amp; Lee","<WorkingDirectory>C:\\Users\\Ann &amp; Lee\\AppData\\Local\\Jump Master</WorkingDirectory>"})
            Expect(open.Contains(want),"task definition has "+want);
        Expect(!open.Contains("<Arguments>") && tray.Contains("<Arguments>--tray</Arguments>"),"only the tray task starts in the tray");
        Expect(!open.Contains("Trigger"),"the task runs on demand only");
        Expect(!open.Contains("Ann & Lee"),"the path is escaped");
        var t=FullAccessRules.ParseTask(open);
        Expect(t.Exists && t.Enabled && t.Command==exe && t.Arguments=="","task reads back: "+t.Command);
        t=FullAccessRules.ParseTask(tray);
        Expect(t.Arguments=="--tray","tray task reads back");
    }

    static void States(){
        Expect(!FullAccessRules.ParseTask(null).Exists,"no output: no task");
        Expect(!FullAccessRules.ParseTask("").Exists,"empty output: no task");
        Expect(!FullAccessRules.ParseTask("ERROR: The system cannot find the file specified.").Exists,"an error: no task");
        string head="<?xml version=\"1.0\" encoding=\"UTF-16\"?>\r\n<Task version=\"1.2\" xmlns=\"http://schemas.microsoft.com/windows/2004/02/mit/task\">";
        var off=FullAccessRules.ParseTask(head+"<Triggers><LogonTrigger><Enabled>true</Enabled></LogonTrigger></Triggers><Settings><Enabled>false</Enabled></Settings><Actions><Exec><Command>C:\\a.exe</Command></Exec></Actions></Task>");
        Expect(off.Exists && !off.Enabled,"a task turned off in its settings, though its trigger is on");
        var on=FullAccessRules.ParseTask(head+"<Settings><Priority>4</Priority></Settings><Actions><Exec><Command>\"C:\\A B\\a.exe\"</Command></Exec></Actions></Task>");
        Expect(on.Exists && on.Enabled && on.Command=="C:\\A B\\a.exe","no Enabled element means on; quotes are removed");
        var upper=FullAccessRules.ParseTask(head+"<Settings>\r\n    <Enabled> False </Enabled>\r\n</Settings></Task>");
        Expect(upper.Exists && !upper.Enabled,"Enabled is read in any case and spacing");

        string exe=@"C:\Users\Ann\AppData\Local\Jump Master\JumpMaster.exe", note;
        var good=new AdminTask{Exists=true,Enabled=true,Command=exe};
        Expect(FullAccessRules.Plan(exe,exe,true,good,out note)==StartPlan.RunTask && note==null,"set up: hand over to the task");
        Expect(FullAccessRules.Plan(exe,exe.ToUpperInvariant(),true,good,out note)==StartPlan.RunTask,"paths compare without case");
        Expect(FullAccessRules.Plan(exe,exe,true,new AdminTask(),out note)==StartPlan.Normal && note!=null && note.Contains("missing"),"missing task: normal start, said");
        Expect(FullAccessRules.Plan(exe,exe,true,null,out note)==StartPlan.Normal && note!=null,"unknown task: normal start");
        Expect(FullAccessRules.Plan(exe,exe,true,new AdminTask{Exists=true,Enabled=false},out note)==StartPlan.Normal && note.Contains("turned off"),"disabled task: normal start, said");
        string old=@"C:\Users\Ann\AppData\Local\Freefall PC 0.4\FreefallPC.exe";
        Expect(FullAccessRules.Plan(exe,old,false,good,out note)==StartPlan.Repair,"the copy moved: register this one again");
        Expect(FullAccessRules.Plan(exe,old,true,good,out note)==StartPlan.Normal && note.Contains(@"C:\Users\Ann\AppData\Local\Freefall PC 0.4"),"another copy is set up: normal start, names it");
        Expect(FullAccessRules.Plan(@"D:\Portable\Jump Master\JumpMaster.exe",exe,true,good,out note)==StartPlan.Normal,"a portable copy next to the installed one starts normally");
        Expect(FullAccessRules.CanElevate(true,1) && FullAccessRules.CanElevate(false,3) && !FullAccessRules.CanElevate(false,1) && !FullAccessRules.CanElevate(false,0),"who can run as administrator");
        Expect(FullAccessRules.MicrophoneAllowed(null,null,null),"no consent values: allowed");
        Expect(FullAccessRules.MicrophoneAllowed("Allow","Allow","Allow"),"all allowed");
        Expect(!FullAccessRules.MicrophoneAllowed("Deny","Allow","Allow"),"the PC denies");
        Expect(!FullAccessRules.MicrophoneAllowed(null,"deny",null),"the account denies");
        Expect(!FullAccessRules.MicrophoneAllowed("Allow","Allow","Deny"),"desktop apps denied");
    }

    class FakeStore : IDwordStore {
        public int? Value; public int Writes;
        public int? Read(){return Value;}
        public void Write(int? v){Value=v;Writes++;}
    }
    class FakeMemory : IRemembered {
        public string Text;   // the file: null when there is none
        public bool Has{get{int? v;return FullAccessRules.ParseMemory(Text,out v);}}
        public int? Value{get{int? v;FullAccessRules.ParseMemory(Text,out v);return v;}}
        public void Keep(int? v){Text=FullAccessRules.MemoryText(v);}
        public void Forget(){Text=null;}
    }

    static void Remember(){
        // No value before (the Windows default): on sets 0, off deletes the value again.
        var store=new FakeStore();var memory=new FakeMemory();
        FullAccessRules.SecureDesktopOn(store,memory);
        Expect(store.Value==0 && memory.Text=="absent","on from absent");
        FullAccessRules.SecureDesktopOn(store,memory);
        Expect(memory.Text=="absent","a second on keeps the value from before");
        FullAccessRules.SecureDesktopOff(store,memory);
        Expect(store.Value==null && memory.Text==null,"off restores absent and forgets");
        // 1 before.
        store=new FakeStore{Value=1};memory=new FakeMemory();
        FullAccessRules.SecureDesktopOn(store,memory);
        FullAccessRules.SecureDesktopOff(store,memory);
        Expect(store.Value==1 && memory.Text==null,"off restores 1");
        // Already 0 before Jump Master: off leaves it 0.
        store=new FakeStore{Value=0};memory=new FakeMemory();
        FullAccessRules.SecureDesktopOn(store,memory);
        FullAccessRules.SecureDesktopOff(store,memory);
        Expect(store.Value==0,"off restores 0 when it was 0");
        // Nothing remembered: off changes nothing.
        store=new FakeStore{Value=0};memory=new FakeMemory();
        FullAccessRules.SecureDesktopOff(store,memory);
        Expect(store.Value==0 && store.Writes==0,"off without memory writes nothing");
        // A memory file that is not ours reads as nothing remembered.
        memory=new FakeMemory{Text="garbage"};
        Expect(!memory.Has,"an unreadable memory is not a memory");
        int? v;
        Expect(FullAccessRules.ParseMemory(" 1\r\n",out v) && v==1,"memory with spaces and a line end");
        Expect(FullAccessRules.MemoryText(null)=="absent" && FullAccessRules.MemoryText(2)=="2","memory text");
    }

    static void Everything(){
        var order=new List<string>();
        Func<string,Func<AccessResult>,KeyValuePair<string,Func<Task<AccessResult>>>> step=(name,result)=>
            new KeyValuePair<string,Func<Task<AccessResult>>>(name,async delegate{
                order.Add(name+" start");
                await Task.Delay(5);
                order.Add(name+" end");
                return result();
            });
        var steps=new List<KeyValuePair<string,Func<Task<AccessResult>>>>{
            step("Run as administrator",()=>AccessResult.Ask("Answer yes in the Windows prompt to turn this on.")),
            step("Windows permission prompts",()=>{throw new InvalidOperationException("Windows did not take the change (error 5).");}),
            step("Microphone",()=>AccessResult.Ok("Windows lets desktop apps use the microphone.")),
            step("Stay awake during a task",()=>AccessResult.Ok("")),
            step("Start with Windows",()=>null),
        };
        var report=FullAccessRules.RunAll(steps).Result;
        Expect(String.Join(",",order)=="Run as administrator start,Run as administrator end,Windows permission prompts start,Windows permission prompts end,Microphone start,Microphone end,Stay awake during a task start,Stay awake during a task end,Start with Windows start,Start with Windows end",
            "each step runs after the one before: "+String.Join(",",order));
        var lines=report.Select(r=>FullAccessRules.ReportLine(r.Key,r.Value)).ToArray();
        var want=new[]{
            "Run as administrator · Needs you. Answer yes in the Windows prompt to turn this on.",
            "Windows permission prompts · Could not. Windows did not take the change (error 5).",
            "Microphone · Done. Windows lets desktop apps use the microphone.",
            "Stay awake during a task · Done",
            "Start with Windows · Could not. No result.",
        };
        Expect(lines.Length==5,"every step is reported");
        for(int i=0;i<Math.Min(lines.Length,want.Length);i++)Same(lines[i],want[i],"report line "+(i+1));
    }

    static int Main(){
        Quoting();
        CommandLines();
        Definition();
        States();
        Remember();
        Everything();
        if(failures>0){Console.WriteLine(failures+" of "+checks+" checks failed");return 1;}
        Console.WriteLine("full access rules: "+checks+" checks passed");
        return 0;
    }
}

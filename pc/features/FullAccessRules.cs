using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;

// Full access (pc/features/FullAccess.cs): the pure rules, no Windows calls, so they
// also build for .NET 8 and run on any OS with the cases in pc/check/fullaccess/Program.cs
// (pc/tests/test_full_access.py). C# 5, like the app.

// What Task Scheduler says about one task. Exists false: there is no such task.
class AdminTask {
    public bool Exists, Enabled;
    public string Command, Arguments;
}

// What a normal start of the app does when Run as administrator is on.
enum StartPlan { Normal, RunTask, Repair }

// One line of "Turn everything on": done, needs the person (a Windows prompt or page), or could not.
class AccessResult {
    public const string Done="done", NeedsYou="needs you", CouldNot="could not";
    public string State, Text;
    public static AccessResult Ok(string text){return new AccessResult{State=Done,Text=text};}
    public static AccessResult Ask(string text){return new AccessResult{State=NeedsYou,Text=text};}
    public static AccessResult No(string text){return new AccessResult{State=CouldNot,Text=text};}
}

// A registry DWORD that may be absent (null). The app passes the real HKLM value; the checks pass a fake.
interface IDwordStore {
    int? Read();
    void Write(int? value);   // null deletes the value
}

// Where the value from before is kept. Has false: nothing is remembered (Jump Master did not change it).
interface IRemembered {
    bool Has { get; }
    int? Value { get; }
    void Keep(int? value);
    void Forget();
}

static class FullAccessRules {
    public const string Folder="Jump Master";
    public const string HelperFlag="--full-access";
    public const string TrayArg="--tray";

    // The two tasks of this Windows account: one opens the window, one starts in the tray (sign in).
    public static string TaskName(string sid,bool tray){
        return Folder+"\\"+(tray?"Start in tray ":"Start ")+sid;
    }

    // One argument quoted the way CommandLineToArgvW and the C runtime read it back.
    public static string Quote(string arg){
        if(arg==null)arg="";
        if(arg.Length>0 && arg.IndexOfAny(new[]{' ','\t','\n','\v','"'})<0)return arg;
        var b=new StringBuilder("\"");
        int slashes=0;
        foreach(char c in arg){
            if(c=='\\'){slashes++;continue;}
            if(c=='"'){b.Append('\\',slashes*2+1);b.Append('"');}
            else{b.Append('\\',slashes);b.Append(c);}
            slashes=0;
        }
        b.Append('\\',slashes*2);
        b.Append('"');
        return b.ToString();
    }
    public static string Join(IEnumerable<string> args){return String.Join(" ",args.Select(Quote));}

    // schtasks.exe command lines.
    public static string CreateArgs(string name,string xmlPath){return Join(new[]{"/Create","/TN",name,"/XML",xmlPath,"/F"});}
    public static string DeleteArgs(string name){return Join(new[]{"/Delete","/TN",name,"/F"});}
    public static string RunArgs(string name){return Join(new[]{"/Run","/TN",name});}
    public static string QueryArgs(string name){return Join(new[]{"/Query","/TN",name,"/XML"});}

    static string Escape(string s){
        return (s??"").Replace("&","&amp;").Replace("<","&lt;").Replace(">","&gt;").Replace("\"","&quot;").Replace("'","&apos;");
    }
    static string Unescape(string s){
        return s.Replace("&lt;","<").Replace("&gt;",">").Replace("&quot;","\"").Replace("&apos;","'").Replace("&amp;","&");
    }

    // The task: this account, highest privileges, started on demand only, never stopped by
    // Task Scheduler, normal priority, a second start allowed (it wakes the running copy).
    public static string TaskXml(string exe,string sid,bool tray){
        string dir=exe.Substring(0,Math.Max(0,exe.LastIndexOf('\\')));
        var x=new StringBuilder();
        x.Append("<?xml version=\"1.0\" encoding=\"UTF-16\"?>\r\n");
        x.Append("<Task version=\"1.2\" xmlns=\"http://schemas.microsoft.com/windows/2004/02/mit/task\">\r\n");
        x.Append("  <RegistrationInfo><Description>Starts Jump Master as administrator without a prompt. Turn it off in Jump Master settings, under full access.</Description></RegistrationInfo>\r\n");
        x.Append("  <Principals><Principal id=\"Author\"><UserId>").Append(Escape(sid)).Append("</UserId><LogonType>InteractiveToken</LogonType><RunLevel>HighestAvailable</RunLevel></Principal></Principals>\r\n");
        x.Append("  <Settings>\r\n");
        x.Append("    <MultipleInstancesPolicy>Parallel</MultipleInstancesPolicy>\r\n");
        x.Append("    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>\r\n");
        x.Append("    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>\r\n");
        x.Append("    <AllowHardTerminate>false</AllowHardTerminate>\r\n");
        x.Append("    <AllowStartOnDemand>true</AllowStartOnDemand>\r\n");
        x.Append("    <Enabled>true</Enabled>\r\n");
        x.Append("    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>\r\n");
        x.Append("    <Priority>4</Priority>\r\n");
        x.Append("  </Settings>\r\n");
        x.Append("  <Actions Context=\"Author\"><Exec><Command>").Append(Escape(Quote(exe))).Append("</Command>");
        if(tray)x.Append("<Arguments>").Append(TrayArg).Append("</Arguments>");
        x.Append("<WorkingDirectory>").Append(Escape(dir)).Append("</WorkingDirectory></Exec></Actions>\r\n");
        x.Append("</Task>\r\n");
        return x.ToString();
    }

    // schtasks /Query /XML output, or null/empty when the query failed (no such task).
    public static AdminTask ParseTask(string xml){
        var t=new AdminTask();
        if(String.IsNullOrWhiteSpace(xml) || xml.IndexOf("<Task",StringComparison.Ordinal)<0)return t;
        t.Exists=true;
        var settings=Regex.Match(xml,@"<Settings>(.*?)</Settings>",RegexOptions.Singleline);
        var enabled=settings.Success?Regex.Match(settings.Groups[1].Value,@"<Enabled>\s*(\w+)\s*</Enabled>"):Match.Empty;
        t.Enabled=!enabled.Success || !String.Equals(enabled.Groups[1].Value,"false",StringComparison.OrdinalIgnoreCase);
        var command=Regex.Match(xml,@"<Command>(.*?)</Command>",RegexOptions.Singleline);
        if(command.Success)t.Command=Unescape(command.Groups[1].Value).Trim().Trim('"');
        var args=Regex.Match(xml,@"<Arguments>(.*?)</Arguments>",RegexOptions.Singleline);
        t.Arguments=args.Success?Unescape(args.Groups[1].Value).Trim():"";
        return t;
    }

    static bool SamePath(string a,string b){
        return !String.IsNullOrEmpty(a) && !String.IsNullOrEmpty(b) &&
            String.Equals(a.Trim().TrimEnd('\\'),b.Trim().TrimEnd('\\'),StringComparison.OrdinalIgnoreCase);
    }

    // A normal (not elevated) start with Run as administrator on. recorded: the copy the task
    // was registered for; recordedExists: that file is still there. note: why it starts normally.
    // The task's own command is not compared: schtasks may print it in a code page that garbles
    // a path with other letters, and a false mismatch would ask for a Windows prompt at every start.
    public static StartPlan Plan(string current,string recorded,bool recordedExists,AdminTask task,out string note){
        note=null;
        if(!SamePath(current,recorded)){
            if(!recordedExists)return StartPlan.Repair;   // moved or updated to a new folder: register this copy again
            note="Run as administrator is set up for the copy of Jump Master in "+Dir(recorded)+". Turn it off and on again here to use this copy.";
            return StartPlan.Normal;
        }
        if(task==null || !task.Exists){
            note="The administrator start task is missing from the task scheduler, so Jump Master started without administrator rights. Turn run as administrator off and on again to fix it.";
            return StartPlan.Normal;
        }
        if(!task.Enabled){
            note="The administrator start task is turned off in the task scheduler, so Jump Master started without administrator rights. Turn it on there, or turn run as administrator off and on again.";
            return StartPlan.Normal;
        }
        return StartPlan.RunTask;
    }
    static string Dir(string path){int i=path.LastIndexOf('\\');return i>0?path.Substring(0,i):path;}

    // The elevated helper: FullAccessRules.HelperFlag, then pairs of action and value.
    // register <sid>, remove <sid>, secure-on <memory file>, secure-off <memory file>.
    public static readonly string[] Actions={"register","remove","secure-on","secure-off"};
    public static List<KeyValuePair<string,string>> ParseHelper(string[] args){
        if(args==null || args.Length<3 || args[0]!=HelperFlag || (args.Length-1)%2!=0)return null;
        var list=new List<KeyValuePair<string,string>>();
        for(int i=1;i<args.Length;i+=2){
            if(!Actions.Contains(args[i]) || String.IsNullOrEmpty(args[i+1]))return null;
            list.Add(new KeyValuePair<string,string>(args[i],args[i+1]));
        }
        return list;
    }
    public static string HelperArgs(IEnumerable<KeyValuePair<string,string>> actions){
        var all=new List<string>{HelperFlag};
        foreach(var a in actions){all.Add(a.Key);all.Add(a.Value);}
        return Join(all);
    }

    // PromptOnSecureDesktop: 0 shows Windows permission prompts on the normal desktop.
    // Turning on remembers the value from before once (absent included); turning off puts it back.
    public static void SecureDesktopOn(IDwordStore store,IRemembered memory){
        if(!memory.Has)memory.Keep(store.Read());
        store.Write(0);
    }
    public static void SecureDesktopOff(IDwordStore store,IRemembered memory){
        if(!memory.Has)return;   // Jump Master did not change it: leave the PC's own choice alone
        store.Write(memory.Value);
        memory.Forget();
    }
    // The remembered value as one line of text, and back. "absent": there was no value.
    public static string MemoryText(int? value){return value.HasValue?value.Value.ToString():"absent";}
    public static bool ParseMemory(string text,out int? value){
        value=null;
        if(text==null)return false;
        text=text.Trim();
        if(text=="absent")return true;
        int n;
        if(Int32.TryParse(text,out n)){value=n;return true;}
        return false;
    }

    // Windows lets desktop apps use the microphone unless one of the consent switches says Deny:
    // the PC's (HKLM), the account's, or the account's switch for desktop apps.
    public static bool MicrophoneAllowed(string machine,string account,string desktopApps){
        foreach(var v in new[]{machine,account,desktopApps})
            if(String.Equals(v,"Deny",StringComparison.OrdinalIgnoreCase))return false;
        return true;
    }

    // An account can run Jump Master as administrator when it already does, or when Windows
    // gave it a limited token of an administrator (token elevation type 3).
    public static bool CanElevate(bool elevated,int elevationType){return elevated || elevationType==3;}

    // "Turn everything on": every step in order, each reported; a step that throws could not.
    // A step runs only after the one before it has finished.
    public static async Task<List<KeyValuePair<string,AccessResult>>> RunAll(IList<KeyValuePair<string,Func<Task<AccessResult>>>> steps){
        var report=new List<KeyValuePair<string,AccessResult>>();
        foreach(var s in steps){
            AccessResult r;
            try{r=await s.Value();}
            catch(Exception e){r=AccessResult.No(e.Message);}
            if(r==null)r=AccessResult.No("No result.");
            report.Add(new KeyValuePair<string,AccessResult>(s.Key,r));
        }
        return report;
    }
    public static string ReportLine(string name,AccessResult r){
        string state=r.State==AccessResult.Done?"Done":r.State==AccessResult.NeedsYou?"Needs you":"Could not";
        return name+" · "+state+(String.IsNullOrEmpty(r.Text)?"":". "+r.Text);
    }
}

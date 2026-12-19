using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Security.AccessControl;
using System.Security.Principal;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using Path = System.IO.Path;
using Forms = System.Windows.Forms;

// Full access: one place in Settings to give Jump Master everything it can use.
// 1 Run as administrator, without a Windows prompt at every start: a scheduled task of this
//   account with highest privileges starts the app; a normal start hands over to it (Main calls
//   FullAccessStart first). 2 Windows permission prompts on the normal desktop, where an elevated
//   Jump Master can see them (the review still asks the person first). 3 The microphone consent.
//   4 Keep the PC awake while a task runs. 5 Start with Windows in the tray (the core shortcut).
// The pure rules are in FullAccessRules.cs and run on any OS (pc/check/fullaccess).
static class FullAccessNative {
    [DllImport("kernel32.dll")] static extern uint SetThreadExecutionState(uint flags);
    [DllImport("kernel32.dll")] static extern IntPtr GetCurrentProcess();
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);
    [DllImport("advapi32.dll",SetLastError=true)] static extern bool OpenProcessToken(IntPtr process,uint access,out IntPtr token);
    [DllImport("advapi32.dll",SetLastError=true)] static extern bool GetTokenInformation(IntPtr token,int cls,out int info,int length,out int returned);
    const uint Continuous=0x80000000, SystemRequired=0x1, DisplayRequired=0x2;

    // Keep the PC and the display awake (on), or let them sleep again (off). Per thread: call both from the UI thread.
    public static bool Awake(bool on){return SetThreadExecutionState(on?Continuous|SystemRequired|DisplayRequired:Continuous)!=0;}

    // 1 default (a standard account, or UAC off), 2 elevated, 3 an administrator's limited token. 0: unknown.
    public static int ElevationType(){
        IntPtr token;
        if(!OpenProcessToken(GetCurrentProcess(),0x0008,out token))return 0;
        try{
            int type,size;
            return GetTokenInformation(token,18,out type,4,out size)?type:0;
        }finally{CloseHandle(token);}
    }
}

// PromptOnSecureDesktop under HKLM Policies\System. Writing needs administrator rights.
class SecureDesktopValue : IDwordStore {
    const string Key=@"SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System", Name="PromptOnSecureDesktop";
    public int? Read(){
        using(var k=Microsoft.Win32.Registry.LocalMachine.OpenSubKey(Key)){
            object v=k==null?null:k.GetValue(Name);
            if(v is int)return (int)v;
            return null;
        }
    }
    public void Write(int? value){
        using(var k=Microsoft.Win32.Registry.LocalMachine.OpenSubKey(Key,true)){
            if(k==null)throw new InvalidOperationException("Windows has no user account control policy key.");
            if(value.HasValue)k.SetValue(Name,value.Value,Microsoft.Win32.RegistryValueKind.DWord);
            else k.DeleteValue(Name,false);
        }
    }
}

// The value from before, in a file of the person's own app data folder.
class RememberedFile : IRemembered {
    readonly string path;
    public RememberedFile(string path){this.path=path;}
    public bool Has{get{int? v;return File.Exists(path) && FullAccessRules.ParseMemory(File.ReadAllText(path),out v);}}
    public int? Value{get{int? v;FullAccessRules.ParseMemory(File.Exists(path)?File.ReadAllText(path):null,out v);return v;}}
    public void Keep(int? value){
        Directory.CreateDirectory(Path.GetDirectoryName(path));
        File.WriteAllText(path,FullAccessRules.MemoryText(value));
    }
    public void Forget(){if(File.Exists(path))File.Delete(path);}
}

partial class Desktop {
    // Paths are properties: a static field here could be set before Folder in App.cs.
    static string AccessFile{get{return Path.Combine(Folder,"full-access.txt");}}
    static string SecureMemoryFile{get{return Path.Combine(Folder,"secure-desktop-before.txt");}}
    static string AccessReportFile{get{return Path.Combine(Folder,"full-access-report.txt");}}
    static string AccountSid{get{return WindowsIdentity.GetCurrent().User.Value;}}
    static string ExePath{get{using(var p=Process.GetCurrentProcess())return p.MainModule.FileName;}}
    // The names App.cs Main gives its single instance mutex and wake event.
    static string InstanceName(string kind){return @"Local\FreefallPC."+kind+"."+AccountSid;}
    const int ElevationCancelled=-1223;

    // Why this start is not elevated though Run as administrator is on; set by FullAccessStart.
    static string accessStartNote;

    CheckBox accessAdmin, accessPrompts, accessMic, accessAwake, accessReady;
    TextBlock accessAdminNote, accessPromptsNote, accessMicNote, accessReport;
    Button accessAll;
    FrameworkElement accessSection;
    bool awakeHeld, accessBusy;
    AccessResult foldedPrompts;

    // ---- the start: called first in Main. True: this process is done (code is its exit code).
    static bool FullAccessStart(string[] args,out int code){
        code=0;
        if(args.Length>0 && args[0]==FullAccessRules.HelperFlag){
            var actions=FullAccessRules.ParseHelper(args);
            code=actions==null?2:RunAccessHelper(actions);
            return true;
        }
        try{
            if(SetupNative.SelfElevated()!=false)return false;
            if(HandOver(args))return true;
        }catch(Exception e){accessStartNote="Jump Master could not start as administrator: "+e.Message;}
        // A normal start. An elevated copy of this account would refuse it its single instance objects.
        try{
            if(ElevatedCopyRunning()){
                MessageBox.Show("Jump Master is already running as administrator. Open it from the system tray.","Jump Master");
                return true;
            }
        }catch(Exception){}
        return false;
    }
    // Run as administrator is on: start the task instead. False: start normally (accessStartNote says why).
    static bool HandOver(string[] args){
        string recorded;
        if(!ReadAccess().TryGetValue("admin",out recorded))return false;
        string exe=ExePath, sid=AccountSid, note;
        var task=QueryTask(FullAccessRules.TaskName(sid,false));
        var plan=FullAccessRules.Plan(exe,recorded,File.Exists(recorded),task,out note);
        if(plan==StartPlan.Repair){
            // This copy moved (an update to a new folder): register it again, one Windows prompt.
            int done=ElevateHelper(exe,new[]{new KeyValuePair<string,string>("register",sid)});
            if(done!=0){
                accessStartNote=done==ElevationCancelled?
                    "Jump Master moved to a new folder, so run as administrator needs one Windows prompt again. Answer yes next time, or turn it off below.":
                    "Jump Master moved to a new folder and could not set up run as administrator again (error "+done+").";
                return false;
            }
            WriteAccess("admin",exe);
            plan=StartPlan.RunTask;
        }
        if(plan!=StartPlan.RunTask){accessStartNote=note;return false;}
        string output;
        int ran=Schtasks(FullAccessRules.RunArgs(FullAccessRules.TaskName(sid,args.Contains(FullAccessRules.TrayArg))),out output);
        if(ran==0)return true;
        accessStartNote="The task scheduler did not start Jump Master as administrator (error "+ran+"), so it started without administrator rights.";
        return false;
    }

    // An elevated Jump Master of this account is running and this one is not: Windows will not
    // let this process open its single instance objects.
    static bool ElevatedCopyRunning(){
        try{using(Mutex.OpenExisting(InstanceName("Instance"),MutexRights.Synchronize)){}}
        catch(UnauthorizedAccessException){return true;}
        catch(WaitHandleCannotBeOpenedException){}
        try{using(EventWaitHandle.OpenExisting(InstanceName("Open"),EventWaitHandleRights.Synchronize|EventWaitHandleRights.Modify)){}}
        catch(UnauthorizedAccessException){return true;}
        catch(WaitHandleCannotBeOpenedException){}
        return false;
    }

    // ---- the elevated helper (FullAccessRules.HelperFlag): register or remove the tasks, the prompt setting.
    static int RunAccessHelper(List<KeyValuePair<string,string>> actions){
        int failed=0;
        foreach(var a in actions){
            try{
                if(a.Key=="register"){
                    foreach(bool tray in new[]{false,true}){
                        string xml=Path.Combine(Path.GetTempPath(),"jump-master-task-"+Guid.NewGuid().ToString("N")+".xml");
                        File.WriteAllText(xml,FullAccessRules.TaskXml(ExePath,a.Value,tray),Encoding.Unicode);
                        try{
                            string output;
                            int code=Schtasks(FullAccessRules.CreateArgs(FullAccessRules.TaskName(a.Value,tray),xml),out output);
                            if(code!=0 && failed==0)failed=code>0?code:3;
                        }finally{File.Delete(xml);}
                    }
                }else if(a.Key=="remove"){
                    foreach(bool tray in new[]{false,true}){
                        string output;string name=FullAccessRules.TaskName(a.Value,tray);
                        Schtasks(FullAccessRules.DeleteArgs(name),out output);
                        if(QueryTask(name).Exists && failed==0)failed=4;
                    }
                }else if(a.Key=="secure-on")FullAccessRules.SecureDesktopOn(new SecureDesktopValue(),new RememberedFile(a.Value));
                else if(a.Key=="secure-off")FullAccessRules.SecureDesktopOff(new SecureDesktopValue(),new RememberedFile(a.Value));
            }catch(Exception){if(failed==0)failed=5;}
        }
        return failed;
    }

    // Run this exe elevated with helper actions and wait. ElevationCancelled when the person said no.
    static int ElevateHelper(string exe,IEnumerable<KeyValuePair<string,string>> actions){
        try{
            using(var p=Process.Start(new ProcessStartInfo(exe,FullAccessRules.HelperArgs(actions)){UseShellExecute=true,Verb="runas",WindowStyle=ProcessWindowStyle.Hidden})){
                p.WaitForExit();
                return p.ExitCode;
            }
        }catch(Win32Exception e){
            if(e.NativeErrorCode==1223)return ElevationCancelled;
            throw;
        }
    }
    Task<int> Elevate(IEnumerable<KeyValuePair<string,string>> actions){
        string exe=ExePath;var list=actions.ToList();
        if(SelfElevated)return Task.Run(()=>RunAccessHelper(list));
        return Task.Run(()=>ElevateHelper(exe,list));
    }

    static int Schtasks(string args,out string output){
        output="";
        var start=new ProcessStartInfo(Path.Combine(Environment.SystemDirectory,"schtasks.exe"),args){
            UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardError=true};
        using(var p=Process.Start(start)){
            var errors=p.StandardError.ReadToEndAsync();
            var bytes=new MemoryStream();
            p.StandardOutput.BaseStream.CopyTo(bytes);
            if(!p.WaitForExit(15000)){try{p.Kill();}catch(Exception){}return -1;}
            errors.Wait(1000);
            output=DecodeOutput(bytes.ToArray());
            return p.ExitCode;
        }
    }
    // schtasks writes its XML as UTF-16 or in the console code page.
    static string DecodeOutput(byte[] b){
        if(b.Length>=2 && ((b[0]==0xFF && b[1]==0xFE) || b[1]==0))return Encoding.Unicode.GetString(b).TrimStart('\uFEFF');
        try{return new UTF8Encoding(false,true).GetString(b);}
        catch(ArgumentException){return Encoding.Default.GetString(b);}
    }
    static AdminTask QueryTask(string name){
        string output;
        return Schtasks(FullAccessRules.QueryArgs(name),out output)==0?FullAccessRules.ParseTask(output):new AdminTask();
    }

    // ---- the state file: admin=<the exe the tasks start>, awake=1
    static Dictionary<string,string> ReadAccess(){
        var d=new Dictionary<string,string>();
        try{
            if(File.Exists(AccessFile))
                foreach(var line in File.ReadAllLines(AccessFile)){
                    int i=line.IndexOf('=');
                    if(i>0)d[line.Substring(0,i)]=line.Substring(i+1);
                }
        }catch(Exception){}
        return d;
    }
    static void WriteAccess(string key,string value){
        var d=ReadAccess();
        if(value==null)d.Remove(key);else d[key]=value;
        Directory.CreateDirectory(Folder);
        File.WriteAllLines(AccessFile,d.Select(p=>p.Key+"="+p.Value).ToArray());
    }
    bool AccessOn(string key){return ReadAccess().ContainsKey(key);}

    static bool MicrophoneAllowed(){
        const string store=@"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone";
        Func<Microsoft.Win32.RegistryKey,string,string> read=(root,path)=>{
            using(var k=root.OpenSubKey(path))return k==null?null:k.GetValue("Value") as string;
        };
        return FullAccessRules.MicrophoneAllowed(read(Microsoft.Win32.Registry.LocalMachine,store),
            read(Microsoft.Win32.Registry.CurrentUser,store),read(Microsoft.Win32.Registry.CurrentUser,store+@"\NonPackaged"));
    }

    // ---- the page
    void Init_FullAccess(){
        if(DesktopPreview)return;
        AddSettingsSection("Full access",440,delegate{
            accessAll=Ui.Secondary("Turn everything on","Turn everything on",delegate{TurnEverythingOn();});
            accessAll.HorizontalAlignment=HorizontalAlignment.Left;
            accessReport=Ui.Note("");accessReport.Visibility=Visibility.Collapsed;
            var rows=Ui.Rows(accessAll,accessReport);
            accessSection=rows;
            return rows;
        },delegate(Profile p){RefreshAccess();},null,null);
        // The five switches one by one, behind More settings (SettingsMore.cs). Turn everything
        // on and its report stay in Full access, which Settings opens with.
        AddSettingsSection("Full access, one at a time",441,delegate{
            accessAdmin=Ui.Toggle("Run as administrator");
            accessAdmin.Click+=delegate{AdminClicked();};
            accessAdminNote=Ui.Note("");
            accessPrompts=Ui.Toggle("Show Windows permission prompts where Jump Master can see them");
            accessPrompts.Click+=delegate{PromptsClicked();};
            accessPromptsNote=Ui.Note("This changes the whole PC: permission prompts appear on the normal desktop instead of a separate dimmed screen. Jump Master still asks you before it answers one.");
            accessMic=Ui.Toggle("Let desktop apps use the microphone");
            accessMic.Click+=delegate{MicClicked();};
            accessMicNote=Ui.Note("");
            accessAwake=Ui.Toggle("Keep the PC awake while a task runs");
            accessAwake.Click+=delegate{if(!testing)Safely("Full access",delegate{WriteAccess("awake",accessAwake.IsChecked==true?"1":null);});};
            accessReady=Ui.Toggle("Start with Windows and stay ready in the system tray");
            accessReady.Click+=delegate{ReadyClicked();};
            return Ui.Rows(accessAdmin,accessAdminNote,accessPrompts,accessPromptsNote,accessMic,accessMicNote,accessAwake,accessReady);
        },null,null,null);
        win.Activated+=delegate{if(Prefs.IsVisible && accessAdmin!=null && !accessBusy)RefreshAccess();};
        TaskStarting+=delegate(RunPlan plan){
            if(!testing && !awakeHeld && AccessOn("awake"))awakeHeld=FullAccessNative.Awake(true);
        };
        TaskEnded+=delegate(TaskResult r){ReleaseAwake();};
        AppClosing+=ReleaseAwake;
        if(testing)return;
        // An elevated start: keep the tasks pointing at this copy (it moved, or the task was deleted).
        if(SelfElevated && AccessOn("admin")){
            string exe=ExePath, recorded=ReadAccess()["admin"];
            Task.Run(delegate{
                var task=QueryTask(FullAccessRules.TaskName(AccountSid,false));
                if(!task.Exists || !task.Enabled || !String.Equals(recorded,exe,StringComparison.OrdinalIgnoreCase))
                    if(RunAccessHelper(new List<KeyValuePair<string,string>>{new KeyValuePair<string,string>("register",AccountSid)})==0)WriteAccess("admin",exe);
            });
        }
        // The report of "Turn everything on" from the copy that restarted this one as administrator.
        try{
            var report=new FileInfo(AccessReportFile);
            if(report.Exists){
                string text=File.ReadAllText(report.FullName);
                bool fresh=DateTime.UtcNow-report.LastWriteTimeUtc<TimeSpan.FromMinutes(2);
                report.Delete();
                if(fresh)win.Dispatcher.BeginInvoke(new Action(delegate{
                    Edit();
                    ShowReport(text);
                    if(accessSection!=null)ShowSetting(accessSection);
                }),System.Windows.Threading.DispatcherPriority.ApplicationIdle);
            }
        }catch(Exception){}
    }
    void ReleaseAwake(){
        if(!awakeHeld)return;
        FullAccessNative.Awake(false);awakeHeld=false;
    }
    void ShowReport(string text){
        accessReport.Text=text??"";
        accessReport.Visibility=Show(!String.IsNullOrEmpty(text));
    }

    // Every switch shows what is true now.
    void RefreshAccess(){
        if(accessAdmin==null)return;
        var state=testing?new Dictionary<string,string>():ReadAccess();
        bool elevated=SelfElevated, on=state.ContainsKey("admin");
        accessAdmin.IsChecked=on;
        string now=elevated?"Running as administrator.":"Not elevated.";
        if(on && !elevated)now+=" "+(accessStartNote??"Restart Jump Master to run as administrator.");
        else if(!on && elevated)now+=" Jump Master starts without administrator rights from the next start.";
        else if(on)now+=" Jump Master starts this way without a Windows prompt.";
        else now+=" Windows ignores clicks and typing from Jump Master in apps that run as administrator, and Esc twice is not heard there.";
        accessAdminNote.Text=now;
        int? prompt=null;
        try{prompt=new SecureDesktopValue().Read();}catch(Exception){}
        accessPrompts.IsChecked=prompt==0;
        bool mic=true;
        try{mic=MicrophoneAllowed();}catch(Exception){}
        accessMic.IsChecked=mic;
        accessMicNote.Text=mic?"Windows lets desktop apps use the microphone.":"Windows blocks desktop apps from the microphone. Turn this on to open the Windows page that allows it.";
        accessAwake.IsChecked=state.ContainsKey("awake");
        accessReady.IsChecked=!testing && File.Exists(LoginLink);
    }

    async void AdminClicked(){
        bool want=accessAdmin.IsChecked==true;
        AccessResult r=null;
        accessBusy=true;accessAdmin.IsEnabled=false;
        try{r=want?await AdminOn(false):await AdminOff();}
        catch(Exception e){r=AccessResult.No(e.Message);}
        finally{accessBusy=false;accessAdmin.IsEnabled=true;}
        RefreshAccess();
        ShowReport(FullAccessRules.ReportLine("Run as administrator",r));
        if(want && r.State==AccessResult.Done && !SelfElevated)RestartElevated(null);
    }
    async Task<AccessResult> AdminOn(bool withPrompts){
        foldedPrompts=null;
        if(testing)return AccessResult.No("Not in the self-test.");
        if(!FullAccessRules.CanElevate(SelfElevated,FullAccessNative.ElevationType()))
            return AccessResult.No("Your Windows account is not an administrator. Sign in with an administrator account to turn this on.");
        var actions=new List<KeyValuePair<string,string>>{new KeyValuePair<string,string>("register",AccountSid)};
        bool fold=withPrompts && !SelfElevated;
        if(fold)actions.Add(new KeyValuePair<string,string>("secure-on",SecureMemoryFile));
        int code=await Elevate(actions);
        if(code==ElevationCancelled){
            if(fold)foldedPrompts=AccessResult.Ask("Answer yes in the Windows prompt to change this.");
            return AccessResult.Ask("Answer yes in the Windows prompt to turn this on.");
        }
        if(fold)foldedPrompts=code==0?AccessResult.Ok("Permission prompts show on the normal desktop."):AccessResult.No("Windows did not take the change (error "+code+").");
        if(code!=0)return AccessResult.No("The task scheduler could not set up the start (error "+code+").");
        WriteAccess("admin",ExePath);
        accessStartNote=null;
        return AccessResult.Ok(SelfElevated?"Jump Master runs as administrator now and at every start.":"Jump Master restarts as administrator now.");
    }
    async Task<AccessResult> AdminOff(){
        if(testing)return AccessResult.No("Not in the self-test.");
        string sid=AccountSid;
        // Try without a prompt first; Windows may ask for administrator rights to delete the tasks.
        bool gone=await Task.Run(delegate{
            foreach(bool tray in new[]{false,true}){string o;Schtasks(FullAccessRules.DeleteArgs(FullAccessRules.TaskName(sid,tray)),out o);}
            return !QueryTask(FullAccessRules.TaskName(sid,false)).Exists && !QueryTask(FullAccessRules.TaskName(sid,true)).Exists;
        });
        if(!gone){
            int code=await Elevate(new[]{new KeyValuePair<string,string>("remove",sid)});
            if(code==ElevationCancelled)return AccessResult.Ask("Answer yes in the Windows prompt to turn this off.");
            if(code!=0)return AccessResult.No("The task scheduler could not remove the start (error "+code+").");
        }
        WriteAccess("admin",null);
        accessStartNote=null;
        return AccessResult.Ok(SelfElevated?"Jump Master starts without administrator rights from the next start.":"");
    }

    async void PromptsClicked(){
        bool want=accessPrompts.IsChecked==true;
        AccessResult r;
        accessBusy=true;accessPrompts.IsEnabled=false;
        try{r=await Prompts(want);}
        catch(Exception e){r=AccessResult.No(e.Message);}
        finally{accessBusy=false;accessPrompts.IsEnabled=true;}
        RefreshAccess();
        ShowReport(FullAccessRules.ReportLine("Windows permission prompts",r));
    }
    async Task<AccessResult> Prompts(bool on){
        if(testing)return AccessResult.No("Not in the self-test.");
        if(!on && !new RememberedFile(SecureMemoryFile).Has)
            return AccessResult.No("Windows was set this way before Jump Master changed anything. Change it in Windows, under user account control settings.");
        int code=await Elevate(new[]{new KeyValuePair<string,string>(on?"secure-on":"secure-off",SecureMemoryFile)});
        if(code==ElevationCancelled)return AccessResult.Ask("Answer yes in the Windows prompt to change this.");
        if(code!=0)return AccessResult.No("Windows did not take the change (error "+code+").");
        return AccessResult.Ok(on?(SelfElevated || AccessOn("admin")?"Permission prompts show on the normal desktop.":"Permission prompts show on the normal desktop. Jump Master can answer them once it runs as administrator."):
            "Windows permission prompts are back the way they were.");
    }

    void MicClicked(){
        var r=Microphone();
        RefreshAccess();
        ShowReport(FullAccessRules.ReportLine("Microphone",r));
    }
    AccessResult Microphone(){
        if(testing)return AccessResult.No("Not in the self-test.");
        bool allowed=MicrophoneAllowed();
        // The switch cannot change the Windows setting itself: it opens the page that does, either way.
        Process.Start("ms-settings:privacy-microphone");
        return allowed?AccessResult.Ok("Windows lets desktop apps use the microphone."):
            AccessResult.Ask("Turn on microphone access for desktop apps in the Windows page that opened.");
    }

    void ReadyClicked(){
        AccessResult r;
        try{r=Ready(accessReady.IsChecked==true);}catch(Exception e){r=AccessResult.No(e.Message);}
        RefreshAccess();
        ShowReport(FullAccessRules.ReportLine("Start with Windows",r));
    }
    // The core option of Settings.cs (the Startup folder shortcut), kept in step with its switch.
    AccessResult Ready(bool on){
        if(testing)return AccessResult.No("Not in the self-test.");
        if(on){
            dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
            dynamic link=shell.CreateShortcut(LoginLink);
            link.TargetPath=Forms.Application.ExecutablePath;
            link.Arguments=FullAccessRules.TrayArg;link.WorkingDirectory=Root;link.Save();
        }else if(File.Exists(LoginLink))File.Delete(LoginLink);
        if(Startup!=null)Startup.IsChecked=on;
        return AccessResult.Ok(on?"Jump Master starts in the system tray when you sign in.":"");
    }

    // "Turn everything on": 1 to 5 in order, each reported. When 1 needs a restart, the report
    // waits in a file and the restarted copy shows it here.
    async void TurnEverythingOn(){
        if(accessBusy || Busy)return;
        accessBusy=true;accessAll.IsEnabled=false;
        ShowReport("Turning everything on.");
        bool restart=false;
        try{
            var steps=new List<KeyValuePair<string,Func<Task<AccessResult>>>>();
            steps.Add(new KeyValuePair<string,Func<Task<AccessResult>>>("Run as administrator",async delegate{
                if(AccessOn("admin") && SelfElevated)return AccessResult.Ok("Already on.");
                var r=await AdminOn(true);
                restart=r.State==AccessResult.Done && !SelfElevated;
                return r;
            }));
            steps.Add(new KeyValuePair<string,Func<Task<AccessResult>>>("Windows permission prompts",delegate{
                if(foldedPrompts!=null)return Task.FromResult(foldedPrompts);
                int? now=null;
                try{now=new SecureDesktopValue().Read();}catch(Exception){}
                if(now==0)return Task.FromResult(AccessResult.Ok("Already on."));
                return Prompts(true);
            }));
            steps.Add(new KeyValuePair<string,Func<Task<AccessResult>>>("Microphone",delegate{
                if(!testing && MicrophoneAllowed())return Task.FromResult(AccessResult.Ok("Windows lets desktop apps use the microphone."));
                return Task.FromResult(Microphone());
            }));
            steps.Add(new KeyValuePair<string,Func<Task<AccessResult>>>("Stay awake during a task",delegate{
                if(testing)return Task.FromResult(AccessResult.No("Not in the self-test."));
                WriteAccess("awake","1");
                return Task.FromResult(AccessResult.Ok(""));
            }));
            steps.Add(new KeyValuePair<string,Func<Task<AccessResult>>>("Start with Windows",delegate{return Task.FromResult(Ready(true));}));
            var report=await FullAccessRules.RunAll(steps);
            string text=String.Join("\n",report.Select(x=>FullAccessRules.ReportLine(x.Key,x.Value)));
            RefreshAccess();
            ShowReport(text);
            if(restart)RestartElevated(text);
        }finally{accessBusy=false;accessAll.IsEnabled=true;foldedPrompts=null;}
    }

    // Hand this session over to the administrator task: free the single instance, start the task, exit.
    void RestartElevated(string report){
        if(testing || Busy)return;
        try{
            if(report!=null){Directory.CreateDirectory(Folder);File.WriteAllText(AccessReportFile,report);}
            if(unique!=null){try{unique.ReleaseMutex();}catch(ApplicationException){}unique.Dispose();unique=null;}
            string output;
            int code=Schtasks(FullAccessRules.RunArgs(FullAccessRules.TaskName(AccountSid,false)),out output);
            if(code==0){Application.Current.Shutdown();return;}
            bool first;
            unique=new Mutex(true,InstanceName("Instance"),out first);
            if(File.Exists(AccessReportFile))File.Delete(AccessReportFile);
            ShowReport(accessReport.Text+"\nThe task scheduler did not restart Jump Master (error "+code+"). Close it and open it again to run as administrator.");
        }catch(Exception e){ShowReport(accessReport.Text+"\n"+e.Message);}
    }

    async Task Check_FullAccess(){
        if(DesktopPreview){
            if(accessAdmin!=null || accessPrompts!=null || accessMic!=null || accessAwake!=null || accessReady!=null || accessAll!=null)
                throw new Exception("Preview exposed full access settings");
        }else{
            // The page: every switch, one button that is not filled (Save is the filled one), the true state.
            if(accessAdmin==null || accessPrompts==null || accessMic==null || accessAwake==null || accessReady==null || accessAll==null)
                throw new Exception("Full access is missing a switch");
            if(Ui.Filled(accessAll))throw new Exception("Turn everything on is a filled button");
            Edit();
            string state=accessAdminNote.Text;
            CheckLog("full access: "+state);
            if(SelfElevated!=state.StartsWith("Running as administrator.",StringComparison.Ordinal))throw new Exception("Full access says "+state);
            Back();
        }
        // Turn everything on: in order, every line reported, a throw is "could not".
        var order=new List<string>();
        Func<string,AccessResult,KeyValuePair<string,Func<Task<AccessResult>>>> step=(name,r)=>
            new KeyValuePair<string,Func<Task<AccessResult>>>(name,async delegate{await Task.Yield();order.Add(name);if(r==null)throw new Exception("no "+name);return r;});
        var report=await FullAccessRules.RunAll(new[]{step("a",AccessResult.Ok("")),step("b",null),step("c",AccessResult.Ask("x"))});
        if(String.Join(",",order)!="a,b,c" || report.Count!=3 || report[1].Value.State!=AccessResult.CouldNot || report[2].Value.State!=AccessResult.NeedsYou)
            throw new Exception("Turn everything on did not run in order");
        // Stay awake: Windows takes the request and the release.
        if(!FullAccessNative.Awake(true) || !FullAccessNative.Awake(false))throw new Exception("Stay awake was refused");
        // The task definition is what schtasks reads back.
        var parsed=FullAccessRules.ParseTask(FullAccessRules.TaskXml(@"C:\Program Files\Jump Master\JumpMaster.exe","S-1-5-21-1",true));
        if(!parsed.Exists || !parsed.Enabled || parsed.Command!=@"C:\Program Files\Jump Master\JumpMaster.exe" || parsed.Arguments!="--tray")
            throw new Exception("The task definition does not read back");
    }
}

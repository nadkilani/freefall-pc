using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.ExceptionServices;
using System.Text;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using Forms = System.Windows.Forms;

// Extension points for features. A feature is pc/features/<Name>.cs: a
// `partial class Desktop` part with an Init_<Name>() method that registers
// here, plus its own classes. See pc/ARCHITECTURE.md.

// A task about to start. Veto hooks may change Task; the rest is for reading.
class RunPlan {
    public string Task, Scope, App, Identity;
    public int Mode, Vendor;
    public bool Live;   // a Live voice session (features/Live.cs): no task text
    public bool ReviewPointer; // explicit Guide card request, never a free-form task
}

// A task that ended. Outcome: "done", "stopped" or "failed".
class TaskResult {
    public string Task, Outcome, Answer;
    public int Mode;
}

// One event line from the worker. Text is "" when the line had none.
class WorkerEvent {
    public string Kind, Text;
    public Dictionary<string,object> Data;
}

partial class Desktop {
    // ---- lifecycle events (handlers run on the UI thread; an exception is shown as an Issue)
    event Action<RunPlan> TaskStarting;     // approved, the worker is about to start
    event Action<TaskResult> TaskEnded;     // the worker exited
    event Action ScopeChanged;              // the shared screen or app changed
    event Action SettingsSaved;             // Save settings succeeded; cfg is the new profile
    event Action AppClosing;                // the main window closed; the app is exiting
    event Action MarksCleared;              // screen marks were cleared: Esc, "clear drawings", a new task, Back
    event Action ConversationCleared;       // a new conversation: "Clear activity" or the companion's New task
    event Action HomeReset;                 // Back: the home screen is at its first state again, activity cleared

    void Safely(string what,Action action){
        try{action();}
        catch(Exception e){Add("Issue",what+": "+e.Message);}
    }
    void Raise(Action handlers){if(handlers!=null)Safely("A feature failed",handlers);}
    void Raise<T>(Action<T> handlers,T value){if(handlers!=null)Safely("A feature failed",delegate{handlers(value);});}

    // ---- Init_* and Check_* discovery
    readonly List<string> initErrors=new List<string>();
    static IEnumerable<MethodInfo> Discover(string prefix,Type returns){
        return typeof(Desktop).GetMethods(BindingFlags.Instance|BindingFlags.NonPublic|BindingFlags.Public)
            .Where(m=>m.Name.StartsWith(prefix,StringComparison.Ordinal) && m.GetParameters().Length==0 && m.ReturnType==returns)
            .OrderBy(m=>m.Name,StringComparer.Ordinal);
    }
    // Every Init_<Name>() in ordinal name order, once the window and settings are loaded.
    void RunInits(){
        foreach(var m in Discover("Init_",typeof(void))){
            try{m.Invoke(this,null);}
            catch(TargetInvocationException e){
                if(testing)ExceptionDispatchInfo.Capture(e.InnerException).Throw();
                initErrors.Add(m.Name.Substring(5)+": "+e.InnerException.Message);
            }
        }
    }
    // Every Task Check_<Name>() in order, awaited at the end of --check. A throw fails the check.
    async Task RunChecks(){
        // Every check runs, so one run on the Windows runner names every failure, the first one first.
        var failures=new List<string>();
        foreach(var m in Discover("Check_",typeof(Task))){
            try{await (Task)m.Invoke(this,null);}
            catch(TargetInvocationException e){failures.Add(m.Name+": "+e.InnerException);}
            catch(Exception e){failures.Add(m.Name+": "+e);}
        }
        if(failures.Count>0)throw new Exception(failures.Count+" of the self-test checks failed.\n"+String.Join("\n",failures));
    }

    // ---- settings sections
    class SettingsSection {
        public FrameworkElement View;
        public string Title,SearchLabels; public int Order;
        public bool Essential;   // shown when Settings opens; the rest wait behind More settings
        public Func<FrameworkElement> Build; public Action<Profile> Load, Save; public Func<string> Validate;
    }
    readonly List<SettingsSection> sections=new List<SettingsSection>();
    bool sectionsBuilt;
    // The sections Settings opens with, by title. Every other section keeps its default and
    // sits below More settings (features/SettingsMore.cs). A section without a title goes
    // with the titled one before it.
    static readonly string[] EssentialSettings={"Model","Live voice","Shortcut to talk","Shortcut to open the companion","Full access","Updates"};
    // Add a block to the settings page. build: its controls (once). load: profile -> controls
    // when Settings opens. save: controls -> the profile about to be saved. validate: an error
    // to show, or null. Lower order comes first; the core uses 100 to 420. Call from Init_*.
    void AddSettingsSection(string title,int order,Func<FrameworkElement> build,Action<Profile> load,Action<Profile> save,Func<string> validate){
        if(sectionsBuilt)throw new InvalidOperationException("Add settings sections from an Init_ method.");
        sections.Add(new SettingsSection{Title=title,Order=order,Build=build,Load=load,Save=save,Validate=validate});
    }
    // The sections as the page shows them: the essentials, then the rest, each in order.
    IEnumerable<SettingsSection> SettingsInPlace(){
        return sections.OrderBy(x=>!x.Essential).ThenBy(x=>x.Order);
    }
    void BuildSettings(){
        sectionsBuilt=true;
        bool essential=false;
        foreach(var s in sections.OrderBy(x=>x.Order)){
            if(!String.IsNullOrEmpty(s.Title))essential=EssentialSettings.Contains(s.Title);
            s.Essential=essential;
        }
        bool first=true;
        StackPanel previous=null;
        foreach(var s in SettingsInPlace()){
            if(!s.Essential && moreToggle==null){
                if(previous!=null && Ui.EndsWithToggle(previous))previous.Margin=Theme.SectionTail;
                Sections.Children.Add(MoreSettingsToggle());
                previous=null;
            }
            var built=Ui.Section(s.Title,first,s.Build());
            s.View=built;
            s.SearchLabels=String.Join(" ",Ui.SettingsCaptions(built));
            // Even gaps between sections: one that ends with a check box gets the rest of the gap.
            if(previous!=null && !String.IsNullOrEmpty(s.Title) && Ui.EndsWithToggle(previous))previous.Margin=Theme.SectionTail;
            Sections.Children.Add(built);
            previous=built;first=false;
        }
        ShowMoreSettings(false);
    }
    void LoadSettings(Profile p){foreach(var s in sections.OrderBy(x=>x.Order))if(s.Load!=null)s.Load(p);}
    string ValidateSettings(){
        invalidSetting=null;invalidGroup=null;
        foreach(var s in sections.OrderBy(x=>x.Order)){
            string problem=s.Validate==null?null:s.Validate();
            if(!String.IsNullOrEmpty(problem)){
                invalidGroup=s;return problem;
            }
        }
        return null;
    }
    void SaveSettings(Profile p){foreach(var s in sections.OrderBy(x=>x.Order))if(s.Save!=null)s.Save(p);}

    // ---- the request and its review
    // Add fields to the worker request. Each field must be declared by a Python
    // feature (freefall_pc hooks.request_field) or the worker refuses the task.
    readonly List<Action<RunPlan,Dictionary<string,object>>> requestHooks=new List<Action<RunPlan,Dictionary<string,object>>>();
    void AddRequestFields(Action<RunPlan,Dictionary<string,object>> fill){requestHooks.Add(fill);}
    // A paragraph for the approval dialog (return null or "" for none). Shown for model and local command tasks.
    readonly List<Func<RunPlan,string>> approvalHooks=new List<Func<RunPlan,string>>();
    void AddApprovalLine(Func<RunPlan,string> line){approvalHooks.Add(line);}
    // Runs before the review: return an error to show as an Issue (the task does not start), or null.
    // May change plan.Task.
    readonly List<Func<RunPlan,string>> runChecks=new List<Func<RunPlan,string>>();
    void AddRunCheck(Func<RunPlan,string> check){runChecks.Add(check);}

    // ---- worker events and control lines
    readonly Dictionary<string,List<Action<WorkerEvent>>> handlers=new Dictionary<string,List<Action<WorkerEvent>>>();
    // Handle an event line of this kind from the worker. Kinds nobody handles are ignored.
    void On(string kind,Action<WorkerEvent> handler){
        List<Action<WorkerEvent>> list;
        if(!handlers.TryGetValue(kind,out list))handlers[kind]=list=new List<Action<WorkerEvent>>();
        list.Add(handler);
    }
    void Dispatch(Dictionary<string,object> data){
        object kind,text;
        if(!data.TryGetValue("kind",out kind) || !(kind is string))return;
        List<Action<WorkerEvent>> list;
        if(!handlers.TryGetValue((string)kind,out list))return;
        data.TryGetValue("text",out text);
        var e=new WorkerEvent{Kind=(string)kind,Text=(text as string)??"",Data=data};
        foreach(var h in list.ToArray()){
            try{h(e);}
            catch(Exception x){failed=true;Add("Issue",x.Message);}
        }
    }
    // Write one control line {"op": op, ...fields} to the running worker. False when idle or gone.
    bool Send(string op,Dictionary<string,object> fields=null){
        var w=worker;
        if(w==null)return false;
        var msg=new Dictionary<string,object>{{"op",op}};
        if(fields!=null)foreach(var f in fields)if(f.Key!="op")msg[f.Key]=f.Value;
        try{
            var bytes=Encoding.UTF8.GetBytes(json.Serialize(msg)+"\n");
            w.StandardInput.BaseStream.Write(bytes,0,bytes.Length);w.StandardInput.BaseStream.Flush();
            return true;
        }catch(IOException){return false;}
        catch(InvalidOperationException){return false;} // also ObjectDisposedException
    }

    // ---- hosts for feature controls
    class Slot {public int Order; public Func<FrameworkElement> Build; public FrameworkElement Built;}
    readonly List<Slot> dashboardSlots=new List<Slot>(), companionSlots=new List<Slot>();
    StackPanel companionHost;
    // A block on the home screen between the fact line and the activity rows. Use Ui.Card.
    void AddDashboardCard(int order,Func<FrameworkElement> build){
        dashboardSlots.Add(new Slot{Order=order,Build=build,Built=build()});
        Fill(Dashboard,dashboardSlots);
    }
    // A block in the expanded companion card, under the reply. Built when the companion first opens.
    void AddCompanionCard(int order,Func<FrameworkElement> build){
        companionSlots.Add(new Slot{Order=order,Build=build});
        if(companionHost!=null)FillCompanion();
    }
    void FillCompanion(){
        foreach(var s in companionSlots)if(s.Built==null)s.Built=s.Build();
        Fill(companionHost,companionSlots);
    }
    static void Fill(StackPanel host,List<Slot> slots){
        host.Children.Clear();
        foreach(var s in slots.OrderBy(x=>x.Order))if(s.Built!=null)host.Children.Add(s.Built);
        host.Visibility=Show(host.Children.Count>0);
    }

    // ---- companion caption
    // The caption shows the highest priority state. The core uses these;
    // a feature state shows when its priority is higher than the core's current one.
    public const int StateIdle=0, StateAttention=100, StateBusy=200, StateListening=300;
    readonly Dictionary<string,Tuple<string,int>> states=new Dictionary<string,Tuple<string,int>>();
    // Set this source's caption ("Paused") with a priority; null text clears it.
    void SetState(string source,string text,int priority){
        if(text==null)states.Remove(source);else states[source]=Tuple.Create(text,priority);
        UpdateFloat();
    }
    void ClearState(string source){SetState(source,null,0);}
    string Captioned(string core,int priority){
        var best=states.Values.Where(s=>s.Item2>priority).OrderByDescending(s=>s.Item2).FirstOrDefault();
        return best==null?core:best.Item1;
    }

    // ---- tray menu
    readonly List<Tuple<string,Action>> trayItems=new List<Tuple<string,Action>>();
    Forms.ContextMenuStrip trayMenu;
    // An item above Exit in the tray menu. No tray in --check.
    void AddTrayItem(string text,Action click){
        trayItems.Add(Tuple.Create(text,click));
        if(trayMenu!=null)trayMenu.Items.Insert(trayMenu.Items.Count-1,new Forms.ToolStripMenuItem(text,null,delegate{click();}));
    }

    // ---- dictation
    // A feature that records and transcribes speech itself instead of Windows speech.
    // Native.cs asks it first. voiceBegin(viaKey): true when it took this dictation
    // (started, or showed why not). voiceEnd(): true when the dictation was its own and
    // is now finishing. voiceDrop(): discard its recording at once.
    Func<bool,bool> voiceBegin;
    Func<bool> voiceEnd;
    Action voiceDrop;
}

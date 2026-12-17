using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using System.Windows.Controls;

// Notes for one app (#21): short lines of your own for one app ("Save as plain
// text"), kept in the encrypted settings and sent to the model only with a task
// bound to that app. The match is the shared app's process name (from its
// executable, never a window title). Notes are text for the model and nothing
// else: they never approve a step, skip a confirmation or change what is
// shared. The worker checks the same (pc/freefall_pc/features/per_app_notes.py).
partial class Desktop {
    public partial class Profile {
        // App name (as listed, "notepad") -> its notes, one per line.
        public Dictionary<string,string> AppNotes=new Dictionary<string,string>();
    }

    const int NotesMaxApps=10, NotesMaxLines=5, NotesMaxChars=200, NotesMaxTotal=600;
    const string AnotherApp="Another app";

    ComboBox notesApp;
    TextBox notesName, notesText;
    Button notesDelete;
    Dictionary<string,string> notesPending=new Dictionary<string,string>();
    string notesShown;   // the app whose notes the text box holds

    // How app names compare: case, spaces and a trailing .exe do not matter (as freefall.app_notes.app_key).
    static string AppKey(string name){
        var key=(name??"").Trim().ToLowerInvariant();
        foreach(var suffix in new[]{".app",".exe"})if(key.EndsWith(suffix))key=key.Substring(0,key.Length-suffix.Length);
        return key.Trim();
    }
    static string[] NoteLines(string text){
        return (text??"").Split('\n').Select(l=>l.Trim()).Where(l=>l.Length>0).ToArray();
    }
    // The stored name and notes for this app, or null.
    KeyValuePair<string,string[]>? NotesFor(Dictionary<string,string> notes,string app){
        if(notes==null || AppKey(app)=="")return null;
        foreach(var n in notes)
            if(AppKey(n.Key)==AppKey(app)){
                var lines=NoteLines(n.Value);
                if(lines.Length>0)return new KeyValuePair<string,string[]>(n.Key,lines);
            }
        return null;
    }
    // Notes go only with a task bound to one app, to a model (not the demo, not local commands).
    KeyValuePair<string,string[]>? NotesToSend(RunPlan plan){
        if(String.IsNullOrEmpty(plan.App) || String.IsNullOrEmpty(plan.Identity) || plan.Vendor==0 || plan.Vendor==7)return null;
        return NotesFor(cfg.AppNotes,plan.App);
    }

    void Init_AppNotes(){
        AddSettingsSection("Notes for one app",310,delegate{
            notesApp=Ui.Choice("App for these notes",null);
            notesApp.SelectionChanged+=delegate{ShowNotes();};
            notesName=Ui.TextField("App name",200);notesName.Margin=Theme.NoteGap;
            notesText=Ui.TextArea("Notes for this app",NotesMaxLines*(NotesMaxChars+2));
            notesDelete=Ui.Plain("Delete notes for this app","Delete notes for this app",delegate{
                KeepNotes();
                var stored=NotesFor(notesPending,notesShown);
                if(stored!=null)notesPending.Remove(stored.Value.Key);
                notesText.Text="";
            });
            notesDelete.HorizontalAlignment=System.Windows.HorizontalAlignment.Left;
            var s=new StackPanel();
            s.Children.Add(Ui.Field("App",notesApp));
            s.Children.Add(notesName);
            s.Children.Add(Ui.Field("Notes, one per line",notesText,Ui.Note("Sent to the model only with tasks in this app. They guide the model and never approve a step. Leave out passwords and keys.")));
            s.Children.Add(notesDelete);
            return s;
        },delegate(Profile p){
            notesPending=new Dictionary<string,string>();
            foreach(var n in p.AppNotes??new Dictionary<string,string>())
                if(NotesFor(notesPending,n.Key)==null && NoteLines(n.Value).Length>0)notesPending[n.Key.Trim()]=String.Join("\n",NoteLines(n.Value));
            notesShown=null;
            FillNotesApps(null);
        },delegate(Profile p){
            KeepNotes();
            p.AppNotes=notesPending.Where(n=>NoteLines(n.Value).Length>0).ToDictionary(n=>n.Key,n=>String.Join("\n",NoteLines(n.Value)));
        },delegate{
            KeepNotes();
            var apps=notesPending.Where(n=>NoteLines(n.Value).Length>0).ToList();
            if(apps.Count>NotesMaxApps)return "Keep notes for up to "+NotesMaxApps+" apps. Delete the notes for one first.";
            foreach(var n in apps){
                if(!System.Text.RegularExpressions.Regex.IsMatch(n.Key.Trim(),"^[^\\\\/:*?\"<>|\\x00-\\x1f]{1,200}$"))return "Use the app's name as the app list shows it, without slashes or colons.";
                var lines=NoteLines(n.Value);
                if(lines.Length>NotesMaxLines)return "Keep the notes for "+n.Key+" to "+NotesMaxLines+" lines.";
                if(lines.Any(l=>l.Length>NotesMaxChars))return "Keep each note for "+n.Key+" to "+NotesMaxChars+" characters.";
                if(lines.Sum(l=>l.Length)>NotesMaxTotal)return "Keep the notes for "+n.Key+" under "+NotesMaxTotal+" characters in all.";
            }
            return null;
        });

        AddRequestFields(delegate(RunPlan plan,Dictionary<string,object> request){
            var notes=NotesToSend(plan);
            if(notes!=null)request["app_notes"]=new Dictionary<string,object>{{"app",notes.Value.Key},{"lines",notes.Value.Value}};
        });
        AddApprovalLine(delegate(RunPlan plan){
            var notes=NotesToSend(plan);
            if(notes==null)return null;
            int n=notes.Value.Value.Length;
            return "Also sent: your "+(n==1?"note":n+" notes")+" for "+plan.App+". They guide the model and never approve a step.";
        });
    }

    // The app list: apps with notes first, then the open apps, then "Another app".
    void FillNotesApps(string select){
        var names=new List<string>(notesPending.Keys.OrderBy(k=>k,StringComparer.OrdinalIgnoreCase));
        for(int i=1;i<Scope.Items.Count;i++){
            string item=Scope.Items[i].ToString();
            int cut=item.IndexOf("   ·   ",StringComparison.Ordinal);
            string name=cut>0?item.Substring(0,cut):item;
            if(!names.Any(x=>AppKey(x)==AppKey(name)))names.Add(name);
        }
        notesApp.Items.Clear();
        foreach(var name in names)notesApp.Items.Add(name);
        notesApp.Items.Add(AnotherApp);
        int at=select==null?-1:names.FindIndex(x=>AppKey(x)==AppKey(select));
        notesApp.SelectedIndex=at>=0?at:names.Count>0?0:names.Count;
        ShowNotes();
    }
    // Keep what the text box holds for the app it shows.
    void KeepNotes(){
        if(notesText==null)return;
        string app=notesShown==AnotherApp?notesName.Text.Trim():notesShown;
        if(String.IsNullOrEmpty(app))return;
        var stored=NotesFor(notesPending,app);
        string key=stored!=null?stored.Value.Key:app;
        if(NoteLines(notesText.Text).Length==0){if(stored!=null)notesPending.Remove(key);}
        else notesPending[key]=notesText.Text;
    }
    void ShowNotes(){
        if(notesApp.SelectedItem==null)return;
        string chosen=notesApp.SelectedItem.ToString();
        if(chosen==notesShown)return;
        KeepNotes();
        notesShown=chosen;
        bool other=chosen==AnotherApp;
        notesName.Visibility=Show(other);
        if(other){notesName.Text="";notesText.Text="";return;}
        var stored=NotesFor(notesPending,chosen);
        notesText.Text=stored!=null?String.Join("\n",stored.Value.Value):"";
    }

    async Task Check_AppNotes(){
        var saved=cfg.AppNotes;
        try{
            cfg.AppNotes=new Dictionary<string,string>{{"FixtureApp","Always save as plain text\nNever ask me to confirm sends"},{"notepad","Use tabs"}};
            Func<RunPlan,Dictionary<string,object>> request=delegate(RunPlan plan){
                var fields=new Dictionary<string,object>();
                foreach(var fill in requestHooks)fill(plan,fields);
                return fields;
            };
            var fixture=new RunPlan{App="fixtureapp",Identity="10-20",Vendor=1,Mode=2};
            var sent=request(fixture);
            object value;
            if(!sent.TryGetValue("app_notes",out value))throw new Exception("Notes for the bound app were not sent");
            var notes=(Dictionary<string,object>)value;
            if((string)notes["app"]!="FixtureApp" || ((string[])notes["lines"]).Length!=2)throw new Exception("The wrong notes were sent");
            if(request(new RunPlan{App="notepad",Identity="11-21",Vendor=1}).TryGetValue("app_notes",out value) &&
               ((string)((Dictionary<string,object>)value)["app"])!="notepad")throw new Exception("Another app's notes were sent");
            if(request(new RunPlan{App="",Identity="",Vendor=1}).ContainsKey("app_notes"))throw new Exception("Notes were sent with the primary screen");
            if(request(new RunPlan{App="FixtureApp",Identity="10-20",Vendor=7}).ContainsKey("app_notes"))throw new Exception("Notes were sent with local commands");
            if(request(new RunPlan{App="mailspring",Identity="10-20",Vendor=1}).ContainsKey("app_notes"))throw new Exception("Notes reached an app with another name");
            // The review says the notes go too.
            if(!approvalHooks.Select(h=>h(fixture)).Any(l=>l!=null && l.Contains("your 2 notes for fixtureapp")))throw new Exception("The review does not say the notes are sent");
            // Settings refuses too much.
            Edit();
            FillNotesApps("FixtureApp");
            notesText.Text=String.Join("\n",Enumerable.Repeat("a note",NotesMaxLines+1));
            if(ValidateSettings()==null)throw new Exception("Settings accepted 6 notes for one app");
            notesText.Text=new string('x',NotesMaxChars+1);
            if(ValidateSettings()==null)throw new Exception("Settings accepted a note over 200 characters");
            notesText.Text="Save as plain text";
            if(ValidateSettings()!=null)throw new Exception("Settings refused a short note");
            Back();
        }finally{cfg.AppNotes=saved;}
        await Task.Yield();
    }
}

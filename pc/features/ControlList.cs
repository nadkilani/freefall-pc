using System;
using System.Collections;
using System.Collections.Generic;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Threading;

// Labels stay in this short-lived view, outside the spoken reply and task history.
// A label drafts a request. Point runs the read-only lookup immediately.
partial class Desktop {
    readonly List<StackPanel> controlLists=new List<StackPanel>();
    readonly List<KeyValuePair<string,string>> listedControls=new List<KeyValuePair<string,string>>();
    readonly DispatcherTimer listExpiry=new DispatcherTimer{Interval=TimeSpan.FromMinutes(1)};
    string listIdentity;
    bool listingControls;

    void Init_ControlList(){
        Prompt.PreviewKeyDown+=PointByNumber;
        AddRunCheck(PointSpokenChoice);
        AddDashboardCard(535,BuildControlList);
        AddCompanionCard(535,BuildControlList);
        TaskStarting+=plan=>{
            ClearControlList();
            listingControls=plan.Vendor==7 && !plan.Live && !String.IsNullOrEmpty(plan.Identity);
            if(listingControls)listIdentity=plan.Identity;
        };
        On("control_list",e=>{
            object data;
            if(!listingControls || !e.Data.TryGetValue("items",out data))return;
            ReadControlList(data as IEnumerable);
        });
        TaskEnded+=result=>{
            listingControls=false;
            if(result.Outcome!="done" || listedControls.Count==0){ClearControlList();return;}
            DrawControlLists();
            listExpiry.Start();
            if(Floating)Expand(true);
        };
        ScopeChanged+=ClearControlList;
        HomeReset+=ClearControlList;
        SettingsSaved+=ClearControlList;
        ConversationCleared+=ClearControlList;
        listExpiry.Tick+=delegate{ClearControlList();};
    }

    FrameworkElement BuildControlList(){
        var panel=new StackPanel();
        var card=Ui.Card(panel);
        panel.Tag=card;
        controlLists.Add(panel);
        DrawControlLists();
        return card;
    }

    void ReadControlList(IEnumerable rows){
        listedControls.Clear();
        if(rows==null)return;
        foreach(var row in rows){
            var entry=row as Dictionary<string,object>;
            object name,role;
            if(entry==null || !entry.TryGetValue("name",out name) || !entry.TryGetValue("role",out role))continue;
            var label=name as string;
            if(String.IsNullOrWhiteSpace(label) || label.Length>48 || !(role is string))continue;
            listedControls.Add(new KeyValuePair<string,string>(label,(string)role));
            if(listedControls.Count==5)break;
        }
    }

    void ClearControlList(){
        listExpiry.Stop();
        listIdentity=null;
        listingControls=false;
        listedControls.Clear();
        DrawControlLists();
    }

    void DrawControlLists(){
        foreach(var panel in controlLists){
            panel.Children.Clear();
            bool visible=!listingControls && listedControls.Count>0;
            ((FrameworkElement)panel.Tag).Visibility=Show(visible);
            if(!visible)continue;
            panel.Children.Add(Ui.FactLine("Say “show me number one” or use Ctrl + number"));
            int index=0;
            foreach(var item in listedControls){
                string name=item.Key;
                var line=Ui.Facts((++index).ToString(),name,item.Value);
                var button=Ui.Plain(line,"Draft a request to show "+name,delegate{DraftControl(name);});
                button.HorizontalContentAlignment=HorizontalAlignment.Left;
                button.Content=Ui.Text(line,Theme.Small,Token.Ink);
                var row=new DockPanel();
                var point=Ui.Plain("Point","Point to "+name+" in Guide (Ctrl + "+index+")",async delegate{await PointControl(name);});
                DockPanel.SetDock(point,Dock.Right);
                row.Children.Add(point);row.Children.Add(button);
                panel.Children.Add(row);
            }
        }
    }

    string PointSpokenChoice(RunPlan plan){
        if(plan.Live || plan.Vendor!=7)return null;
        int n=Spoken.ControlNumber(plan.Task);
        if(n==0)return null;
        if(listingControls || !listExpiry.IsEnabled || listIdentity==null || listIdentity!=plan.Identity ||
            n>listedControls.Count)return "That number isn’t in the current list. Try list controls again.";
        plan.Task="Show me "+listedControls[n-1].Key;
        plan.Mode=1;
        SetMode(1);
        return null;
    }

    async void PointByNumber(object sender,KeyEventArgs e){
        if(e.Handled || e.IsRepeat || Keyboard.Modifiers!=ModifierKeys.Control ||
            listingControls || listedControls.Count==0 || (sender==draft && !expanded))return;
        int i=(int)e.Key-(int)Key.D1;
        if(i<0 || i>=listedControls.Count)return;
        e.Handled=true;
        await PointControl(listedControls[i].Key);
    }

    async Task PointControl(string label){
        if(DraftControl(label))await Run();
    }

    bool DraftControl(string label){
        int index=Scope.SelectedIndex;
        if(Busy || reviewing || live || liveStarting || paused || recording || speech!=null || speechPending ||
           workspaceOpen || replacing || cfg.Vendor!=7 || listIdentity==null || listingControls ||
           index<0 || identities[index]!=listIdentity || !listedControls.Exists(c=>c.Key==label))return false;
        if(!String.IsNullOrEmpty(Prompt.Text)){
            Add("Jump Master","Finish or clear your draft before choosing a control.");
            return false;
        }
        ClearControlList();
        SetMode(1);
        Prompt.Text="Show me "+label;
        if(Floating)Expand(true);else{Prompt.Focus();Prompt.CaretIndex=Prompt.Text.Length;}
        return true;
    }

    Task Check_ControlList(){
        ReadControlList(new object[]{new Dictionary<string,object>{{"name","Save_as"},{"role","button"}}});
        DrawControlLists();
        if(controlLists[0].Children.Count!=2 || !(controlLists[0].Children[1] is DockPanel) ||
            ((DockPanel)controlLists[0].Children[1]).Children.Count!=2)
            throw new Exception("Missing control choice");
        listIdentity="test";listExpiry.Start();
        var plan=new RunPlan{Vendor=7,Mode=3,Identity="test",Task="show me number one"};
        var priorMode=mode;
        if(PointSpokenChoice(plan)!=null || plan.Mode!=1 || plan.Task!="Show me Save_as")
            throw new Exception("Spoken choice did not point in Guide");
        SetMode(priorMode);
        ClearControlList();
        plan.Task="show me number one";
        if(PointSpokenChoice(plan)==null)throw new Exception("A stale number was accepted");
        if(controlLists[0].Children.Count!=0)throw new Exception("Control choices remained");
        return Task.FromResult(true);
    }
}

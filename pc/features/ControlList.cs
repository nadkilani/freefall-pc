using System;
using System.Collections;
using System.Collections.Generic;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Threading;

// Labels stay in this short-lived view, outside the spoken reply and task history.
// Selecting a label only prepares a Guide request. The next run resolves it afresh.
partial class Desktop {
    readonly List<StackPanel> controlLists=new List<StackPanel>();
    readonly List<KeyValuePair<string,string>> listedControls=new List<KeyValuePair<string,string>>();
    readonly DispatcherTimer listExpiry=new DispatcherTimer{Interval=TimeSpan.FromMinutes(1)};
    string listIdentity;
    bool listingControls;

    void Init_ControlList(){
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
            panel.Children.Add(Ui.FactLine("Choose a name to draft a Guide request"));
            int index=0;
            foreach(var item in listedControls){
                string name=item.Key;
                var line=Ui.Facts((++index).ToString(),name,item.Value);
                var button=Ui.Plain(line,"Show me "+name,delegate{DraftControl(name);});
                button.HorizontalContentAlignment=HorizontalAlignment.Left;
                button.Content=Ui.Text(line,Theme.Small,Token.Ink);
                panel.Children.Add(button);
            }
        }
    }

    void DraftControl(string label){
        int index=Scope.SelectedIndex;
        if(Busy || reviewing || live || cfg.Vendor!=7 || listIdentity==null ||
           index<0 || identities[index]!=listIdentity || !String.IsNullOrEmpty(Prompt.Text))return;
        ClearControlList();
        SetMode(1);
        Prompt.Text="Show me "+label;
        if(Floating)Expand(true);else{Prompt.Focus();Prompt.CaretIndex=Prompt.Text.Length;}
    }

    Task Check_ControlList(){
        ReadControlList(new object[]{new Dictionary<string,object>{{"name","Save_as"},{"role","button"}}});
        DrawControlLists();
        if(controlLists[0].Children.Count!=2 || !(controlLists[0].Children[1] is Button))
            throw new Exception("Missing control choice");
        ClearControlList();
        if(controlLists[0].Children.Count!=0)throw new Exception("Control choices remained");
        return Task.FromResult(true);
    }
}

using System;
using System.Collections.Generic;
using System.Text;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;

// Picks refer to the two immutable strings being shown. Assemble the draft
// in a single forward pass so insertions never shift the next selection.
sealed class Recovery {
    readonly string current,earlier;
    readonly HashSet<ChangeBlock> chosen=new HashSet<ChangeBlock>();
    public readonly List<ChangeBlock> Changes;
    public int Length {get;private set;}
    public int Count {get{return chosen.Count;}}
    public bool Ready {get{return Count>0 && Length<=32000;}}
    public Recovery(string now,string old){
        current=now;earlier=old;Length=now.Length;
        Changes=ChangeBlock.Between(now,old);
    }
    public bool Includes(ChangeBlock change){return chosen.Contains(change);}
    public void Toggle(ChangeBlock change){
        int delta=change.Added-change.Removed;
        if(chosen.Remove(change))Length-=delta;
        else{chosen.Add(change);Length+=delta;}
    }
    public string Draft(){
        if(!Ready)throw new InvalidOperationException();
        var text=new StringBuilder(Length);
        int pos=0;
        foreach(var change in Changes){
            if(!Includes(change))continue;
            text.Append(current,pos,change.Before-pos);
            text.Append(earlier,change.After,change.Added);
            pos=change.Before+change.Removed;
        }
        return text.Append(current,pos,current.Length-pos).ToString();
    }
}

partial class Desktop {
    sealed partial class Workspace {
        string RecoverDraft(Window parent,string label,string current,string earlier){
            var picks=new Recovery(current,earlier);
            if(picks.Changes.Count==0){
                MessageBox.Show(parent,"The text is identical. There are no lines to recover.",parent.Title);
                return null;
            }
            if(!Compare("Choose changes to recover",label,current,label,earlier,"Preview draft",parent,picks))return null;
            string draft=picks.Draft();
            return Compare("Review recovered draft",label,current,label,draft,"Use draft",parent)?draft:null;
        }
    }

    Task Check_SelectiveRecovery(){
        const string now="New owner\r\nKeep\r\nPrice 50\r\nKeep too\r\nDrop me\r\nEnd";
        const string old="Old owner\r\nKeep\r\nPrice 40\r\nKeep too\r\nEnd\r\nEarlier ending";
        var picks=new Recovery(now,old);
        if(picks.Ready || picks.Changes.Count!=3)throw new Exception("Recovery must start empty");
        var view=new Window{ShowActivated=false,ShowInTaskbar=false,Width=720,Height=440};
        try{
            var pane=new DockPanel();view.Content=pane;
            var left=new TextBox{Text=now};var right=new TextBox{Text=old};
            var accept=Ui.Primary("Preview draft","Preview draft",null);
            Workspace.AddChangeNavigation(view,pane,left,right,false,picks,accept);
            pane.Children.Add(left);pane.Children.Add(right);
            view.Show();view.UpdateLayout();
            var row=(WrapPanel)pane.Children[0];
            var toggle=(CheckBox)((WrapPanel)pane.Children[1]).Children[0];
            Action<UIElement> click=control=>control.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
            if(accept.IsEnabled)throw new Exception("Empty selection allowed");
            click(row.Children[1]);click(toggle);click(row.Children[1]);
            if(toggle.IsChecked!=false)throw new Exception("Selection leaked to next change");
            click(toggle);click(row.Children[0]);
            if(toggle.IsChecked!=true || !accept.IsEnabled || picks.Count!=2)
                throw new Exception("Recovery choices did not survive navigation");
        }finally{view.Close();}
        if(picks.Draft()!="New owner\r\nKeep\r\nPrice 40\r\nKeep too\r\nEnd\r\nEarlier ending")
            throw new Exception("Selected recovery lost a new edit");
        picks.Toggle(picks.Changes[2]);
        if(picks.Draft()!=now.Replace("50","40"))throw new Exception("Deselected lines changed");
        var oversized=new Recovery(new string('a',17000)+"\nkeep\n","keep\n"+new string('b',17000));
        oversized.Toggle(oversized.Changes[1]);
        if(oversized.Ready)throw new Exception("Recovery would truncate the draft");
        var empty=new Recovery("delete this","");
        empty.Toggle(empty.Changes[0]);
        if(empty.Draft()!="")throw new Exception("Recovery lost an empty replacement");
        return Task.FromResult(true);
    }
}

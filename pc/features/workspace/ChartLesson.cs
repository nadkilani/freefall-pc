using System;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;

sealed partial class VisitPreview {
    readonly CheckBox guide=Ui.Toggle("Show me how to do that");
    readonly TextBlock cue=Ui.Note("");
    FrameworkElement hinted;
    void AddLesson(){
        guide.ToolTip="Learn to compare, explain and undo on this chart. No recording.";
        guide.Checked+=delegate{GuideStep();cue.BringIntoView();};
        guide.Unchecked+=delegate{GuideStep();};
        Children.Add(guide);
    }
    void Hint(FrameworkElement target,string message){
        if(hinted!=null)hinted.ClearValue(AutomationProperties.HelpTextProperty);
        hinted=target;
        cue.Text=message;
        if(target==null){Children.Remove(cue);return;}
        AutomationProperties.SetHelpText(target,message);
        // Keep the hint above the field or button group. Never move
        // keyboard focus onto an approval as the lesson changes steps.
        FrameworkElement group=target;
        while(group.Parent!=this)group=(FrameworkElement)group.Parent;
        if(Children.IndexOf(cue)+1==Children.IndexOf(group) && Children.Contains(cue))return;
        Children.Remove(cue);
        Children.Insert(Children.IndexOf(group),cue);
    }
    void GuideStep(){
        if(guide.IsChecked!=true){Hint(null,"");return;}
        if(stage==Stage.Added){
            Hint(undo,"Undo caption removes the caption on this chart. Saved files stay unchanged.");
        }else if(stage==Stage.Draft){
            Hint(accept,"Check the proposed caption. Add caption keeps it on this chart. Discard preview drops it.");
        }else if(Selected<0){
            Hint(day,"Choose a row with an included count to explore.");
        }else if(data.PartOf(Selected)==0){
            Hint(explain,"Choose another row or explain the original. This group is empty.");
        }else if(stage==Stage.Source){
            Hint(compare,"Choose “"+compare.Content+"” to try a change on "+data.Name(Selected)+".");
        }else if(share.Value!=50){
            Hint(share,"Move the slider to 50% to keep half of "+data.Part+". You can use the arrow keys.");
        }else{
            Hint(explain,String.Format("At half, {0} shows {1:N0}. Explain original goes back to {2:N0} and proposes a caption.",
                data.Name(Selected),data.Scenario(Selected,50),data.Total(Selected)));
        }
    }
    public static void CheckLesson(){
        var view=new VisitPreview(VisitWeek.Sample());
        view.Interpret("Show me how to do that",false);
        if(view.hinted!=view.compare || view.stage!=Stage.Source)throw new Exception("Started without a choice");
        view.compare.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
        view.share.Value=45;
        if(view.hinted!=view.share)throw new Exception("Advanced before half");
        view.share.Value=50;
        if(view.hinted!=view.explain || !view.cue.Text.Contains(2080.ToString("N0")) ||
            !String.IsNullOrEmpty(AutomationProperties.GetHelpText(view.share)))throw new Exception("Wrong step");
        view.explain.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
        if(view.hinted!=view.accept || view.caption.Text!=view.data.Caption(5))throw new Exception("Missing caption review");
        view.accept.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
        if(view.hinted!=view.undo)throw new Exception("Missing undo hint");
        view.undo.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
        view.guide.IsChecked=false;
        if(view.stage!=Stage.Source || view.hinted!=null || view.Children.Contains(view.cue) ||
            view.data.Total(5)!=2460)throw new Exception("Lesson changed the source");
    }
}

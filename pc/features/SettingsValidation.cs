using System;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Input;

partial class Desktop {
    SettingsSection invalidGroup;
    Control invalidSetting;
    string SettingProblem(Control field,string message){
        invalidSetting=field;
        return message;
    }
    void Init_SettingsValidation(){
        Prefs.IsVisibleChanged+=delegate{if(!Prefs.IsVisible)ClearProblem();};
        Prefs.AddHandler(TextBoxBase.TextChangedEvent,new TextChangedEventHandler((s,e)=>ChangedSetting(e.OriginalSource)));
        Prefs.AddHandler(Selector.SelectionChangedEvent,new SelectionChangedEventHandler((s,e)=>ChangedSetting(e.OriginalSource)));
        Prefs.AddHandler(ToggleButton.CheckedEvent,new RoutedEventHandler((s,e)=>ChangedSetting(e.OriginalSource)));
        Prefs.AddHandler(ToggleButton.UncheckedEvent,new RoutedEventHandler((s,e)=>ChangedSetting(e.OriginalSource)));
    }
    void ChangedSetting(object source){
        var control=source as FrameworkElement;
        if(invalidGroup!=null && control!=null && invalidGroup.View.IsAncestorOf(control))ClearProblem();
    }
    void ClearProblem(){
        invalidSetting=null;invalidGroup=null;
        SettingsProblem.Text="";SettingsProblem.Visibility=Visibility.Collapsed;
    }
    bool ReadyToStore(){
        ClearProblem();
        string problem=ValidateSettings();
        if(problem==null)return true;
        var group=invalidGroup;
        var field=invalidSetting;
        ClearSettingsSearch();
        SettingsProblem.Text=problem;
        SettingsProblem.Visibility=Visibility.Visible;
        Prefs.UpdateLayout();
        JumpSettings(group,false);   // opens More settings first when the section is behind it
        if(field!=null && field.IsVisible && field.IsEnabled){
            field.Focus();
            ShowSetting(field);
        }else group.View.MoveFocus(new TraversalRequest(FocusNavigationDirection.First));
        return false;
    }
    async Task Check_SettingsValidation(){
        Edit();await Settle();
        try{
            usageMinutesBox.Text="601";
            Instructions.Text="Keep this draft";
            SettingsQuery.Text="marks";
            await Settle();
            if(usageMinutesBox.IsVisible || ReadyToStore())throw new Exception("Invalid filtered setting");
            await Settle();
            if(!SettingsProblem.IsVisible || !usageMinutesBox.IsVisible || SettingsQuery.Text!="" ||
                Instructions.Text!="Keep this draft" || !Save.IsVisible || usageMinutesBox.Text!="601")
                throw new Exception("Lost invalid setting or draft");
            double y=usageMinutesBox.TranslatePoint(new Point(),Prefs).Y;
            if(y<0 || y+usageMinutesBox.ActualHeight>Prefs.ActualHeight+1)throw new Exception("Field outside viewport");
            usageMinutesBox.Text="60";
            if(SettingsProblem.IsVisible || !ReadyToStore())throw new Exception("Corrected setting still blocked");
        }finally{ReturnHome();}
    }
}

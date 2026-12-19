using System;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;

// Settings opens with the essential sections (EssentialSettings in Extensions.cs). One quiet
// button after them shows the rest, and Settings opens with it closed again. Search, the
// section menu, a refused Save and a feature that sends the person to one of its own
// controls all reach a hidden section through RevealSection.
partial class Desktop {
    Button moreToggle;
    bool moreSettings;

    Button MoreSettingsToggle(){
        moreToggle=Ui.Plain("More settings","More settings",delegate{ShowMoreSettings(!moreSettings);});
        moreToggle.Padding=Theme.LinkPad;moreToggle.Margin=Theme.SectionGap;
        moreToggle.HorizontalAlignment=HorizontalAlignment.Left;
        return moreToggle;
    }
    // Open or close More settings. While a search is on, the search decides what shows,
    // and this state comes back when the search is cleared (FilterSettings).
    void ShowMoreSettings(bool open){
        moreSettings=open;
        if(moreToggle==null)return;
        string words=open?"Fewer settings":"More settings";
        moreToggle.Content=words;
        AutomationProperties.SetName(moreToggle,words);
        if(filteringSettings)return;
        foreach(var s in sections)if(s.View!=null)s.View.Visibility=Show(s.Essential || open);
    }
    // Make a section visible: leave a search that hides it, open More settings if it is
    // not an essential. The caller scrolls.
    void RevealSection(SettingsSection s){
        if(s.View==null || s.View.Visibility==Visibility.Visible)return;
        if(filteringSettings)ClearSettingsSearch();
        if(!s.Essential && !moreSettings)ShowMoreSettings(true);
        Prefs.UpdateLayout();
    }
    // Bring a settings control into view, first revealing the section that holds it.
    // Use this, not BringIntoView, for a control on the settings page.
    void ShowSetting(FrameworkElement control){
        var s=sections.FirstOrDefault(x=>x.View!=null && (x.View==control || x.View.IsAncestorOf(control)));
        if(s!=null)RevealSection(s);
        control.BringIntoView();
    }

    async Task Check_SettingsMore(){
        if(moreToggle==null)throw new Exception("No button for more settings");
        var titled=sections.Where(s=>!String.IsNullOrEmpty(s.Title)).ToList();
        var essentials=EssentialSettings.Where(t=>titled.Any(s=>s.Title==t)).ToList();
        Func<string> shown=()=>String.Join(", ",SettingsInPlace().Where(s=>!String.IsNullOrEmpty(s.Title) && s.View.IsVisible).Select(s=>s.Title));
        Func<int> menuItems=()=>{var menu=SectionMenu();int n=menu.Items.Count;menu.IsOpen=false;return n;};
        Action press=()=>moreToggle.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
        CheckLog("settings: "+essentials.Count+" essential sections of "+titled.Count);
        if(!DesktopPreview && (essentials.Count!=6 || titled.Count!=23))
            throw new Exception("Settings has "+essentials.Count+" essential sections of "+titled.Count+", want 6 of 23");
        // Live voice timing and the Full access switches one at a time are behind the button.
        var timing=new FrameworkElement[]{liveSilenceBox,liveHeadphonesBox};
        var switches=DesktopPreview?new FrameworkElement[0]:new FrameworkElement[]{accessAdmin,accessPrompts,accessMic,accessAwake,accessReady};
        var moved=timing.Concat(switches).ToList();
        Func<FrameworkElement,string> named=c=>c is CheckBox?Convert.ToString(((CheckBox)c).Content):AutomationProperties.GetName(c);
        Func<string> movedShowing=()=>String.Join(", ",moved.Concat(new FrameworkElement[]{liveSemanticBox}).Where(c=>c.IsVisible).Select(named));
        Edit();await Settle();
        try{
            // Settings opens with the essentials, in their order, and the button after them.
            if(shown()!=String.Join(", ",essentials))throw new Exception("Settings opened with: "+shown());
            if(!moreToggle.IsVisible || (string)moreToggle.Content!="More settings" || Ui.Filled(moreToggle))
                throw new Exception("The button for more settings is not a quiet one with the right words");
            int count=menuItems();
            if(count!=essentials.Count)throw new Exception("The section menu lists "+count+" sections with the rest hidden");
            if(movedShowing()!="")throw new Exception("Settings opened with these showing: "+movedShowing());
            if(!liveProviderBox.IsVisible || !liveKeyBox.IsVisible || !liveSpeakBox.IsVisible || (!DesktopPreview && !accessAll.IsVisible))
                throw new Exception("Settings opened without the Live service, key, spoken replies or the button that turns everything on");
            // Pressing it shows every section, in order, and its words change.
            press();await Settle();
            if(shown()!=String.Join(", ",SettingsInPlace().Where(s=>!String.IsNullOrEmpty(s.Title)).Select(s=>s.Title)))
                throw new Exception("More settings showed: "+shown());
            if((string)moreToggle.Content!="Fewer settings")throw new Exception("The open button says "+moreToggle.Content);
            if(moved.Any(c=>!c.IsVisible))throw new Exception("More settings left hidden: "+String.Join(", ",moved.Where(c=>!c.IsVisible).Select(named)));
            if(liveSemanticBox.IsVisible!=(liveProviderBox.SelectedIndex==2))throw new Exception("The OpenAI turn choice shows for another service");
            count=menuItems();
            if(count!=titled.Count)throw new Exception("The section menu lists "+count+" of "+titled.Count+" sections with the rest shown");
            press();await Settle();
            if(shown()!=String.Join(", ",essentials) || (string)moreToggle.Content!="More settings")throw new Exception("Fewer settings left: "+shown());
            // Settings opens closed again.
            press();await Settle();
            ReturnHome();Edit();await Settle();
            if(shown()!=String.Join(", ",essentials) || (string)moreToggle.Content!="More settings")
                throw new Exception("Settings opened again with the rest shown: "+shown());
            // A search finds a hidden section; clearing it hides the section again.
            var timeLimit=sections.First(s=>s.Title=="Time limit per task");
            SettingsQuery.Text="timeout";await Settle();
            if(!timeLimit.View.IsVisible || moreToggle.IsVisible)throw new Exception("Search did not show a hidden section");
            ClearSettingsSearch();await Settle();
            if(timeLimit.View.IsVisible || !moreToggle.IsVisible || (string)moreToggle.Content!="More settings")
                throw new Exception("Clearing the search left a hidden section showing");
            // A feature sending the person to its own control reaches it.
            ShowSetting(Instructions);await Settle();
            if(!Instructions.IsVisible || (string)moreToggle.Content!="Fewer settings")throw new Exception("Showing a hidden control did not reveal its section");
            ReturnHome();Edit();await Settle();
            // A refused Save in a hidden section opens More settings at the field.
            string minutes=usageMinutesBox.Text;
            usageMinutesBox.Text="601";
            if(usageMinutesBox.IsVisible || ReadyToStore())throw new Exception("An invalid hidden setting was accepted");
            await Settle();
            if(!usageMinutesBox.IsVisible || !SettingsProblem.IsVisible || (string)moreToggle.Content!="Fewer settings")
                throw new Exception("A refused save did not reveal its hidden field");
            usageMinutesBox.Text=minutes;
            ReturnHome();
            // A setting behind the button keeps its value through a save with the button closed.
            Edit();await Settle();
            bool headphones=liveHeadphonesBox.IsChecked==true;
            int pause=liveSilenceBox.SelectedIndex, otherPause=pause==0?2:0;
            liveHeadphonesBox.IsChecked=!headphones;liveSilenceBox.SelectedIndex=otherPause;
            if(liveHeadphonesBox.IsVisible || moreSettings || !ReadyToStore())throw new Exception("A hidden Live timing change could not be saved");
            var saved=json.Deserialize<Profile>(json.Serialize(cfg));
            SaveSettings(saved);
            if(saved.LiveHeadphones==headphones || saved.LiveSilence!=LiveRules.SilenceIndex(otherPause))
                throw new Exception("A save with the rest hidden lost a hidden setting");
            var before=cfg;
            try{
                cfg=saved;
                ReturnHome();Edit();await Settle();
                if(liveHeadphonesBox.IsChecked!=!headphones || liveSilenceBox.SelectedIndex!=otherPause)
                    throw new Exception("Reopened settings did not read back a hidden setting");
                press();await Settle();
                if(!liveHeadphonesBox.IsVisible || liveHeadphonesBox.IsChecked!=!headphones)throw new Exception("More settings showed another value");
            }finally{cfg=before;}
        }finally{ReturnHome();}
    }
}

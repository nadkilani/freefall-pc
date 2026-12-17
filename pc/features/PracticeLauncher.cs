using System;
using System.Diagnostics;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using Path = System.IO.Path;

// The practice window (pull request 59): JumpMasterPractice.exe (pc/Practice.cs and
// pc/Practice.xaml) is a separate sample app that only counts stars. In Local commands
// the home screen's fact line has "Open practice window": it starts the sample, shares
// it, picks Guide and puts "Show me Add star" in the task field. Nothing starts on its
// own, and a draft the person typed is never replaced. pc/practice_test.py drives the
// sample with Local commands; `JumpMaster.exe --check --practice-test` drives this
// launcher (pc/verify.ps1 -Fixture).
partial class Desktop {
    const string PracticeExe="JumpMasterPractice.exe";
    Button practiceButton;
    Process practiceWindow;
    bool openingPractice, practiceOnly;

    void Init_PracticeLauncher(){
        practiceButton=Ui.Plain("Open practice window","Try Local commands on a sample window. No task starts on its own.",
            async delegate{await OpenPractice();});
        DockPanel.SetDock(practiceButton,Dock.Right);
        Options.Children.Add(practiceButton);
        ShowPracticeButton();
        HomeReset+=ShowPracticeButton;
        SettingsSaved+=ShowPracticeButton;
        AppClosing+=delegate{
            var p=practiceWindow;practiceWindow=null;
            if(p!=null)try{if(!p.HasExited)p.CloseMainWindow();p.Dispose();}catch(InvalidOperationException){}
        };
    }
    // Only in Local commands: the sample needs no key, and no model sees it.
    void ShowPracticeButton(){
        if(practiceButton!=null)practiceButton.Visibility=Show(cfg.Vendor==7);
    }
    bool PracticeBlocked(){
        return openingPractice || Busy || live || paused || reviewing || speech!=null || cfg.Vendor!=7;
    }
    async Task OpenPractice(){
        if(PracticeBlocked())return;
        if(!String.IsNullOrWhiteSpace(Prompt.Text)){
            Add("Practice","Finish or clear the current draft before opening a practice window.");
            return;
        }
        openingPractice=true;
        int original=epoch;
        try{
            if(practiceWindow==null || practiceWindow.HasExited){
                if(practiceWindow!=null)practiceWindow.Dispose();
                practiceWindow=null;
                practiceWindow=Process.Start(new ProcessStartInfo(Path.Combine(Root,PracticeExe)){
                    UseShellExecute=false,WorkingDirectory=Root
                });
            }
            var p=practiceWindow;
            for(int i=0;i<60 && !p.HasExited && p.MainWindowHandle==IntPtr.Zero;i++){
                await Task.Delay(80);
                p.Refresh();
            }
            // Never redirect a task in progress or select an app of the same name.
            // Only the sample started here becomes the shared app.
            openingPractice=false;
            if(closing || original!=epoch || PracticeBlocked() || !Home.IsVisible || !String.IsNullOrWhiteSpace(Prompt.Text))return;
            if(p.HasExited || p.MainWindowHandle==IntPtr.Zero)throw new InvalidOperationException();
            string identity=p.Id+"-"+p.StartTime.ToFileTimeUtc();
            Apps();
            int index=identities.IndexOf(identity);
            if(index<1)throw new InvalidOperationException();
            Scope.SelectedIndex=index;
            SetMode(1);
            Prompt.Text="Show me Add star";
            Add("Practice","Start with Guide. The practice window only counts stars. Bring it into view to see the pointer.");
            Prompt.Focus();
        }catch(Exception){
            Add("Practice","Could not open the practice window. Check that "+PracticeExe+" is beside JumpMaster.exe and try again.");
        }finally{openingPractice=false;}
    }

    // ---- self-test (--check): where the button shows, and a draft is never replaced
    async Task Check_PracticeLauncher(){
        int savedVendor=cfg.Vendor;
        try{
            cfg.Vendor=0;Back();
            if(practiceButton.Visibility==Visibility.Visible)throw new Exception("The practice button shows outside Local commands");
            cfg.Vendor=7;Back();
            if(practiceButton.Visibility!=Visibility.Visible)throw new Exception("The practice button is missing in Local commands");
            Prompt.Text="Keep my draft";
            await OpenPractice();
            if(practiceWindow!=null || Prompt.Text!="Keep my draft")throw new Exception("Opening practice replaced a draft");
            Prompt.Clear();
        }finally{cfg.Vendor=savedVendor;Back();}
    }

    // ---- JumpMaster.exe --check --practice-test (pc/verify.ps1 -Fixture): starts the real
    // sample beside the app, and a second copy of it that must never be chosen.
    async Task CheckPractice(){
        cfg.Vendor=0;Back();
        if(practiceButton.Visibility==Visibility.Visible)throw new Exception("Practice must start in Local commands only.");
        cfg.Vendor=7;Back();
        practiceOnly=true;
        try{
            Prompt.Text="Keep my draft";
            await OpenPractice();
            if(practiceWindow!=null || Prompt.Text!="Keep my draft")throw new Exception("Draft was replaced.");
            Prompt.Clear();
            using(var other=Process.Start(Path.Combine(Root,PracticeExe))){
                try{
                    if(!other.WaitForInputIdle(5000))throw new Exception("Second sample did not open.");
                    await OpenPractice();
                    if(practiceWindow==null || Scope.SelectedIndex<1 || mode!=1 || Prompt.Text!="Show me Add star" ||
                       !identities[Scope.SelectedIndex].StartsWith(practiceWindow.Id+"-") || Busy)
                        throw new Exception("Wrong practice target, task or mode.");
                    Snapshot("practice-launcher");
                    Prompt.Clear();
                    var first=practiceWindow;
                    await OpenPractice();
                    if(first!=practiceWindow)throw new Exception("Duplicate practice process.");
                }finally{
                    other.CloseMainWindow();
                    if(practiceWindow!=null && !practiceWindow.HasExited)practiceWindow.CloseMainWindow();
                }
            }
        }finally{practiceOnly=false;}
    }
}

using System;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Windows;
using System.Windows.Controls;
using Forms = System.Windows.Forms;

// The settings page: a list of sections (AddSettingsSection in Extensions.cs).
// The core settings register here exactly as a feature would.
partial class Desktop {
    ComboBox Vendor, Shortcut;
    TextBox Model, Instructions;
    PasswordBox Secret;
    TextBlock Privacy;
    FrameworkElement modelField,keyField;
    CheckBox Speak, Marks, Startup;

    void CoreSettings(){
        AddSettingsSection("Model",100,delegate{
            Vendor=Ui.Choice("Model service",Names);
            Vendor.SelectionChanged+=delegate{SelectVendor();};
            Model=Ui.TextField("Model name",160);
            Secret=Ui.SecretField("Key",1024);
            Privacy=Ui.Note("");
            modelField=Ui.Field("Model name",Model);
            keyField=Ui.Field("Key",Secret);
            return Ui.Rows(Ui.Field("Model service",Vendor),modelField,keyField,Privacy);
        },delegate(Profile p){
            Vendor.SelectedIndex=p.Vendor; SelectVendor();
        },delegate(Profile p){
            int v=Vendor.SelectedIndex;
            p.Vendor=v; p.Models[v]=Model.Text.Trim(); p.Keys[v]=Secret.Password.Trim();
        },delegate{
            return Vendor.SelectedIndex!=0 && String.IsNullOrWhiteSpace(Model.Text)?"Enter the model name.":null;
        });
        if(!DesktopPreview)AddSettingsSection("Shortcut to talk",200,delegate{
            return Shortcut=Ui.Choice("Shortcut to talk",new[]{"Ctrl + Alt + Space","Ctrl + Alt + V","Ctrl + Alt + F","Microphone button only"});
        },delegate(Profile p){Shortcut.SelectedIndex=p.Shortcut;},delegate(Profile p){p.Shortcut=Shortcut.SelectedIndex;},null);
        AddSettingsSection("Custom instructions",300,delegate{
            Instructions=Ui.TextArea("Custom instructions",500);
            var s=new StackPanel();s.Children.Add(Instructions);
            s.Children.Add(Ui.Note("Sent to the model with every task. Leave out passwords and keys."));
            return s;
        },delegate(Profile p){Instructions.Text=p.Instructions;},delegate(Profile p){p.Instructions=Instructions.Text.Trim();},null);
        AddSettingsSection(null,400,delegate{return Speak=Ui.Toggle("Read replies aloud with Windows speech");},
            delegate(Profile p){Speak.IsChecked=p.Speak;},delegate(Profile p){p.Speak=Speak.IsChecked==true;},null);
        AddSettingsSection(null,410,delegate{return Marks=Ui.Toggle("Show where Jump Master points, on the primary screen");},
            delegate(Profile p){Marks.IsChecked=p.Marks;},delegate(Profile p){p.Marks=Marks.IsChecked==true;},null);
        // Not part of the profile: a Startup folder shortcut, written after the settings (Store).
        if(!DesktopPreview)AddSettingsSection(null,420,delegate{return Startup=Ui.Toggle("Start in the system tray when I sign in");},
            delegate(Profile p){Startup.IsChecked=!testing && File.Exists(LoginLink);},null,null);
    }
    // Write the profile as it is now: the remembered mode and scope, and what was already
    // shown about sharing. Not in the self-test, which never touches settings.dat.
    bool SaveProfile(){
        if(testing)return true;
        string temp=FileName+"."+Guid.NewGuid().ToString("N");
        string backup=temp+".previous";
        try{
            Directory.CreateDirectory(Folder);
            File.WriteAllBytes(temp,ProtectedData.Protect(Encoding.UTF8.GetBytes(json.Serialize(cfg)),null,DataProtectionScope.CurrentUser));
            if(File.Exists(FileName)){
                File.Replace(temp,FileName,backup);
                try{File.Delete(backup);}catch(IOException){}catch(UnauthorizedAccessException){}
            }else File.Move(temp,FileName);
            return true;
        }catch(Exception e){
            try{if(!File.Exists(FileName) && File.Exists(backup))File.Move(backup,FileName);}catch(Exception){}
            Add("Issue","Could not save settings. "+e.Message);return false;
        }
        finally{try{if(File.Exists(temp))File.Delete(temp);}catch(Exception){}}
    }
    void Edit(){
        if(Busy || paused)return;
        EndVoice(); Silence();
        Home.Visibility=Visibility.Collapsed; Prefs.Visibility=Visibility.Visible;
        LoadSettings(cfg);
        StopSettingsMotion();
        Prefs.ScrollToTop();
        RefreshSection();
        Provider.IsEnabled=false;
    }
    void SelectVendor(){
        int v=Vendor.SelectedIndex; if(v<0)return;
        Model.Text=cfg.Models[v]; Secret.Password=cfg.Keys[v]??"";
        Model.IsEnabled=v!=0 && v!=7; Secret.IsEnabled=TakesKey(v);
        modelField.Visibility=Show(Model.IsEnabled);keyField.Visibility=Show(Secret.IsEnabled);
        Privacy.Text=VendorNote(v);
    }
    void Store(){
        try{
            string problem=ValidateSettings();
            if(problem!=null)throw new Exception(problem);
            var next=json.Deserialize<Profile>(json.Serialize(cfg));
            SaveSettings(next);
            Directory.CreateDirectory(Folder);
            File.WriteAllBytes(FileName,ProtectedData.Protect(Encoding.UTF8.GetBytes(json.Serialize(next)),null,DataProtectionScope.CurrentUser));
            if(!DesktopPreview)SaveStartup();
            cfg=next; ReturnHome(); RegisterTalk();
            Raise(SettingsSaved);
        }catch(Exception e){ MessageBox.Show(win,e.Message,"Settings"); }
    }
    void SaveStartup(){
        if(Startup.IsChecked==true){
            dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
            dynamic link=shell.CreateShortcut(LoginLink);
            link.TargetPath=Forms.Application.ExecutablePath;
            link.Arguments="--tray";link.WorkingDirectory=Root;link.Save();
        }else if(File.Exists(LoginLink))File.Delete(LoginLink);
    }
}

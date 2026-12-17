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
    CheckBox Speak, Marks, Startup;

    void CoreSettings(){
        AddSettingsSection("AI provider",100,delegate{
            Vendor=Ui.Choice("AI provider",Names);
            Vendor.SelectionChanged+=delegate{SelectVendor();};
            Model=Ui.TextField("Vision model ID",160);
            Secret=Ui.SecretField("API key",1024);
            Privacy=Ui.Note("");Privacy.MinHeight=Theme.NoteMinHeight;Privacy.Margin=Theme.NoteLast;
            return Ui.Section(null,false,Vendor,Ui.FieldLabel("Vision model ID"),Model,Ui.FieldLabel("API key"),Secret,Privacy);
        },delegate(Profile p){
            Vendor.SelectedIndex=p.Vendor; SelectVendor();
        },delegate(Profile p){
            int v=Vendor.SelectedIndex;
            p.Vendor=v; p.Models[v]=Model.Text.Trim(); p.Keys[v]=Secret.Password.Trim();
        },delegate{
            return Vendor.SelectedIndex!=0 && String.IsNullOrWhiteSpace(Model.Text)?"Enter a vision model ID.":null;
        });
        AddSettingsSection("Hold to dictate",200,delegate{
            return Shortcut=Ui.Choice("Hold to dictate",new[]{"Ctrl + Alt + Space","Ctrl + Alt + V","Ctrl + Alt + F","Button only"});
        },delegate(Profile p){Shortcut.SelectedIndex=p.Shortcut;},delegate(Profile p){p.Shortcut=Shortcut.SelectedIndex;},null);
        AddSettingsSection("Custom instructions",300,delegate{
            Instructions=Ui.TextArea("Custom instructions",500);
            Instructions.ToolTip="Optional preferences included with model requests. Leave out secrets.";
            return Instructions;
        },delegate(Profile p){Instructions.Text=p.Instructions;},delegate(Profile p){p.Instructions=Instructions.Text.Trim();},null);
        AddSettingsSection(null,400,delegate{return Speak=Ui.Toggle("Read replies aloud with Windows speech");},
            delegate(Profile p){Speak.IsChecked=p.Speak;},delegate(Profile p){p.Speak=Speak.IsChecked==true;},null);
        AddSettingsSection(null,410,delegate{return Marks=Ui.Toggle("Show pointer labels and arrows on the primary display");},
            delegate(Profile p){Marks.IsChecked=p.Marks;},delegate(Profile p){p.Marks=Marks.IsChecked==true;},null);
        // Not part of the profile: a Startup folder shortcut, written after the settings (Store).
        AddSettingsSection(null,420,delegate{return Startup=Ui.Toggle("Start in the system tray when I sign in");},
            delegate(Profile p){Startup.IsChecked=!testing && File.Exists(LoginLink);},null,null);
    }
    void Edit(){
        if(Busy)return;
        EndVoice(); Silence();
        Home.Visibility=Visibility.Collapsed; Prefs.Visibility=Visibility.Visible;
        LoadSettings(cfg);
        OpenBar.IsEnabled=Provider.IsEnabled=false;
    }
    void SelectVendor(){
        int v=Vendor.SelectedIndex; if(v<0)return;
        Model.Text=cfg.Models[v]; Secret.Password=cfg.Keys[v]??"";
        Model.IsEnabled=v!=0 && v!=7; Secret.IsEnabled=v>0 && v<5;
        Privacy.Text=v==0?"Demo runs a fixed example on a simulated screen. It needs no key or network.":
          v>=5?"Start your local vision model at 127.0.0.1 on port "+(v==5?"11434":"1234")+". Enter its exact model ID above.":
          "Your provider receives the request and selected screen content. API use may cost money. Windows encrypts the saved key for your account.";
    }
    void Store(){
        try{
            string problem=ValidateSettings();
            if(problem!=null)throw new Exception(problem);
            var next=json.Deserialize<Profile>(json.Serialize(cfg));
            SaveSettings(next);
            Directory.CreateDirectory(Folder);
            File.WriteAllBytes(FileName,ProtectedData.Protect(Encoding.UTF8.GetBytes(json.Serialize(next)),null,DataProtectionScope.CurrentUser));
            if(Startup.IsChecked==true){
                dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
                dynamic link=shell.CreateShortcut(LoginLink);
                link.TargetPath=Forms.Application.ExecutablePath;
                link.Arguments="--tray";link.WorkingDirectory=Root;link.Save();
            }else if(File.Exists(LoginLink))File.Delete(LoginLink);
            cfg=next; Back(); RegisterTalk();
            Raise(SettingsSaved);
        }catch(Exception e){ MessageBox.Show(win,e.Message,"Settings"); }
    }
}

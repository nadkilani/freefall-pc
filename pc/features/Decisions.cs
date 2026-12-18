using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;

// #20: who checks each step (the offline check, or a fast model), the model's
// speed, and an optional pointer server. Python side:
// pc/freefall_pc/features/decisions.py. Model speed is not action pacing: it
// changes how long the model thinks, never how fast Jump Master clicks or types.
partial class Desktop {
    public partial class Profile {
        // "local", "decisions" (OpenAI Decisions) or a service id from Vendors.
        public string Checker="local";
        public string CheckerModel="";
        public int ModelSpeed;            // 0 default, 1 fast
        public string PointerServer="";
    }
    static readonly string[] SpeedNames={"Default","Fast"};
    const string DecisionsModel="gpt-6-luna";

    ComboBox speedChoice, checkerChoice;
    TextBox checkerModel, pointerServer;
    FrameworkElement checkerModelRow;
    readonly List<string> checkerIds=new List<string>();

    static int VendorIndex(string id){return Array.IndexOf(Vendors,id);}
    // The services that can check steps: the offline check, OpenAI Decisions, a service
    // with a saved key (its key is reused), and a model on this PC.
    void FillCheckers(Profile p){
        checkerIds.Clear();checkerChoice.Items.Clear();
        checkerIds.Add("local");checkerChoice.Items.Add("Offline check on this PC");
        checkerIds.Add("decisions");checkerChoice.Items.Add("OpenAI Decisions ("+DecisionsModel+")");
        foreach(var v in new[]{1,2,3,4,8,9})
            if(!String.IsNullOrWhiteSpace(p.Keys[v]) || v==Vendor.SelectedIndex){checkerIds.Add(Vendors[v]);checkerChoice.Items.Add(Names[v]);}
        checkerIds.Add("ollama");checkerChoice.Items.Add("Ollama on this PC");
        checkerIds.Add("lmstudio");checkerChoice.Items.Add("LM Studio on this PC");
        int i=checkerIds.IndexOf(p.Checker??"local");
        checkerChoice.SelectedIndex=i<0?0:i;
    }
    string CheckerId{get{int i=checkerChoice.SelectedIndex;return i<0 || i>=checkerIds.Count?"local":checkerIds[i];}}
    void ShowCheckerModel(){if(checkerModelRow!=null)checkerModelRow.Visibility=Show(CheckerId!="local" && CheckerId!="decisions");}

    // The decider spec for the worker, or null for the offline check.
    string CheckerSpec(Profile p){
        if(p.Checker=="decisions")return "openai:"+DecisionsModel;
        if(String.IsNullOrEmpty(p.Checker) || p.Checker=="local" || VendorIndex(p.Checker)<0 || String.IsNullOrWhiteSpace(p.CheckerModel))return null;
        return "structured:"+p.Checker+":"+p.CheckerModel.Trim();
    }
    string CheckerVendor(Profile p){return p.Checker=="decisions"?"openai":p.Checker;}
    static bool ModelTask(RunPlan plan){return plan.Vendor!=0 && plan.Vendor!=7;}

    void Init_Decisions(){
        AddSettingsSection("Speed and step checks",130,delegate{
            speedChoice=Ui.Choice("Model speed",SpeedNames);
            checkerChoice=Ui.Choice("Step checks by",null);
            checkerChoice.SelectionChanged+=delegate{ShowCheckerModel();};
            checkerModel=Ui.TextField("Model for step checks",160);
            checkerModelRow=Ui.Field("Model for step checks",checkerModel);
            pointerServer=Ui.TextField("Pointer server",300);
            return Ui.Rows(
                Ui.Field("Model speed",speedChoice,Ui.Note("Fast asks Claude models to think less. Other models run at their default.")),
                Ui.Field("Step checks by",checkerChoice,Ui.Note("A model checks each step and whether the task is done. It can make Jump Master ask you more often, never less.")),
                checkerModelRow,
                Ui.Field("Pointer server",pointerServer,Ui.Note("Optional. Used only when you share one app, for controls without names.")));
        },delegate(Profile p){
            speedChoice.SelectedIndex=p.ModelSpeed==1?1:0;
            FillCheckers(p);
            checkerModel.Text=p.CheckerModel??"";
            pointerServer.Text=p.PointerServer??"";
            ShowCheckerModel();
        },delegate(Profile p){
            p.ModelSpeed=speedChoice.SelectedIndex==1?1:0;
            p.Checker=CheckerId;
            p.CheckerModel=checkerModel.Text.Trim();
            p.PointerServer=pointerServer.Text.Trim();
        },delegate{
            if(CheckerId!="local" && CheckerId!="decisions" && String.IsNullOrWhiteSpace(checkerModel.Text))return SettingProblem(checkerModel,"Enter the model for step checks.");
            string url=pointerServer.Text.Trim();
            if(url=="")return null;
            Uri u;
            if(!Uri.TryCreate(url,UriKind.Absolute,out u) || (u.Scheme!="wss" && u.Scheme!="ws") || u.UserInfo!="" || u.Query!="")
                return SettingProblem(pointerServer,"Enter the pointer server as wss://host/ws, or ws://127.0.0.1:port/ws on this PC.");
            if(u.Scheme=="ws" && !u.IsLoopback)return SettingProblem(pointerServer,"Use wss:// for a pointer server on another computer.");
            return null;
        });
        AddRunCheck(delegate(RunPlan plan){
            if(!ModelTask(plan) || CheckerSpec(cfg)==null)return null;
            int v=VendorIndex(CheckerVendor(cfg));
            if(NeedsKey(v) && v!=plan.Vendor && String.IsNullOrWhiteSpace(cfg.Keys[v]))
                return "Add a key for "+Names[v]+" in Settings, or choose the offline check for steps.";
            return null;
        });
        AddRequestFields(delegate(RunPlan plan,Dictionary<string,object> request){
            if(!ModelTask(plan))return;
            if(cfg.ModelSpeed==1)request["model_speed"]="fast";
            string spec=CheckerSpec(cfg);
            if(spec!=null){
                request["decider"]=spec;
                int v=VendorIndex(CheckerVendor(cfg));
                // Another service's saved key, for the brain only; the task's own key is reused.
                if(NeedsKey(v) && v!=plan.Vendor)request["decider_key"]=cfg.Keys[v];
            }
            if(!String.IsNullOrEmpty(cfg.PointerServer) && !String.IsNullOrEmpty(plan.App))request["pointer_url"]=cfg.PointerServer;
        });
        // Every other host that receives the task or images is named before the task starts.
        AddApprovalLine(delegate(RunPlan plan){
            if(!ModelTask(plan))return null;
            var lines=new List<string>();
            string spec=CheckerSpec(cfg);
            if(spec!=null){
                int v=VendorIndex(CheckerVendor(cfg));
                if(v==VendorOllama || v==VendorLmStudio)lines.Add("A model on this PC checks each step.");
                else lines.Add((cfg.Checker=="decisions"?"OpenAI Decisions":Names[v])+" ("+VendorHosts[v]+") also receives your task and screenshots, to check each step.");
            }
            if(!String.IsNullOrEmpty(cfg.PointerServer) && !String.IsNullOrEmpty(plan.App)){
                Uri u;
                if(Uri.TryCreate(cfg.PointerServer,UriKind.Absolute,out u))
                    lines.Add("The pointer server at "+(u.IsDefaultPort?u.Host:u.Host+":"+u.Port)+" receives images of "+plan.App+" only.");
            }
            return lines.Count==0?null:String.Join(" ",lines);
        });
    }

    async Task Check_Decisions(){
        Edit();
        FillCheckers(cfg);
        if(checkerIds[0]!="local" || checkerChoice.SelectedIndex!=0)throw new Exception("Step checks do not start with the offline check");
        if(checkerModelRow.Visibility==Visibility.Visible)throw new Exception("Model field shown for the offline check");
        checkerChoice.SelectedIndex=checkerIds.IndexOf("ollama");
        checkerModel.Text="";
        if(ValidateSettings()==null)throw new Exception("A step checker with no model was accepted");
        checkerModel.Text="qwen3-vl:8b";
        pointerServer.Text="ws://192.168.1.4:8770/ws";
        if(ValidateSettings()==null)throw new Exception("Cleartext pointer server accepted");
        pointerServer.Text="wss://pointer.example.com/ws";
        string problem=ValidateSettings();
        if(problem!=null && problem.Contains("pointer"))throw new Exception("wss pointer server refused");
        // The request names the checker and never sends a key for a local one.
        var p=new Profile{Checker="ollama",CheckerModel="qwen3-vl:8b",ModelSpeed=1};
        if(CheckerSpec(p)!="structured:ollama:qwen3-vl:8b")throw new Exception("Checker spec wrong");
        if(CheckerSpec(new Profile())!=null)throw new Exception("Offline check sends a decider");
        if(CheckerSpec(new Profile{Checker="decisions"})!="openai:"+DecisionsModel)throw new Exception("Decisions spec wrong");
        pointerServer.Text="";checkerChoice.SelectedIndex=0;
        Back();
        await Task.Yield();
    }
}

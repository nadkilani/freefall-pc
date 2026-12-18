using System;
using System.Diagnostics;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using Microsoft.Win32;

partial class Desktop {
    sealed class DocumentTarget {
        public string Identity,Title,Process;
        public IntPtr Handle;
        public bool Matches(DocumentTarget other){
            return other!=null && Identity==other.Identity && Title==other.Title && Handle==other.Handle;
        }
    }
    sealed class SelectedPassage {
        public string Text;
        public int[] Document;
        public bool Matches(SelectedPassage other){
            return other!=null && Document.SequenceEqual(other.Document) && Text==other.Text;
        }
    }
    static DocumentTarget DocumentWindow(string identity){
        try{
            using(var p=Process.GetProcessById(Int32.Parse(identity.Split('-')[0]))){
                string name=p.ProcessName.ToLowerInvariant();
                if((name!="notepad" && name!="winword" && name!="wordpad") || !GuideAlive(identity))return null;
                var windows=Overlay.WindowsOf(p.Id);
                if(windows.Count!=1 || windows[0].Item1!=p.MainWindowHandle || String.IsNullOrWhiteSpace(p.MainWindowTitle))return null;
                return new DocumentTarget{Identity=identity,Handle=p.MainWindowHandle,Title=p.MainWindowTitle,Process=name};
            }
        }catch(Exception){return null;}
    }
    bool DocumentCurrent(RunPlan plan,DocumentTarget target,CancellationToken token){
        int index=Scope.SelectedIndex;
        return !token.IsCancellationRequested && !closing && !sessionLocked && !live && cfg.Vendor==7 &&
            mode==plan.Mode && index>=0 && index<identities.Count && identities[index]==plan.Identity &&
            !IsHidden(target.Process) && target.Matches(DocumentWindow(plan.Identity));
    }
    // TextPattern only. Never select all, send keystrokes, or read the clipboard.
    static int passageReading;
    static async Task<SelectedPassage> ReadPassage(DocumentTarget target,CancellationToken token){
        if(Interlocked.CompareExchange(ref passageReading,1,0)!=0)return null;
        using(var limit=CancellationTokenSource.CreateLinkedTokenSource(token)){
            var stop=limit.Token;
            var task=Task.Run(delegate{
                try{
                    if(stop.IsCancellationRequested || !target.Matches(DocumentWindow(target.Identity)))return null;
                    int pid=Overlay.ProcessOf(target.Handle);
                    var root=AutomationElement.FromHandle(target.Handle);
                    var visible=new AndCondition(
                        new PropertyCondition(AutomationElement.ProcessIdProperty,pid),
                        new PropertyCondition(AutomationElement.IsPasswordProperty,false),
                        new PropertyCondition(AutomationElement.IsOffscreenProperty,false),
                        new PropertyCondition(AutomationElement.IsEnabledProperty,true));
                    var docs=root.FindAll(TreeScope.Descendants,new AndCondition(visible,
                        new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.Document)));
                    if(docs.Count==0 && target.Process=="notepad")
                        docs=root.FindAll(TreeScope.Descendants,new AndCondition(visible,
                            new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.Edit),
                            new PropertyCondition(AutomationElement.ClassNameProperty,"Edit")));
                    if(docs.Count!=1 || stop.IsCancellationRequested)return null;
                    object provider;
                    var doc=docs[0];
                    if(!doc.TryGetCurrentPattern(TextPattern.Pattern,out provider))return null;
                    var ranges=((TextPattern)provider).GetSelection();
                    if(ranges.Length!=1 || stop.IsCancellationRequested || !target.Matches(DocumentWindow(target.Identity)))return null;
                    string text=ranges[0].GetText(PlainWriting.Limit+1);
                    if(String.IsNullOrWhiteSpace(text) || text.Length>PlainWriting.Limit || stop.IsCancellationRequested)return null;
                    return new SelectedPassage{Text=text,Document=doc.GetRuntimeId()};
                }catch(Exception){return null;}
                finally{Interlocked.Exchange(ref passageReading,0);}
            });
            if(await Task.WhenAny(task,Task.Delay(6500,stop))!=task){limit.Cancel();return null;}
            return await task;
        }
    }
    async Task QuestionDocument(RunPlan plan){
        var target=DocumentWindow(plan.Identity);
        if(plan.Mode<1 || target==null || IsHidden(target.Process)){
            Add("Issue","Select a passage in one visible document window and choose Guide with Local commands.");return;
        }
        reviewing=true;
        var session=previewCancel=new CancellationTokenSource();
        var token=session.Token;
        try{
            ShowHome();UpdateFloat();
            if(!ApproveTask("Read selected text?",target.Title,
                "Read up to 8,000 selected characters on this PC. Check the selection again before saving a new copy. The document stays unchanged.","Read selection"))return;
            if(!DocumentCurrent(plan,target,token) || Prompt.Text.Trim()!=plan.Task)return;
            Status.Text="Checking the selected passage";
            var selected=await ReadPassage(target,token);
            if(!DocumentCurrent(plan,target,token) || Prompt.Text.Trim()!=plan.Task)return;
            if(selected==null){Add("Issue","Select one passage of up to 8,000 characters. If the app does not expose a selection, paste it into a draft.");return;}
            Prompt.Clear();
            bool writing=PlainWriting.Accepts(plan.Task);
            var page=previewWindow=PreviewPage(Floating?bubble:win,"Ask selection",!writing);
            BesideSource(page,target.Handle.ToInt32());
            if(writing){
                var view=new WritingView(new PlainWriting(selected.Text),target.Title+"\nOnly the selected passage goes into the new unencrypted text file.","Save a copy",
                    result=>SaveWording(page,plan,target,selected,result,token));
                page.Content=new ScrollViewer{Content=view,VerticalScrollBarVisibility=ScrollBarVisibility.Auto};
            }else{
                var data=new CountTable(selected.Text.Replace("\r\n","\n").Replace('\r','\n'));
                var chart=QuestionChart(page,data,target.Title+"\nSelected text only. The document stays unchanged.",
                    plan.Task,data.InitialRow(plan.Task,-1));
                chart.AddCopy(page,async stop=>{
                    if(!DocumentCurrent(plan,target,token))return false;
                    using(var linked=CancellationTokenSource.CreateLinkedTokenSource(stop.Token,token)){
                        var latest=await ReadPassage(target,linked.Token);
                        return !linked.IsCancellationRequested && DocumentCurrent(plan,target,token) && selected.Matches(latest);
                    }
                });
            }
            page.Closed+=delegate{session.Cancel();};
            Status.Text=writing?"Review wording":"Review chart";
            page.ShowDialog();
        }catch(FormatException problem){
            if(!closing && !token.IsCancellationRequested)Add("Issue",problem.Message);
        }catch(Exception){
            if(!closing && !token.IsCancellationRequested)Add("Issue","Could not check this passage. Try a plain text selection.");
        }finally{
            reviewing=false;previewWindow=null;previewCancel=null;
            if(!closing){ShowHome();Status.Text="Local commands";UpdateFloat();}
        }
    }
    async void SaveWording(Window page,RunPlan plan,DocumentTarget target,SelectedPassage selected,string result,CancellationToken token){
        try{
            var save=new SaveFileDialog{Title="Choose a new text file",Filter="Text file|*.txt",DefaultExt=".txt",
                AddExtension=true,FileName="Selection.txt",OverwritePrompt=false};
            if(save.ShowDialog(page)!=true || !page.IsVisible || !DocumentCurrent(plan,target,token))return;
            ((FrameworkElement)page.Content).IsEnabled=false;
            var latest=await ReadPassage(target,token);
            if(!page.IsVisible || token.IsCancellationRequested)return;
            if(!DocumentCurrent(plan,target,token) || !selected.Matches(latest)){
                MessageBox.Show(page,"Could not confirm the same selection. Nothing was saved.");return;
            }
            LocalText.SaveCopy(save.FileName,result);
            MessageBox.Show(page,"Saved and verified the new file. The source document is unchanged.");
        }catch(Exception){
            if(page.IsVisible)MessageBox.Show(page,"Could not verify the copy. Check the destination for a partial file.");
        }finally{
            if(page.IsVisible)((FrameworkElement)page.Content).IsEnabled=true;
        }
    }
}

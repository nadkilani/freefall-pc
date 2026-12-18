using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Threading;

// Offline speech (#22): dictation turned into text on this PC by one pinned open
// model (Parakeet v3, English), as an opt-in next to Windows speech, which stays the
// default and needs no download.
//
// The microphone is recorded here (winmm, 16 kHz mono) and handed to a helper process,
// runtime\python.exe -I -B -m freefall_pc.features.offline_speech, which owns the model
// files: it downloads them only when the person presses the download button, checks
// each file against the SHA-256 pinned in freefall/audio/local_speech.py before every
// load, deletes a file that does not match, and transcribes with no connection.
partial class Desktop {
    public partial class Profile { public bool OfflineSpeech; }   // false: Windows speech, no download

    const int SpeechRate=16000;
    const string SpeechModelName="Parakeet v3";
    Process speechHelper;
    WaveRecorder recorder;
    readonly DispatcherTimer recordTick=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(50)};
    bool speechPending, speechDownloading;
    long speechDone;
    string speechProblem="", speechNotice="";
    Dictionary<string,object> speechStatus;   // the helper's last speech.status
    ComboBox speechChoice;
    TextBlock speechFacts, speechNote;
    Button speechDownload, speechRemove;
    StackPanel speechModel;

    string SpeechModels(){
        return testing?Path.Combine(Directory.GetCurrentDirectory(),"speech-models"):Path.Combine(Folder,"models");
    }

    void Init_OfflineSpeech(){
        voiceBegin=OfflineBegin; voiceEnd=OfflineEnd; voiceDrop=OfflineDrop;
        recordTick.Tick+=delegate{if(recorder!=null)audioLevel=recorder.Collect();};
        AddSettingsSection("Speech to text",210,delegate{
            speechChoice=Ui.Choice("Speech model",new[]{"Windows speech, no download",SpeechModelName+", offline model"});
            speechChoice.SelectionChanged+=delegate{ShowSpeech();};
            speechFacts=Ui.FactLine();
            speechDownload=Ui.Secondary("Download","Download the offline speech model",DownloadOrCancel);
            speechDownload.Margin=Theme.After;
            speechRemove=Ui.Plain("Delete model","Delete the offline speech model from this PC",RemoveSpeechModel);
            var actions=new StackPanel{Orientation=Orientation.Horizontal,Margin=Theme.NoteGap};
            actions.Children.Add(speechDownload);actions.Children.Add(speechRemove);
            speechNote=Ui.Note("");
            speechModel=new StackPanel();
            speechModel.Children.Add(speechFacts);speechModel.Children.Add(actions);speechModel.Children.Add(speechNote);
            return Ui.Rows(Ui.Field("Speech model",speechChoice),speechModel);
        },delegate(Profile p){
            speechChoice.SelectedIndex=p.OfflineSpeech?1:0;
            speechNotice="";
            if(!speechDownloading)AskSpeech("{\"op\":\"status\"}");
            ShowSpeech();
        },delegate(Profile p){p.OfflineSpeech=speechChoice.SelectedIndex==1;},
        delegate{
            if(speechChoice.SelectedIndex!=1)return null;
            if(speechDownloading)return "Wait for the speech model to finish downloading, or choose Windows speech.";
            string state=SpeechState();
            if(state=="ready" || (state=="checking" && cfg.OfflineSpeech))return null;
            if(state=="checking")return "Jump Master is still checking offline speech on this PC. Save again in a moment.";
            if(state=="unavailable")return "Offline speech is not available on this PC. Choose Windows speech.";
            return "Download the offline speech model, or choose Windows speech.";
        });
        AddRunCheck(delegate(RunPlan plan){
            return speechPending?"Your words are still being turned into text. Run the task once they appear.":null;
        });
        win.SourceInitialized+=delegate{MicTip();};   // after NativeSetup, which sets the Windows speech tip
        SettingsSaved+=MicTip;
        SettingsSaved+=PrepareDictation;
        if(!testing)win.Dispatcher.BeginInvoke(new Action(PrepareDictation),DispatcherPriority.ApplicationIdle);
        AppClosing+=delegate{OfflineDrop();StopSpeechHelper();};
    }

    // The first dictation used to pay for loading the helper, verification
    // and model initialization. Prepare only the explicitly selected model.
    void PrepareDictation(){
        if(closing || recording || speechPending || speechDownloading)return;
        if(!cfg.OfflineSpeech){
            if(speechHelper!=null && Prefs.Visibility!=Visibility.Visible)StopSpeechHelper();
            return;
        }
        AskSpeech("{\"op\":\"prepare\"}");
    }

    void MicTip(){
        Mic.ToolTip="Hold to talk. "+(cfg.OfflineSpeech?SpeechModelName:"Windows")+" turns speech into text on this PC and the task runs when you let go.";
    }

    // ---- the helper process
    string speechErrors="";
    readonly object speechErrorLock=new object();
    bool StartSpeechHelper(){
        if(speechHelper!=null)return true;
        string python=Path.Combine(Root,"runtime","python.exe");
        if(!File.Exists(python)){speechProblem="The runtime folder is missing. Reinstall Jump Master.";return false;}
        var start=new ProcessStartInfo(python,"-I -B -m freefall_pc.features.offline_speech --models \""+SpeechModels()+"\""){
            UseShellExecute=false,CreateNoWindow=true,WorkingDirectory=Path.Combine(Root,"runtime"),
            RedirectStandardInput=true,RedirectStandardOutput=true,RedirectStandardError=true,StandardOutputEncoding=Encoding.UTF8};
        try{
            var p=Process.Start(start);
            speechHelper=p;speechProblem="";
            // Diagnostics only, never shown to the person; read so the pipe never fills. The
            // self-test quotes the last of it when the helper does not answer.
            speechErrors="";
            p.ErrorDataReceived+=(o,e)=>{
                if(e.Data==null)return;
                lock(speechErrorLock){string all=speechErrors+e.Data+" | ";speechErrors=all.Length>4000?all.Substring(all.Length-4000):all;}
            };
            p.BeginErrorReadLine();
            ReadSpeechHelper(p);
            return true;
        }catch(Exception e){speechProblem="Offline speech could not start: "+e.Message;return false;}
    }
    // One op line to the helper, starting it if needed. False when it cannot run.
    bool AskSpeech(string line){
        if(!StartSpeechHelper()){ShowSpeech();return false;}
        try{
            var bytes=Encoding.UTF8.GetBytes(line+"\n");
            speechHelper.StandardInput.BaseStream.Write(bytes,0,bytes.Length);speechHelper.StandardInput.BaseStream.Flush();
            return true;
        }catch(IOException){}
        catch(InvalidOperationException){}
        StopSpeechHelper();
        return false;
    }
    void StopSpeechHelper(){
        var p=speechHelper;speechHelper=null;
        if(p==null)return;
        try{if(!p.HasExited){p.Kill();p.WaitForExit(2000);}}catch(InvalidOperationException){}
        catch(System.ComponentModel.Win32Exception){}
    }
    async void ReadSpeechHelper(Process p){
        try{
            string line;
            while((line=await p.StandardOutput.ReadLineAsync())!=null){
                if(speechHelper!=p)continue;
                Dictionary<string,object> data;
                try{data=json.Deserialize<Dictionary<string,object>>(line);}catch(ArgumentException){continue;}
                if(data!=null)OnSpeech(data);
            }
        }catch(Exception){}
        if(speechHelper!=p)return;   // stopped on purpose (cancel, closing)
        speechHelper=null;
        if(speechPending){speechPending=false;SpeechFailed("Offline speech stopped before it finished. Try again.");}
        if(speechDownloading){speechDownloading=false;speechNotice="The download stopped. Try again.";ShowSpeech();}
    }
    void OnSpeech(Dictionary<string,object> e){
        object kind,text;e.TryGetValue("kind",out kind);e.TryGetValue("text",out text);
        string message=(text as string)??"";
        switch(kind as string){
        case "speech.status":
            speechStatus=e;speechDownloading=false;ShowSpeech();break;
        case "speech.progress":
            speechDone=Convert.ToInt64(e["done"]);ShowSpeech();break;
        case "speech.text":
            speechPending=false;
            if(message.Length>0){Prompt.Text=(Prompt.Text+" "+message).Trim();Prompt.CaretIndex=Prompt.Text.Length;}
            if(Floating){Expand(true);draft.Focus();}
            UpdateFloat();
            Status.Text=message.Length>0?Ui.Facts("Microphone off","Running what you said"):Ui.Facts("Microphone off","No speech heard");
            DictationDone(message.Length>0);
            break;
        case "speech.error":
            object op;e.TryGetValue("op",out op);
            if(op as string=="download"){speechDownloading=false;speechNotice=message;AskSpeech("{\"op\":\"status\"}");ShowSpeech();}
            else if(op as string=="remove"){speechNotice=message;ShowSpeech();}
            // A status the helper could not work out is a reason, never an endless "checking".
            else if(op as string=="status"){speechProblem=message.Length>0?message:"Offline speech could not be checked.";ShowSpeech();}
            else if(op as string=="transcribe" || op as string=="warm"){
                if(op as string=="warm" && recorder!=null){OfflineDrop();recording=false;timer.Stop();Mic.Background=Brushes.Transparent;UpdateFloat();}
                if(op as string=="transcribe" || !speechPending){speechPending=false;SpeechFailed(message);}
            }
            break;
        }
    }
    void SpeechFailed(string message){
        Add("Voice",message);
        Status.Text=Ui.Facts("Microphone off","Nothing was turned into text");
        UpdateFloat();
    }

    // ---- settings
    string SpeechState(){
        if(speechStatus==null)return speechProblem.Length>0?"unavailable":"checking";
        object state;speechStatus.TryGetValue("state",out state);
        return (state as string)??"checking";
    }
    long SpeechNumber(string key){
        object v;
        return speechStatus!=null && speechStatus.TryGetValue(key,out v) && v!=null?Convert.ToInt64(v):0;
    }
    string SpeechText(string key){
        object v;
        return speechStatus!=null && speechStatus.TryGetValue(key,out v)?(v as string)??"":"";
    }
    // A size as Windows shows it (1 MB = 1,048,576 bytes).
    static string Size(long bytes){
        if(bytes>=1L<<30)return (bytes/(double)(1L<<30)).ToString("0.0")+" GB";
        if(bytes>=1L<<20)return (bytes>>20)+" MB";
        return Math.Max(1,bytes>>10)+" KB";
    }
    void ShowSpeech(){
        if(speechChoice==null)return;
        string state=SpeechState();
        long total=SpeechNumber("bytes");
        string host=SpeechText("host");
        bool downloaded=speechStatus!=null && speechStatus.ContainsKey("downloaded") && speechStatus["downloaded"] is bool && (bool)speechStatus["downloaded"];
        // Shown when the offline model is picked, or while its files are on this PC (so they can be deleted).
        speechModel.Visibility=Show(speechChoice.SelectedIndex==1 || downloaded || speechDownloading);
        speechDownload.Visibility=Show(speechDownloading || state=="missing");
        speechRemove.Visibility=Show(!speechDownloading && downloaded);
        string note;
        if(speechDownloading){
            speechFacts.Text=Ui.Facts(SpeechModelName,"Downloading "+Size(speechDone)+" of "+Size(total));
            speechDownload.Content="Cancel download";
            AutomationName(speechDownload,"Cancel the download and delete the partial file");
            note="";
        }else if(state=="unavailable"){
            speechFacts.Text=Ui.Facts(SpeechModelName,"Not available");
            note=speechStatus!=null?SpeechText("text"):speechProblem;
        }else if(state=="checking"){
            speechFacts.Text=Ui.Facts(SpeechModelName,"Checking this PC");
            note="";
        }else if(state=="missing"){
            speechFacts.Text=Ui.Facts(SpeechModelName,Size(total),"Not downloaded");
            speechDownload.Content="Download "+Size(total)+" from "+host;
            AutomationName(speechDownload,"Download the offline speech model, "+Size(total)+", from "+host);
            note="Downloads "+SpeechNumber("files")+" files from "+SpeechText("source")+", each checked against its pinned SHA-256; after that your speech never leaves this PC.";
        }else{
            speechFacts.Text=Ui.Facts(SpeechModelName,Size(total),"Downloaded");
            note="Checked against its pinned SHA-256 before each use; your speech never leaves this PC.";
        }
        if(total>0){
            string remove="Delete the offline speech model ("+Size(total)+") from this PC";
            AutomationName(speechRemove,remove);speechRemove.ToolTip=remove;
        }
        speechNote.Text=speechNotice.Length>0?speechNotice:note;
        speechNote.Visibility=Show(speechNote.Text.Length>0);
    }
    static void AutomationName(Button b,string name){
        System.Windows.Automation.AutomationProperties.SetName(b,name);
    }
    void DownloadOrCancel(){
        speechNotice="";
        if(speechDownloading){
            // Ends the helper at once; the next download deletes the partial file first.
            speechDownloading=false;StopSpeechHelper();
            AskSpeech("{\"op\":\"status\"}");ShowSpeech();
            return;
        }
        if(SpeechState()!="missing")return;
        if(AskSpeech("{\"op\":\"download\"}")){speechDownloading=true;speechDone=0;}
        ShowSpeech();
    }
    void RemoveSpeechModel(){
        if(speechDownloading)return;
        speechNotice="";
        AskSpeech("{\"op\":\"remove\"}");
    }

    // ---- dictation
    bool OfflineBegin(bool key){
        if(!cfg.OfflineSpeech)return false;
        if(speechPending){Status.Text=Ui.Facts("Turning speech into text on this PC");return true;}
        if(!StartSpeechHelper()){SpeechFailed(speechProblem);return true;}
        try{recorder=WaveRecorder.Start(SpeechRate);}
        catch(Exception e){
            recorder=null;
            Add("Voice","Could not use the microphone. Check that apps may use the microphone in Windows privacy settings. "+e.Message);
            return true;
        }
        Silence();
        AskSpeech("{\"op\":\"warm\"}");   // checks and loads the model while the person talks
        began=DateTime.UtcNow;viaKey=key;recording=true;
        recordTick.Start();timer.Start();UpdateFloat();
        Status.Text=Ui.Facts("Listening on this PC","Release to finish");Ui.Paint(Mic,Control.BackgroundProperty,Token.Line);
        return true;
    }
    bool OfflineEnd(){
        if(recorder==null)return false;
        timer.Stop();recordTick.Stop();recording=false;audioLevel=0;Mic.Background=Brushes.Transparent;
        byte[] pcm;
        try{pcm=recorder.Finish();}
        catch(Exception e){pcm=new byte[0];Add("Voice","The recording failed. "+e.Message);}
        finally{recorder=null;}
        UpdateFloat();
        if(pcm.Length<SpeechRate/5){Status.Text=Ui.Facts("Microphone off","No speech heard");return true;}   // under 0.1 s
        speechPending=true;Status.Text=Ui.Facts("Turning speech into text on this PC");
        // Base64 needs no JSON escaping.
        if(!AskSpeech("{\"op\":\"transcribe\",\"rate\":"+SpeechRate+",\"audio\":\""+Convert.ToBase64String(pcm)+"\"}")){
            speechPending=false;SpeechFailed("Offline speech stopped before it finished. Try again.");
        }
        return true;
    }
    void OfflineDrop(){
        var r=recorder;recorder=null;recordTick.Stop();
        if(r==null)return;
        try{r.Finish();}catch(Exception){}
    }

    async Task Check_OfflineSpeech(){
        // Windows speech stays the default, and the settings never accept the offline
        // model before it is downloaded.
        if(new Profile().OfflineSpeech)throw new Exception("Offline speech is on by default");
        speechStatus=null;speechProblem="";StopSpeechHelper();
        if(!AskSpeech("{\"op\":\"status\"}"))throw new Exception("Offline speech helper did not start: "+speechProblem);
        for(int i=0;speechStatus==null && speechProblem.Length==0 && i<300;i++)await Task.Delay(100);
        string state=SpeechState();
        CheckLog("offline speech: "+state+" "+SpeechText("text"));
        if(state!="missing"){
            string helper=speechHelper==null?"helper ended":"helper running";
            string errors;lock(speechErrorLock){errors=speechErrors;}
            throw new Exception("Offline speech runtime: "+state+" "+SpeechText("text")+speechProblem+" ("+helper+") "+errors);
        }
        speechChoice.SelectedIndex=1;
        string words=(speechDownload.Content as string)??"";
        if(ValidateSettings()==null || !words.Contains(" MB from huggingface.co") || speechDownload.Visibility!=Visibility.Visible)
            throw new Exception("Offline speech settings: "+words);
        if(Directory.Exists(Path.Combine(SpeechModels(),"parakeet-tdt-0.6b-v3-int8")))throw new Exception("Offline speech downloaded without asking");
        // Dictation without the model says what to do, through the real helper.
        speechPending=true;lastError="";
        AskSpeech("{\"op\":\"transcribe\",\"rate\":16000,\"audio\":\""+Convert.ToBase64String(new byte[SpeechRate])+"\"}");
        for(int i=0;speechPending && i<300;i++)await Task.Delay(100);
        if(speechPending || !lastError.Contains("Download the offline speech model"))throw new Exception("Offline speech dictation: "+lastError);
        speechChoice.SelectedIndex=0;lastError="";
        StopSpeechHelper();
    }
}

// The microphone as 16-bit mono PCM through the Windows multimedia API. Buffers are
// polled from the UI thread (no callback thread), 100 ms each, 2 s queued.
sealed class WaveRecorder {
    [StructLayout(LayoutKind.Sequential)] struct WaveFormat {
        public short Tag, Channels; public int SamplesPerSec, AvgBytesPerSec; public short BlockAlign, BitsPerSample, Size;
    }
    [StructLayout(LayoutKind.Sequential)] struct WaveHeader {
        public IntPtr Data; public int BufferLength, BytesRecorded; public IntPtr User; public int Flags, Loops; public IntPtr Next, Reserved;
    }
    [DllImport("winmm.dll")] static extern int waveInOpen(out IntPtr handle,int device,ref WaveFormat format,IntPtr callback,IntPtr instance,int flags);
    [DllImport("winmm.dll")] static extern int waveInPrepareHeader(IntPtr handle,IntPtr header,int size);
    [DllImport("winmm.dll")] static extern int waveInUnprepareHeader(IntPtr handle,IntPtr header,int size);
    [DllImport("winmm.dll")] static extern int waveInAddBuffer(IntPtr handle,IntPtr header,int size);
    [DllImport("winmm.dll")] static extern int waveInStart(IntPtr handle);
    [DllImport("winmm.dll")] static extern int waveInReset(IntPtr handle);
    [DllImport("winmm.dll")] static extern int waveInClose(IntPtr handle);
    const int WaveMapper=-1, Done=1, Count=20;
    static readonly int HeaderSize=Marshal.SizeOf(typeof(WaveHeader));
    IntPtr handle;
    readonly IntPtr[] headers=new IntPtr[Count];
    readonly MemoryStream pcm=new MemoryStream();
    int next;

    public static WaveRecorder Start(int rate){
        var r=new WaveRecorder();
        var format=new WaveFormat{Tag=1,Channels=1,SamplesPerSec=rate,AvgBytesPerSec=rate*2,BlockAlign=2,BitsPerSample=16,Size=0};
        int error=waveInOpen(out r.handle,WaveMapper,ref format,IntPtr.Zero,IntPtr.Zero,0);
        if(error!=0)throw new InvalidOperationException("No microphone could be opened (code "+error+").");
        try{
            int bytes=rate*2/10;
            for(int i=0;i<Count;i++){
                var h=new WaveHeader{Data=Marshal.AllocHGlobal(bytes),BufferLength=bytes};
                r.headers[i]=Marshal.AllocHGlobal(HeaderSize);
                Marshal.StructureToPtr(h,r.headers[i],false);
                Check(waveInPrepareHeader(r.handle,r.headers[i],HeaderSize));
                Check(waveInAddBuffer(r.handle,r.headers[i],HeaderSize));
            }
            Check(waveInStart(r.handle));
        }catch{r.Release();throw;}
        return r;
    }
    static void Check(int error){if(error!=0)throw new InvalidOperationException("The microphone stopped (code "+error+").");}

    // Copies finished buffers in order and queues them again. Returns the loudest of them, 0 to 100.
    public int Collect(){return Collect(true);}
    int Collect(bool requeue){
        int peak=0;
        for(int n=0;n<Count;n++){
            var h=(WaveHeader)Marshal.PtrToStructure(headers[next],typeof(WaveHeader));
            if((h.Flags&Done)==0)break;
            var chunk=new byte[h.BytesRecorded];
            Marshal.Copy(h.Data,chunk,0,chunk.Length);
            pcm.Write(chunk,0,chunk.Length);
            for(int i=0;i+1<chunk.Length;i+=2)peak=Math.Max(peak,Math.Abs((int)BitConverter.ToInt16(chunk,i)));
            if(requeue){
                h.Flags&=~Done;h.BytesRecorded=0;Marshal.StructureToPtr(h,headers[next],false);
                Check(waveInAddBuffer(handle,headers[next],HeaderSize));
            }
            next=(next+1)%Count;
        }
        return peak*100/32768;
    }
    // Stops the microphone and returns everything recorded.
    public byte[] Finish(){
        try{
            waveInReset(handle);   // returns every queued buffer, marked done
            Collect(false);
            return pcm.ToArray();
        }finally{Release();}
    }
    void Release(){
        if(handle==IntPtr.Zero)return;
        waveInReset(handle);
        foreach(var p in headers){
            if(p==IntPtr.Zero)continue;
            var h=(WaveHeader)Marshal.PtrToStructure(p,typeof(WaveHeader));
            waveInUnprepareHeader(handle,p,HeaderSize);
            if(h.Data!=IntPtr.Zero)Marshal.FreeHGlobal(h.Data);
            Marshal.FreeHGlobal(p);
        }
        waveInClose(handle);handle=IntPtr.Zero;
    }
}

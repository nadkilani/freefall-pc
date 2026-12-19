using System;
using System.Diagnostics;
using System.Linq;
using System.Speech.Recognition;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Threading;
using Microsoft.Win32;

partial class Desktop {
    // One utterance fills a draft. It never calls the task dictation path,
    // sends a model request, accepts a proposal or writes to the source.
    sealed class QuestionVoice {
        readonly Window page;
        readonly TextBox field;
        readonly Button primary,preview;
        readonly TextBlock status;
        readonly Func<bool> prepare;
        readonly DispatcherTimer timer=new DispatcherTimer{Interval=TimeSpan.FromSeconds(12)};
        readonly Stopwatch age=new Stopwatch();
        SpeechRecognitionEngine active;
        public readonly Button Button;
        public bool Running {get{return active!=null;}}

        public QuestionVoice(Window owner,TextBox input,Button action,TextBlock note,Func<bool> ready,Button suggestion=null){
            preview=suggestion;page=owner;field=input;primary=action;status=note;prepare=ready;
            Button=Ui.Secondary("Dictate","Dictate one question with Windows speech recognition",Start);
            Button.Margin=Theme.Before;
            field.TextChanged+=delegate{End();};
            page.Deactivated+=delegate{End();};
            page.Closing+=delegate{End();};
            page.PreviewKeyDown+=(s,e)=>{
                if(Running && e.Key==Key.Escape){e.Handled=true;End();}
            };
            timer.Tick+=delegate{End();};
        }
        void Draft(bool listening){
            primary.IsEnabled=!listening;
            if(preview!=null)preview.IsEnabled=!listening;
            if(listening){
                field.Focus();
                field.SelectAll();
            }
        }
        public static void CheckDraft(){
            var input=Ui.TextField("Question",180);
            input.Text="original";
            var send=new Button();
            var open=new Button();
            var window=new Window();
            var voice=new QuestionVoice(window,input,send,Ui.Note(""),()=>true,open);
            voice.Draft(true);
            if(open.IsEnabled || send.IsEnabled || input.SelectedText!="original")throw new Exception("Dictation did not yield to typing");
            voice.Draft(false);
            window.Close();
            if(!open.IsEnabled || !send.IsEnabled || input.Text!="original" || open.Visibility!=Visibility.Visible)
                throw new Exception("Cancel discarded the proposal");
        }
        void Start(){
            if(Running){End();return;}
            if(!page.IsActive || !prepare())return;
            try{
                var info=SpeechRecognitionEngine.InstalledRecognizers().FirstOrDefault(x=>x.Culture.TwoLetterISOLanguageName=="en");
                if(info==null){status.Text="Install Windows English speech recognition or type the question.";return;}
                var engine=active=new SpeechRecognitionEngine(info);
                engine.LoadGrammar(new DictationGrammar());
                engine.InitialSilenceTimeout=engine.BabbleTimeout=timer.Interval;
                engine.RecognizeCompleted+=(sender,e)=>page.Dispatcher.BeginInvoke(new Action(delegate{
                    if(active!=engine)return;
                    var result=e.Cancelled || e.Error!=null?null:e.Result;
                    string words=Accept(result==null?null:result.Text,result==null?0:result.Confidence,
                        age.Elapsed<timer.Interval && page.IsActive,field.MaxLength);
                    End();
                    if(words==null){status.Text="Could not confirm a short question. Try again or type it.";return;}
                    field.SelectAll();field.SelectedText=words;field.CaretIndex=field.Text.Length;
                    field.Focus();status.Text="Check the words before continuing.";
                }));
                SystemEvents.SessionSwitch+=Switched;
                Draft(true);Ui.Role(primary,Ui.RoleSecondary);
                Ui.Role(Button,Ui.RoleLive);Button.Content="Stop";
                status.Text="Listening on this PC for up to 12 seconds. Esc cancels.";
                age.Restart();timer.Start();
                engine.SetInputToDefaultAudioDevice();
                engine.RecognizeAsync(RecognizeMode.Single);
            }catch(Exception){
                End();status.Text="Could not start dictation. Check the microphone or type the question.";
            }
        }
        void Switched(object sender,SessionSwitchEventArgs e){
            page.Dispatcher.BeginInvoke(new Action(End),DispatcherPriority.Send);
        }
        public void End(){
            var old=active;
            if(old==null)return;
            active=null;timer.Stop();age.Stop();
            SystemEvents.SessionSwitch-=Switched;
            try{old.RecognizeAsyncCancel();}catch(InvalidOperationException){}
            finally{old.Dispose();}
            Draft(false);Ui.Role(primary,Ui.RolePrimary);
            Ui.Role(Button,Ui.RoleSecondary);Button.Content="Dictate";
            status.Text="Microphone off.";
        }
        public static string Accept(string heard,float confidence,bool current,int max){
            if(!current || String.IsNullOrWhiteSpace(heard) || !(confidence>=0.60f) ||
               heard.Length>max || heard.Any(Char.IsControl))return null;
            return heard.Trim();
        }
    }

    Task Check_QuestionVoice(){
        QuestionVoice.CheckDraft();
        string question="what would happen if we halved it?";
        if(QuestionVoice.Accept(question,0.8f,true,180)!=question ||
           QuestionVoice.Accept(question,0.8f,false,180)!=null ||
           QuestionVoice.Accept(question,0.3f,true,180)!=null ||
           QuestionVoice.Accept(question,0.8f,true,8)!=null ||
           QuestionVoice.Accept("keep half\nsave",1,true,180)!=null)
            throw new Exception("Accepted stale or uncertain speech");
        return Task.FromResult(0);
    }
}

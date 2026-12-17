using System;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Threading;

partial class Desktop {
    sealed partial class Workspace {
        Action<Window,TextBox,Button,Button,Button,Lane[]> teamTest;
        public void CheckWalkthrough(){
            if(!host.testing)throw new InvalidOperationException();
            SampleBrief();
            var hint=EditorHint.Check(editor.Text,0);
            if(hint==null || hint.Replacement!="200")throw new Exception("Missing sample sum");
            editor.Select(hint.Start,hint.Length);editor.SelectedText=hint.Replacement;
            SaveNote();
            if(active==null || !active.Body.Contains("= 200"))throw new Exception("Sample was not saved");
            string sample=editor.Text;
            OpenNote(null);
            teamTest=(view,source,start,take,review,lanes)=>{
                var tick=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(100)};
                int polls=0,phase=0;
                tick.Tick+=delegate{
                    if(!take.IsEnabled && ++polls<160)return;
                    if(take.IsEnabled && phase==0){
                        phase++;
                        lanes[0].Output.AppendText("\r\nEdited outline");
                        lanes[2].Output.Clear();
                        lanes[2].Run.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
                        return;
                    }
                    tick.Stop();
                    if(!take.IsEnabled || !lanes[0].Output.Text.Contains("Edited outline") ||
                        !lanes[2].Output.Text.Contains("Venue approval")){view.Hide();return;}
                    host.Snapshot("workspace-team",view);
                    source.Text="Changed after the team finished";
                    lanes[2].Run.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
                    if(!take.IsEnabled){view.Hide();return;}
                    review.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
                    take.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
                };
                view.Loaded+=delegate{
                    source.Text=sample;
                    start.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
                    tick.Start();
                };
                view.Closed+=delegate{tick.Stop();};
            };
            OpenTeam();teamTest=null;
            if(!editor.Text.Contains("Edited outline") || !editor.Text.Contains("Launch plan") || !editor.Text.Contains("Maya") ||
               !editor.Text.Contains("Venue approval"))throw new Exception("Team did not collect all results");
            SaveNote();
            if(active==null || !book.Find("team maya").Contains(active))throw new Exception("Could not find collected draft");
            host.Snapshot("workspace-brief",this);
        }
    }
}
